from datetime import timedelta
from decimal import Decimal

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import create_access_token, decode_access_token, hash_password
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


def _create_user(db_session, email: str, password: str, rol: UserRole, activo: bool = True) -> User:
    user = User(
        email=email.lower(),
        password_hash=hash_password(password),
        rol=rol.value,
        activo=activo,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(subject=user.id, role=user.rol)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def role_actors(db_session):
    admin = _create_user(db_session, "admin@comicstore.com", "AdminPass123", UserRole.ADMIN)
    empleado = _create_user(db_session, "empleado@comicstore.com", "EmpleadoPass123", UserRole.EMPLEADO)
    cliente = _create_user(db_session, "cliente@comicstore.com", "ClientePass123", UserRole.CLIENTE)
    return {
        "admin": admin,
        "empleado": empleado,
        "cliente": cliente,
        "headers": {
            "admin": _auth_headers(admin),
            "empleado": _auth_headers(empleado),
            "cliente": _auth_headers(cliente),
        },
    }


@pytest.fixture()
def seeded_catalog_and_product(db_session):
    pub = Publisher(nombre="Editorial Ivrea")
    fran = Franchise(nombre="Chainsaw Man")
    demo = Demographic(nombre="Shonen")
    db_session.add_all([pub, fran, demo])
    db_session.commit()
    db_session.refresh(pub)
    db_session.refresh(fran)
    db_session.refresh(demo)

    product = Product(
        titulo_nombre="Chainsaw Man Vol. 1",
        precio_venta=Decimal("8500.00"),
        stock_actual=10,
        tipo_producto="Manga",
        id_franquicia=fran.id,
        id_editorial=pub.id,
        id_demografia=demo.id,
        numero_tomo="1",
        isbn="978-987-807-001-8",
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)

    return {
        "publisher_id": pub.id,
        "franchise_id": fran.id,
        "demographic_id": demo.id,
        "product_id": product.id,
    }


# --- Pruebas de POST /api/v1/auth/login ---


def test_login_success_case_insensitive_and_errors(client, db_session):
    user = _create_user(
        db_session,
        email="vendedor.activo@comicstore.com",
        password="SecretPassword123",
        rol=UserRole.EMPLEADO,
        activo=True,
    )
    _create_user(
        db_session,
        email="suspendido@comicstore.com",
        password="InactivePassword123",
        rol=UserRole.CLIENTE,
        activo=False,
    )

    # Login exitoso con email en distinto case
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "VENDEDOR.Activo@ComicStore.COM", "password": "SecretPassword123"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert body["user"]["id"] == user.id
    assert body["user"]["email"] == "vendedor.activo@comicstore.com"
    assert body["user"]["rol"] == UserRole.EMPLEADO.value
    assert body["user"]["activo"] is True
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]

    decoded = decode_access_token(body["access_token"])
    assert decoded["sub"] == str(user.id)
    assert decoded["rol"] == UserRole.EMPLEADO.value

    # Contraseña incorrecta -> 401
    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "vendedor.activo@comicstore.com", "password": "WrongPassword!"},
    )
    assert wrong_pw.status_code == 401
    assert wrong_pw.headers.get("www-authenticate") == "Bearer"

    # Email inexistente -> 401
    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "noexiste@comicstore.com", "password": "SecretPassword123"},
    )
    assert unknown.status_code == 401

    # Usuario inactivo con contraseña válida -> 403
    inactive = client.post(
        "/api/v1/auth/login",
        json={"email": "suspendido@comicstore.com", "password": "InactivePassword123"},
    )
    assert inactive.status_code == 403

    # Usuario inactivo con contraseña incorrecta -> 401
    inactive_wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "suspendido@comicstore.com", "password": "WrongPassword"},
    )
    assert inactive_wrong_pw.status_code == 401


# --- Pruebas de GET /api/v1/auth/me ---


def test_auth_me_valid_invalid_expired_and_deactivated(client, db_session):
    user = _create_user(
        db_session,
        email="perfil@comicstore.com",
        password="ProfilePassword123",
        rol=UserRole.CLIENTE,
        activo=True,
    )

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "perfil@comicstore.com", "password": "ProfilePassword123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    # Token válido -> 200
    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["id"] == user.id
    assert me_data["email"] == "perfil@comicstore.com"
    assert me_data["rol"] == UserRole.CLIENTE.value
    assert "password" not in me_data
    assert "password_hash" not in me_data

    # Token ausente / esquema incorrecto / malformado -> 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Basic abc123"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

    # Token firmado con otra clave -> 401
    forged = jwt.encode({"sub": str(user.id), "exp": 9999999999}, "wrong-secret", algorithm=settings.ALGORITHM)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    # Token expirado -> 401
    expired = create_access_token(
        subject=user.id,
        role=user.rol,
        expires_delta=timedelta(minutes=-5),
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # Token de usuario inexistente -> 401
    ghost = create_access_token(subject=99999, role=UserRole.CLIENTE.value)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ghost}"}).status_code == 401

    # Usuario desactivado después de emitir el token -> 403
    user.activo = False
    db_session.commit()
    deactivated_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert deactivated_res.status_code == 403


