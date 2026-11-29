from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Demographic, Franchise, Product, Publisher, StockMovement, User
from app.schemas.common import UserRole


SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
    dbapi_connection.create_function("lower", 1, lambda s: s.lower() if s is not None else None)


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture()
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _create_user(db_session, email: str, rol: UserRole) -> tuple[User, dict[str, str]]:
    user = User(
        email=email.lower(),
        password_hash=hash_password("StockPass123"),
        rol=rol.value,
        activo=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(subject=user.id, role=user.rol)
    return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def stock_env(db_session):
    admin, admin_headers = _create_user(db_session, "admin.stock@comicstore.com", UserRole.ADMIN)
    empleado, emp_headers = _create_user(db_session, "empleado.stock@comicstore.com", UserRole.EMPLEADO)
    cliente, cli_headers = _create_user(db_session, "cliente.stock@comicstore.com", UserRole.CLIENTE)

    pub = Publisher(nombre="Editorial Ivrea")
    fran = Franchise(nombre="Dragon Ball")
    demo = Demographic(nombre="Shonen")
    db_session.add_all([pub, fran, demo])
    db_session.commit()
    db_session.refresh(pub)
    db_session.refresh(fran)
    db_session.refresh(demo)

    p1 = Product(
        titulo_nombre="Dragon Ball Vol. 1",
        precio_venta=Decimal("9000.00"),
        stock_actual=10,
        tipo_producto="Manga",
        id_franquicia=fran.id,
        id_editorial=pub.id,
        id_demografia=demo.id,
        numero_tomo="1",
        isbn="978-987-000-001-1",
    )
    p2 = Product(
        titulo_nombre="Dragon Ball Vol. 2",
        precio_venta=Decimal("9000.00"),
        stock_actual=5,
        tipo_producto="Manga",
        id_franquicia=fran.id,
        id_editorial=pub.id,
        id_demografia=demo.id,
        numero_tomo="2",
        isbn="978-987-000-002-8",
    )
    db_session.add_all([p1, p2])
    db_session.commit()
    db_session.refresh(p1)
    db_session.refresh(p2)

    return {
        "admin": admin,
        "empleado": empleado,
        "cliente": cliente,
        "headers": {
            "admin": admin_headers,
            "empleado": emp_headers,
            "cliente": cli_headers,
        },
        "products": [p1, p2],
    }


def test_ingreso_increments_stock_and_records_user(client, db_session, stock_env):
    p1 = stock_env["products"][0]
    empleado = stock_env["empleado"]
    emp_headers = stock_env["headers"]["empleado"]

    res = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Ingreso", "cantidad": 8},
        headers=emp_headers,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["id_producto"] == p1.id
    assert body["id_usuario"] == empleado.id
    assert body["tipo_movimiento"] == "Ingreso"
    assert body["cantidad"] == 8
    assert "fecha_movimiento" in body

    db_session.refresh(p1)
    assert p1.stock_actual == 18


def test_venta_by_cliente_and_empleado_decrements_stock(client, db_session, stock_env):
    p1 = stock_env["products"][0]
    cliente = stock_env["cliente"]
    empleado = stock_env["empleado"]

    # US-06: Cliente registra Venta
    res_cli = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Venta", "cantidad": 4},
        headers=stock_env["headers"]["cliente"],
    )
    assert res_cli.status_code == 201
    assert res_cli.json()["id_usuario"] == cliente.id
    assert res_cli.json()["tipo_movimiento"] == "Venta"

    db_session.refresh(p1)
    assert p1.stock_actual == 6

    # Empleado registra Venta consumiendo el resto exacto
    res_emp = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Venta", "cantidad": 6},
        headers=stock_env["headers"]["empleado"],
    )
    assert res_emp.status_code == 201
    assert res_emp.json()["id_usuario"] == empleado.id

    db_session.refresh(p1)
    assert p1.stock_actual == 0


def test_venta_insufficient_stock_returns_400_without_mutation_or_row(client, db_session, stock_env):
    p2 = stock_env["products"][1]  # stock_actual = 5
    before_count = db_session.query(StockMovement).count()

    res = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p2.id, "tipo_movimiento": "Venta", "cantidad": 6},
        headers=stock_env["headers"]["cliente"],
    )
    assert res.status_code == 400
    assert "insuficiente" in res.json()["detail"].lower()

    db_session.refresh(p2)
    assert p2.stock_actual == 5
    assert db_session.query(StockMovement).count() == before_count


def test_ajuste_sets_exact_stock_actual(client, db_session, stock_env):
    p1 = stock_env["products"][0]  # stock_actual = 10
    admin = stock_env["admin"]
    admin_headers = stock_env["headers"]["admin"]

    # Ajuste hacia abajo (10 -> 3)
    res_down = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Ajuste", "cantidad": 3},
        headers=admin_headers,
    )
    assert res_down.status_code == 201
    assert res_down.json()["id_usuario"] == admin.id
    assert res_down.json()["tipo_movimiento"] == "Ajuste"
    db_session.refresh(p1)
    assert p1.stock_actual == 3

    # Ajuste hacia arriba (3 -> 25)
    res_up = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Ajuste", "cantidad": 25},
        headers=stock_env["headers"]["empleado"],
    )
    assert res_up.status_code == 201
    db_session.refresh(p1)
    assert p1.stock_actual == 25


