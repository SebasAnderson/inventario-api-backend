import csv
import io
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
        password_hash=hash_password("ReportPass123"),
        rol=rol.value,
        activo=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(subject=user.id, role=user.rol)
    return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def users_headers(db_session):
    admin, admin_headers = _create_user(db_session, "admin.reports@comicstore.com", UserRole.ADMIN)
    empleado, emp_headers = _create_user(db_session, "empleado.reports@comicstore.com", UserRole.EMPLEADO)
    cliente, cli_headers = _create_user(db_session, "cliente.reports@comicstore.com", UserRole.CLIENTE)
    return {
        "admin": admin,
        "empleado": empleado,
        "cliente": cliente,
        "headers": {"admin": admin_headers, "empleado": emp_headers, "cliente": cli_headers},
    }


@pytest.fixture()
def populated_reports_env(db_session, users_headers):
    pub = Publisher(nombre="Editorial Ivrea")
    fran1 = Franchise(nombre="Chainsaw Man")
    fran2 = Franchise(nombre="Spider-Man")
    demo = Demographic(nombre="Shonen")
    db_session.add_all([pub, fran1, fran2, demo])
    db_session.commit()
    db_session.refresh(pub)
    db_session.refresh(fran1)
    db_session.refresh(fran2)
    db_session.refresh(demo)

    # Manga 1: stock 5, precio 8500.00 -> valor 42500.00 (OK)
    p1 = Product(
        titulo_nombre="Chainsaw Man Vol. 1",
        precio_venta=Decimal("8500.00"),
        stock_actual=5,
        tipo_producto="Manga",
        id_franquicia=fran1.id,
        id_editorial=pub.id,
        id_demografia=demo.id,
        numero_tomo="1",
        isbn="978-987-100-001-1",
    )
    # Manga 2: stock 2, precio 9000.00 -> valor 18000.00 (BAJO)
    p2 = Product(
        titulo_nombre="Chainsaw Man Vol. 2",
        precio_venta=Decimal("9000.00"),
        stock_actual=2,
        tipo_producto="Manga",
        id_franquicia=fran1.id,
        id_editorial=pub.id,
        id_demografia=demo.id,
        numero_tomo="2",
        isbn="978-987-100-002-8",
    )
    # Cómic: stock 0, precio 12000.00 -> valor 0.00 (AGOTADO)
    p3 = Product(
        titulo_nombre="Spider-Man: Blue",
        precio_venta=Decimal("12000.00"),
        stock_actual=0,
        tipo_producto="Cómic",
        id_franquicia=fran2.id,
        id_editorial=pub.id,
        numero_tomo="Tomo Único",
        isbn="978-987-100-003-5",
    )
    # Figura: stock 3, precio 40000.50 -> valor 120001.50 (BAJO con threshold=3)
    p4 = Product(
        titulo_nombre="Figura Spider-Man",
        precio_venta=Decimal("40000.50"),
        stock_actual=3,
        tipo_producto="Figura",
        id_franquicia=fran2.id,
        marca_fabricante="Hot Toys",
    )
    db_session.add_all([p1, p2, p3, p4])
    db_session.commit()
    for p in (p1, p2, p3, p4):
        db_session.refresh(p)

    admin_id = users_headers["admin"].id
    cli_id = users_headers["cliente"].id

    # Movimientos: solo las Ventas cuentan en /top-selling
    movements = [
        StockMovement(id_producto=p1.id, id_usuario=admin_id, tipo_movimiento="Ingreso", cantidad=50),
        StockMovement(id_producto=p3.id, id_usuario=admin_id, tipo_movimiento="Ajuste", cantidad=20),
        StockMovement(id_producto=p1.id, id_usuario=cli_id, tipo_movimiento="Venta", cantidad=4),
        StockMovement(id_producto=p1.id, id_usuario=cli_id, tipo_movimiento="Venta", cantidad=6),
        StockMovement(id_producto=p2.id, id_usuario=cli_id, tipo_movimiento="Venta", cantidad=5),
        StockMovement(id_producto=p4.id, id_usuario=cli_id, tipo_movimiento="Venta", cantidad=1),
    ]
    db_session.add_all(movements)
    db_session.commit()

    return {
        "headers": users_headers["headers"],
        "products": {"p1": p1, "p2": p2, "p3": p3, "p4": p4},
    }