# --- Pruebas de RBAC (Control de acceso basado en roles) ---


def test_rbac_unauthenticated_and_public_get_routes(client, seeded_catalog_and_product, role_actors):
    ids = seeded_catalog_and_product
    cliente_headers = role_actors["headers"]["cliente"]
    target_user_id = role_actors["cliente"].id

    # Rutas GET públicas deben responder 200 tanto sin auth como para Cliente
    public_gets = [
        "/api/v1/publishers/",
        f"/api/v1/publishers/{ids['publisher_id']}",
        "/api/v1/franchises/",
        f"/api/v1/franchises/{ids['franchise_id']}",
        "/api/v1/demographics/",
        f"/api/v1/demographics/{ids['demographic_id']}",
        "/api/v1/products/",
        "/api/v1/products/search",
        f"/api/v1/products/{ids['product_id']}",
    ]
    for path in public_gets:
        assert client.get(path).status_code == 200
        assert client.get(path, headers=cliente_headers).status_code == 200

    # Rutas protegidas sin autenticación -> 401
    protected_unauth_calls = [
        ("GET", "/api/v1/users/", None),
        ("POST", "/api/v1/users/", {"email": "x@x.com", "password": "Password1", "rol": "Cliente"}),
        ("GET", f"/api/v1/users/{target_user_id}", None),
        ("PUT", f"/api/v1/users/{target_user_id}", {"rol": "Empleado"}),
        ("DELETE", f"/api/v1/users/{target_user_id}", None),
        ("POST", "/api/v1/publishers/", {"nombre": "Nueva Editorial"}),
        ("PUT", f"/api/v1/publishers/{ids['publisher_id']}", {"nombre": "Edit"}),
        ("DELETE", f"/api/v1/publishers/{ids['publisher_id']}", None),
        ("POST", "/api/v1/franchises/", {"nombre": "Nueva Franquicia"}),
        ("PUT", f"/api/v1/franchises/{ids['franchise_id']}", {"nombre": "Edit"}),
        ("DELETE", f"/api/v1/franchises/{ids['franchise_id']}", None),
        ("POST", "/api/v1/demographics/", {"nombre": "Nueva Demo"}),
        ("PUT", f"/api/v1/demographics/{ids['demographic_id']}", {"nombre": "Edit"}),
        ("DELETE", f"/api/v1/demographics/{ids['demographic_id']}", None),
        (
            "POST",
            "/api/v1/products/",
            {
                "titulo_nombre": "Test",
                "precio_venta": "1000.00",
                "stock_actual": 1,
                "tipo_producto": "Figura",
                "id_franquicia": ids["franchise_id"],
                "marca_fabricante": "Bandai",
            },
        ),
        ("PUT", f"/api/v1/products/{ids['product_id']}", {"precio_venta": "9000.00"}),
        ("DELETE", f"/api/v1/products/{ids['product_id']}", None),
        ("GET", "/api/v1/stock/movements", None),
        (
            "POST",
            "/api/v1/stock/movements",
            {"id_producto": ids["product_id"], "tipo_movimiento": "Venta", "cantidad": 1},
        ),
    ]
    for method, path, payload in protected_unauth_calls:
        res = client.request(method, path, json=payload)
        assert res.status_code == 401, f"Esperado 401 para {method} {path}, obtenido {res.status_code}"


def test_rbac_cliente_forbidden_on_users_catalog_and_product_writes(
    client, seeded_catalog_and_product, role_actors
):
    ids = seeded_catalog_and_product
    headers = role_actors["headers"]["cliente"]
    target_user_id = role_actors["empleado"].id

    forbidden_calls = [
        ("GET", "/api/v1/users/", None),
        ("POST", "/api/v1/users/", {"email": "nuevo@x.com", "password": "Password1", "rol": "Cliente"}),
        ("GET", f"/api/v1/users/{target_user_id}", None),
        ("PUT", f"/api/v1/users/{target_user_id}", {"rol": "Admin"}),
        ("DELETE", f"/api/v1/users/{target_user_id}", None),
        ("POST", "/api/v1/publishers/", {"nombre": "Editorial Bloqueada"}),
        ("PUT", f"/api/v1/publishers/{ids['publisher_id']}", {"nombre": "Edit"}),
        ("DELETE", f"/api/v1/publishers/{ids['publisher_id']}", None),
        ("POST", "/api/v1/franchises/", {"nombre": "Franquicia Bloqueada"}),
        ("PUT", f"/api/v1/franchises/{ids['franchise_id']}", {"nombre": "Edit"}),
        ("DELETE", f"/api/v1/franchises/{ids['franchise_id']}", None),
        ("POST", "/api/v1/demographics/", {"nombre": "Demo Bloqueada"}),
        ("PUT", f"/api/v1/demographics/{ids['demographic_id']}", {"nombre": "Edit"}),
        ("DELETE", f"/api/v1/demographics/{ids['demographic_id']}", None),
        (
            "POST",
            "/api/v1/products/",
            {
                "titulo_nombre": "Bloqueado",
                "precio_venta": "1000.00",
                "stock_actual": 1,
                "tipo_producto": "Figura",
                "id_franquicia": ids["franchise_id"],
                "marca_fabricante": "Bandai",
            },
        ),
        ("PUT", f"/api/v1/products/{ids['product_id']}", {"precio_venta": "9000.00"}),
        ("DELETE", f"/api/v1/products/{ids['product_id']}", None),
    ]
    for method, path, payload in forbidden_calls:
        res = client.request(method, path, json=payload, headers=headers)
        assert res.status_code == 403, f"Esperado 403 para Cliente en {method} {path}, obtenido {res.status_code}"