def test_cliente_forbidden_on_ingreso_ajuste_and_list_movements(client, db_session, stock_env):
    p1 = stock_env["products"][0]
    cli_headers = stock_env["headers"]["cliente"]

    # Unauthenticated -> 401
    assert client.get("/api/v1/stock/movements").status_code == 401
    assert (
        client.post(
            "/api/v1/stock/movements",
            json={"id_producto": p1.id, "tipo_movimiento": "Venta", "cantidad": 1},
        ).status_code
        == 401
    )

    # Cliente -> 403 en Ingreso, Ajuste y GET /movements
    res_ing = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Ingreso", "cantidad": 5},
        headers=cli_headers,
    )
    assert res_ing.status_code == 403

    res_adj = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Ajuste", "cantidad": 5},
        headers=cli_headers,
    )
    assert res_adj.status_code == 403

    res_list = client.get("/api/v1/stock/movements", headers=cli_headers)
    assert res_list.status_code == 403

    db_session.refresh(p1)
    assert p1.stock_actual == 10
    assert db_session.query(StockMovement).count() == 0


def test_stock_movement_404_missing_product_and_422_validation(client, stock_env):
    p1 = stock_env["products"][0]
    admin_headers = stock_env["headers"]["admin"]
    cli_headers = stock_env["headers"]["cliente"]

    # Producto inexistente -> 404
    assert (
        client.post(
            "/api/v1/stock/movements",
            json={"id_producto": 9999, "tipo_movimiento": "Ingreso", "cantidad": 5},
            headers=admin_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/stock/movements",
            json={"id_producto": 9999, "tipo_movimiento": "Venta", "cantidad": 1},
            headers=cli_headers,
        ).status_code
        == 404
    )

    # cantidad <= 0 -> 422
    for invalid_qty in (0, -1, -50):
        res = client.post(
            "/api/v1/stock/movements",
            json={"id_producto": p1.id, "tipo_movimiento": "Ingreso", "cantidad": invalid_qty},
            headers=admin_headers,
        )
        assert res.status_code == 422

    # id_producto inválido o tipo desconocido -> 422
    assert (
        client.post(
            "/api/v1/stock/movements",
            json={"id_producto": 0, "tipo_movimiento": "Ingreso", "cantidad": 1},
            headers=admin_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/stock/movements",
            json={"id_producto": p1.id, "tipo_movimiento": "Devolucion", "cantidad": 1},
            headers=admin_headers,
        ).status_code
        == 422
    )


def test_list_stock_movements_filters_order_and_pagination(client, stock_env):
    p1, p2 = stock_env["products"]
    admin = stock_env["admin"]
    empleado = stock_env["empleado"]
    cliente = stock_env["cliente"]
    h_admin = stock_env["headers"]["admin"]
    h_emp = stock_env["headers"]["empleado"]
    h_cli = stock_env["headers"]["cliente"]

    # Crear 4 movimientos en orden cronológico
    m1 = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Ingreso", "cantidad": 5},
        headers=h_admin,
    )
    m2 = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p2.id, "tipo_movimiento": "Venta", "cantidad": 2},
        headers=h_cli,
    )
    m3 = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p1.id, "tipo_movimiento": "Venta", "cantidad": 3},
        headers=h_cli,
    )
    m4 = client.post(
        "/api/v1/stock/movements",
        json={"id_producto": p2.id, "tipo_movimiento": "Ajuste", "cantidad": 12},
        headers=h_emp,
    )
    for res in (m1, m2, m3, m4):
        assert res.status_code == 201

    ids = [m1.json()["id"], m2.json()["id"], m3.json()["id"], m4.json()["id"]]

    # Orden del más reciente al más antiguo (Empleado también puede consultar)
    all_res = client.get("/api/v1/stock/movements", headers=h_emp)
    assert all_res.status_code == 200
    assert [m["id"] for m in all_res.json()] == [ids[3], ids[2], ids[1], ids[0]]

    # Filtro por id_producto
    by_p1 = client.get(f"/api/v1/stock/movements?id_producto={p1.id}", headers=h_admin)
    assert by_p1.status_code == 200
    assert [m["id"] for m in by_p1.json()] == [ids[2], ids[0]]

    # Filtro por tipo_movimiento
    by_venta = client.get("/api/v1/stock/movements?tipo_movimiento=Venta", headers=h_admin)
    assert by_venta.status_code == 200
    assert [m["id"] for m in by_venta.json()] == [ids[2], ids[1]]

    # Filtro por id_usuario
    by_cli = client.get(f"/api/v1/stock/movements?id_usuario={cliente.id}", headers=h_admin)
    assert by_cli.status_code == 200
    assert [m["id"] for m in by_cli.json()] == [ids[2], ids[1]]

    by_emp = client.get(f"/api/v1/stock/movements?id_usuario={empleado.id}", headers=h_admin)
    assert by_emp.status_code == 200
    assert [m["id"] for m in by_emp.json()] == [ids[3]]

    # Filtro combinado
    combined = client.get(
        f"/api/v1/stock/movements?id_producto={p1.id}&tipo_movimiento=Ingreso&id_usuario={admin.id}",
        headers=h_admin,
    )
    assert combined.status_code == 200
    assert [m["id"] for m in combined.json()] == [ids[0]]

    # Paginación skip / limit
    paged = client.get("/api/v1/stock/movements?skip=1&limit=2", headers=h_admin)
    assert paged.status_code == 200
    assert [m["id"] for m in paged.json()] == [ids[2], ids[1]]

    # Parámetros inválidos -> 422
    assert client.get("/api/v1/stock/movements?skip=-1", headers=h_admin).status_code == 422
    assert client.get("/api/v1/stock/movements?limit=0", headers=h_admin).status_code == 422
    assert client.get("/api/v1/stock/movements?limit=101", headers=h_admin).status_code == 422