def test_reports_rbac(client, users_headers):
    endpoints = [
        "/api/v1/reports/inventory-summary",
        "/api/v1/reports/top-selling",
        "/api/v1/reports/inventory-export",
        "/api/v1/reports/inventory-export?format=json",
    ]
    for url in endpoints:
        assert client.get(url).status_code == 401
        assert client.get(url, headers=users_headers["headers"]["cliente"]).status_code == 403
        assert client.get(url, headers=users_headers["headers"]["empleado"]).status_code == 200
        assert client.get(url, headers=users_headers["headers"]["admin"]).status_code == 200


def test_inventory_summary_empty_db(client, users_headers):
    res = client.get("/api/v1/reports/inventory-summary", headers=users_headers["headers"]["admin"])
    assert res.status_code == 200
    data = res.json()
    assert data["total_productos"] == 0
    assert data["total_unidades"] == 0
    assert Decimal(data["valor_total_inventario"]) == Decimal("0.00")
    assert data["productos_sin_stock"] == 0
    assert data["productos_stock_bajo"] == 0
    assert data["umbral_stock_bajo"] == 3
    assert data["desglose_por_tipo"] == []


def test_inventory_summary_populated_and_breakdown(client, populated_reports_env):
    headers = populated_reports_env["headers"]["empleado"]
    res = client.get("/api/v1/reports/inventory-summary", headers=headers)
    assert res.status_code == 200
    data = res.json()

    # Totales: 4 productos; unidades = 5 + 2 + 0 + 3 = 10
    # Valor total: 42500.00 + 18000.00 + 0.00 + 120001.50 = 180501.50
    assert data["total_productos"] == 4
    assert data["total_unidades"] == 10
    assert Decimal(data["valor_total_inventario"]) == Decimal("180501.50")
    assert data["productos_sin_stock"] == 1
    assert data["productos_stock_bajo"] == 2
    assert data["umbral_stock_bajo"] == 3

    breakdown = {item["tipo_producto"]: item for item in data["desglose_por_tipo"]}
    assert set(breakdown.keys()) == {"Manga", "Cómic", "Figura"}

    assert breakdown["Manga"]["cantidad_productos"] == 2
    assert breakdown["Manga"]["total_unidades"] == 7
    assert Decimal(breakdown["Manga"]["valor_monetario"]) == Decimal("60500.00")

    assert breakdown["Cómic"]["cantidad_productos"] == 1
    assert breakdown["Cómic"]["total_unidades"] == 0
    assert Decimal(breakdown["Cómic"]["valor_monetario"]) == Decimal("0.00")

    assert breakdown["Figura"]["cantidad_productos"] == 1
    assert breakdown["Figura"]["total_unidades"] == 3
    assert Decimal(breakdown["Figura"]["valor_monetario"]) == Decimal("120001.50")

    # Con threshold=2, Figura (stock 3) deja de contar como stock bajo
    res_t2 = client.get("/api/v1/reports/inventory-summary?threshold=2", headers=headers)
    assert res_t2.status_code == 200
    assert res_t2.json()["productos_stock_bajo"] == 1
    assert res_t2.json()["umbral_stock_bajo"] == 2