def test_rbac_empleado_allowed_catalog_product_writes_but_forbidden_users(
    client, seeded_catalog_and_product, role_actors
):
    ids = seeded_catalog_and_product
    headers = role_actors["headers"]["empleado"]
    target_user_id = role_actors["cliente"].id

    # Empleado no puede administrar usuarios -> 403
    user_calls = [
        ("GET", "/api/v1/users/", None),
        ("POST", "/api/v1/users/", {"email": "emp-try@x.com", "password": "Password1", "rol": "Cliente"}),
        ("GET", f"/api/v1/users/{target_user_id}", None),
        ("PUT", f"/api/v1/users/{target_user_id}", {"activo": False}),
        ("DELETE", f"/api/v1/users/{target_user_id}", None),
    ]
    for method, path, payload in user_calls:
        res = client.request(method, path, json=payload, headers=headers)
        assert res.status_code == 403, f"Esperado 403 para Empleado en {method} {path}, obtenido {res.status_code}"

    # Empleado sí puede operar catálogo y productos
    for base_url, prefix in (
        ("/api/v1/publishers", "Pub"),
        ("/api/v1/franchises", "Fran"),
        ("/api/v1/demographics", "Demo"),
    ):
        c_res = client.post(f"{base_url}/", json={"nombre": f"{prefix} Empleado"}, headers=headers)
        assert c_res.status_code == 201
        item_id = c_res.json()["id"]
        assert client.put(f"{base_url}/{item_id}", json={"nombre": f"{prefix} Edit"}, headers=headers).status_code == 200
        assert client.delete(f"{base_url}/{item_id}", headers=headers).status_code == 204

    prod_create = client.post(
        "/api/v1/products/",
        json={
            "titulo_nombre": "Figura Power",
            "precio_venta": "35000.00",
            "stock_actual": 3,
            "tipo_producto": "Figura",
            "id_franquicia": ids["franchise_id"],
            "marca_fabricante": "Banpresto",
        },
        headers=headers,
    )
    assert prod_create.status_code == 201
    prod_id = prod_create.json()["id"]
    assert client.put(f"/api/v1/products/{prod_id}", json={"precio_venta": "38000.00"}, headers=headers).status_code == 200
    assert client.delete(f"/api/v1/products/{prod_id}", headers=headers).status_code == 204


def test_rbac_admin_allowed_users_catalog_and_product_writes(
    client, seeded_catalog_and_product, role_actors
):
    ids = seeded_catalog_and_product
    headers = role_actors["headers"]["admin"]

    # Admin gestiona usuarios
    assert client.get("/api/v1/users/", headers=headers).status_code == 200
    created_u = client.post(
        "/api/v1/users/",
        json={"email": "creado.por.admin@comicstore.com", "password": "Password123", "rol": "Empleado"},
        headers=headers,
    )
    assert created_u.status_code == 201
    uid = created_u.json()["id"]
    assert client.get(f"/api/v1/users/{uid}", headers=headers).status_code == 200
    assert client.put(f"/api/v1/users/{uid}", json={"rol": "Admin"}, headers=headers).status_code == 200
    assert client.delete(f"/api/v1/users/{uid}", headers=headers).status_code == 200

    # Admin gestiona catálogo y productos
    pub_res = client.post("/api/v1/publishers/", json={"nombre": "Editorial Admin"}, headers=headers)
    assert pub_res.status_code == 201
    pub_id = pub_res.json()["id"]
    assert client.put(f"/api/v1/publishers/{pub_id}", json={"nombre": "Editorial Admin 2"}, headers=headers).status_code == 200
    assert client.delete(f"/api/v1/publishers/{pub_id}", headers=headers).status_code == 204

    prod_res = client.post(
        "/api/v1/products/",
        json={
            "titulo_nombre": "Figura Makima",
            "precio_venta": "48000.00",
            "stock_actual": 2,
            "tipo_producto": "Figura",
            "id_franquicia": ids["franchise_id"],
            "marca_fabricante": "Good Smile",
        },
        headers=headers,
    )
    assert prod_res.status_code == 201
    prod_id = prod_res.json()["id"]
    assert client.put(f"/api/v1/products/{prod_id}", json={"precio_venta": "49000.00"}, headers=headers).status_code == 200
    assert client.delete(f"/api/v1/products/{prod_id}", headers=headers).status_code == 204
