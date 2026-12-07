from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Demographic, Franchise, Product, Publisher, User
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


def _create_user_headers(db_session, email: str, rol: UserRole) -> dict[str, str]:
    user = User(
        email=email.lower(),
        password_hash=hash_password("AlertPass123"),
        rol=rol.value,
        activo=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(subject=user.id, role=user.rol)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def alerts_env(db_session):
    admin_headers = _create_user_headers(db_session, "admin.alerts@comicstore.com", UserRole.ADMIN)
    emp_headers = _create_user_headers(db_session, "empleado.alerts@comicstore.com", UserRole.EMPLEADO)
    cli_headers = _create_user_headers(db_session, "cliente.alerts@comicstore.com", UserRole.CLIENTE)

    pub1 = Publisher(nombre="Editorial Ivrea")
    pub2 = Publisher(nombre="Panini Comics")
    fran1 = Franchise(nombre="Chainsaw Man")
    fran2 = Franchise(nombre="Batman")
    demo = Demographic(nombre="Shonen")
    db_session.add_all([pub1, pub2, fran1, fran2, demo])
    db_session.commit()
    db_session.refresh(pub1)
    db_session.refresh(pub2)
    db_session.refresh(fran1)
    db_session.refresh(fran2)
    db_session.refresh(demo)

    # Stock: 0, 1, 2, 3, 5, 10 (creados fuera de orden de stock para probar ordenamiento)
    p_stock_3 = Product(
        titulo_nombre="Chainsaw Man Vol. 3",
        precio_venta=Decimal("8500.00"),
        stock_actual=3,
        tipo_producto="Manga",
        id_franquicia=fran1.id,
        id_editorial=pub1.id,
        id_demografia=demo.id,
        numero_tomo="3",
        isbn="978-987-001-003-1",
    )
    p_stock_1 = Product(
        titulo_nombre="Batman: La Broma Asesina",
        precio_venta=Decimal("15000.00"),
        stock_actual=1,
        tipo_producto="Cómic",
        id_franquicia=fran2.id,
        id_editorial=pub2.id,
        numero_tomo="Tomo Único",
        isbn="978-987-001-001-7",
    )
    p_stock_0 = Product(
        titulo_nombre="Figura Denji Nendoroid",
        precio_venta=Decimal("45000.00"),
        stock_actual=0,
        tipo_producto="Figura",
        id_franquicia=fran1.id,
        marca_fabricante="Good Smile",
    )
    p_stock_2 = Product(
        titulo_nombre="Chainsaw Man Vol. 2",
        precio_venta=Decimal("8500.00"),
        stock_actual=2,
        tipo_producto="Manga",
        id_franquicia=fran1.id,
        id_editorial=pub1.id,
        id_demografia=demo.id,
        numero_tomo="2",
        isbn="978-987-001-002-4",
    )
    p_stock_5 = Product(
        titulo_nombre="Batman: Año Uno",
        precio_venta=Decimal("14500.00"),
        stock_actual=5,
        tipo_producto="Cómic",
        id_franquicia=fran2.id,
        id_editorial=pub2.id,
        numero_tomo="1",
        isbn="978-987-001-005-5",
    )
    p_stock_10 = Product(
        titulo_nombre="Llavero Pochita",
        precio_venta=Decimal("4000.00"),
        stock_actual=10,
        tipo_producto="Merchandising",
        id_franquicia=fran1.id,
        marca_fabricante="Bandai",
    )
    db_session.add_all([p_stock_3, p_stock_1, p_stock_0, p_stock_2, p_stock_5, p_stock_10])
    db_session.commit()
    for p in (p_stock_3, p_stock_1, p_stock_0, p_stock_2, p_stock_5, p_stock_10):
        db_session.refresh(p)

    return {
        "headers": {"admin": admin_headers, "empleado": emp_headers, "cliente": cli_headers},
        "publishers": {"ivrea": pub1, "panini": pub2},
        "franchises": {"csm": fran1, "batman": fran2},
        "products": {
            "s0": p_stock_0,
            "s1": p_stock_1,
            "s2": p_stock_2,
            "s3": p_stock_3,
            "s5": p_stock_5,
            "s10": p_stock_10,
        },
    }


def test_low_stock_rbac(client, alerts_env):
    assert client.get("/api/v1/products/low-stock").status_code == 401
    assert (
        client.get("/api/v1/products/low-stock", headers=alerts_env["headers"]["cliente"]).status_code
        == 403
    )
    assert (
        client.get("/api/v1/products/low-stock", headers=alerts_env["headers"]["empleado"]).status_code
        == 200
    )
    assert (
        client.get("/api/v1/products/low-stock", headers=alerts_env["headers"]["admin"]).status_code
        == 200
    )


def test_low_stock_default_threshold_ordering_and_levels(client, alerts_env):
    res = client.get("/api/v1/products/low-stock", headers=alerts_env["headers"]["admin"])
    assert res.status_code == 200
    alerts = res.json()

    # Por defecto threshold=3 -> incluye stock 0, 1, 2, 3 ordenados ascendentemente
    assert [a["stock_actual"] for a in alerts] == [0, 1, 2, 3]
    assert all(a["stock_minimo_umbral"] == 3 for a in alerts)

    # Nivel CRITICO y mensaje exacto para stock == 0
    assert alerts[0]["nivel_alerta"] == "CRITICO"
    assert alerts[0]["mensaje"] == "Crítico: Producto sin stock (agotado)."
    assert alerts[0]["producto"]["id"] == alerts_env["products"]["s0"].id

    # Nivel BAJO y mensaje exacto para 1 <= stock <= threshold
    for alert in alerts[1:]:
        assert alert["nivel_alerta"] == "BAJO"
        stock = alert["stock_actual"]
        assert alert["mensaje"] == f"Alerta: Stock bajo ({stock} unidades), igual o inferior al umbral (3)."


def test_low_stock_custom_threshold_including_zero(client, alerts_env):
    headers = alerts_env["headers"]["empleado"]

    # threshold=0 -> solo agotados
    res_zero = client.get("/api/v1/products/low-stock?threshold=0", headers=headers)
    assert res_zero.status_code == 200
    alerts_zero = res_zero.json()
    assert len(alerts_zero) == 1
    assert alerts_zero[0]["stock_actual"] == 0
    assert alerts_zero[0]["stock_minimo_umbral"] == 0
    assert alerts_zero[0]["nivel_alerta"] == "CRITICO"

    # threshold=5 -> incluye hasta stock 5
    res_five = client.get("/api/v1/products/low-stock?threshold=5", headers=headers)
    assert res_five.status_code == 200
    alerts_five = res_five.json()
    assert [a["stock_actual"] for a in alerts_five] == [0, 1, 2, 3, 5]
    assert all(a["stock_minimo_umbral"] == 5 for a in alerts_five)


def test_low_stock_filters_and_pagination(client, alerts_env):
    headers = alerts_env["headers"]["admin"]
    ivrea_id = alerts_env["publishers"]["ivrea"].id
    batman_id = alerts_env["franchises"]["batman"].id

    # Filtro por tipo_producto
    res_manga = client.get("/api/v1/products/low-stock?tipo_producto=Manga", headers=headers)
    assert res_manga.status_code == 200
    assert [a["stock_actual"] for a in res_manga.json()] == [2, 3]

    # Filtro por id_editorial
    res_ivrea = client.get(f"/api/v1/products/low-stock?id_editorial={ivrea_id}", headers=headers)
    assert res_ivrea.status_code == 200
    assert [a["stock_actual"] for a in res_ivrea.json()] == [2, 3]

    # Filtro por id_franquicia con umbral personalizado
    res_batman = client.get(
        f"/api/v1/products/low-stock?threshold=5&id_franquicia={batman_id}",
        headers=headers,
    )
    assert res_batman.status_code == 200
    assert [a["stock_actual"] for a in res_batman.json()] == [1, 5]

    # Paginación skip / limit
    res_page = client.get("/api/v1/products/low-stock?skip=1&limit=2", headers=headers)
    assert res_page.status_code == 200
    assert [a["stock_actual"] for a in res_page.json()] == [1, 2]


def test_low_stock_invalid_params_return_422(client, alerts_env):
    headers = alerts_env["headers"]["admin"]
    assert client.get("/api/v1/products/low-stock?threshold=-1", headers=headers).status_code == 422
    assert client.get("/api/v1/products/low-stock?skip=-1", headers=headers).status_code == 422
    assert client.get("/api/v1/products/low-stock?limit=0", headers=headers).status_code == 422
    assert client.get("/api/v1/products/low-stock?limit=101", headers=headers).status_code == 422
    assert client.get("/api/v1/products/low-stock?id_editorial=0", headers=headers).status_code == 422
    assert client.get("/api/v1/products/low-stock?id_franquicia=0", headers=headers).status_code == 422
    assert client.get("/api/v1/products/low-stock?tipo_producto=Invalido", headers=headers).status_code == 422