def test_top_selling_aggregates_only_ventas_and_respects_limit(client, populated_reports_env):
    headers = populated_reports_env["headers"]["admin"]
    products = populated_reports_env["products"]

    res = client.get("/api/v1/reports/top-selling", headers=headers)
    assert res.status_code == 200
    ranking = res.json()

    # p3 solo tuvo Ajuste (no Ventas), así que no aparece
    assert [row["id_producto"] for row in ranking] == [
        products["p1"].id,
        products["p2"].id,
        products["p4"].id,
    ]

    first = ranking[0]
    assert first["titulo_nombre"] == "Chainsaw Man Vol. 1"
    assert first["tipo_producto"] == "Manga"
    assert first["total_vendido"] == 10
    assert first["cantidad_operaciones"] == 2
    assert Decimal(first["precio_venta_actual"]) == Decimal("8500.00")
    assert Decimal(first["ingresos_estimados"]) == Decimal("85000.00")
    assert first["stock_actual"] == 5

    second = ranking[1]
    assert second["total_vendido"] == 5
    assert second["cantidad_operaciones"] == 1
    assert Decimal(second["ingresos_estimados"]) == Decimal("45000.00")

    # Limite
    res_limit = client.get("/api/v1/reports/top-selling?limit=2", headers=headers)
    assert res_limit.status_code == 200
    assert len(res_limit.json()) == 2

    # Validación de query params
    assert client.get("/api/v1/reports/top-selling?limit=0", headers=headers).status_code == 422
    assert client.get("/api/v1/reports/top-selling?limit=51", headers=headers).status_code == 422


def test_inventory_export_csv_bom_headers_and_rows(client, populated_reports_env):
    headers = populated_reports_env["headers"]["admin"]
    res = client.get("/api/v1/reports/inventory-export?format=csv", headers=headers)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert 'filename="inventario_reporte.csv"' in res.headers["content-disposition"]

    # Verificar BOM UTF-8 (\ufeff)
    assert res.content.startswith(b"\xef\xbb\xbf")

    decoded = res.content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(decoded)))
    assert len(rows) == 4

    expected_cols = [
        "id",
        "titulo_nombre",
        "tipo_producto",
        "franquicia",
        "editorial",
        "demografia",
        "numero_tomo",
        "isbn",
        "marca_fabricante",
        "precio_venta",
        "stock_actual",
        "valor_stock",
        "estado_stock",
    ]
    assert list(rows[0].keys()) == expected_cols

    by_title = {r["titulo_nombre"]: r for r in rows}
    assert by_title["Chainsaw Man Vol. 1"]["estado_stock"] == "OK"
    assert by_title["Chainsaw Man Vol. 1"]["franquicia"] == "Chainsaw Man"
    assert by_title["Chainsaw Man Vol. 1"]["editorial"] == "Editorial Ivrea"
    assert by_title["Chainsaw Man Vol. 1"]["demografia"] == "Shonen"
    assert by_title["Chainsaw Man Vol. 1"]["valor_stock"] == "42500.00"

    assert by_title["Chainsaw Man Vol. 2"]["estado_stock"] == "BAJO"
    assert by_title["Spider-Man: Blue"]["estado_stock"] == "AGOTADO"
    assert by_title["Spider-Man: Blue"]["valor_stock"] == "0.00"

    assert by_title["Figura Spider-Man"]["estado_stock"] == "BAJO"
    assert by_title["Figura Spider-Man"]["marca_fabricante"] == "Hot Toys"
    assert by_title["Figura Spider-Man"]["valor_stock"] == "120001.50"


def test_inventory_export_json(client, populated_reports_env):
    headers = populated_reports_env["headers"]["empleado"]
    res = client.get("/api/v1/reports/inventory-export?format=json&threshold=2", headers=headers)
    assert res.status_code == 200
    body = res.json()

    assert "generado_en" in body
    assert body["resumen"]["total_productos"] == 4
    assert body["resumen"]["umbral_stock_bajo"] == 2
    assert body["resumen"]["productos_sin_stock"] == 1
    assert body["resumen"]["productos_stock_bajo"] == 1
    assert len(body["productos"]) == 4

    by_title = {p["titulo_nombre"]: p for p in body["productos"]}
    assert by_title["Figura Spider-Man"]["estado_stock"] == "OK"
    assert by_title["Chainsaw Man Vol. 2"]["estado_stock"] == "BAJO"
    assert by_title["Spider-Man: Blue"]["estado_stock"] == "AGOTADO"

    # Formato inválido -> 422
    assert (
        client.get("/api/v1/reports/inventory-export?format=xlsx", headers=headers).status_code
        == 422
    )
