import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.main import app
from app.models import Base, User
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
    # Emula LOWER() Unicode de PostgreSQL en pruebas con SQLite en memoria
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


@pytest.fixture()
def admin_headers(db_session):
    admin = User(
        email="root.admin@comicstore.com",
        password_hash=hash_password("RootAdmin123!"),
        rol=UserRole.ADMIN.value,
        activo=True,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    token = create_access_token(subject=admin.id, role=admin.rol)
    return {"Authorization": f"Bearer {token}"}


# --- Pruebas unitarias de seguridad Bcrypt ---


def test_bcrypt_hash_and_verify_password():
    plain = "ClaveSegura!2026"
    hashed = hash_password(plain)

    assert hashed != plain
    assert hashed.startswith("$2")
    assert verify_password(plain, hashed) is True
    assert verify_password("ClaveIncorrecta!2026", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password(plain, "") is False
    assert verify_password(plain, "not-a-valid-bcrypt-hash") is False


def test_bcrypt_unique_salts():
    plain = "MismaPassword123"
    hash_1 = hash_password(plain)
    hash_2 = hash_password(plain)

    assert hash_1 != hash_2
    assert verify_password(plain, hash_1) is True
    assert verify_password(plain, hash_2) is True


def test_bcrypt_rejects_empty_and_over_72_bytes():
    with pytest.raises(ValueError):
        hash_password("")

    with pytest.raises(ValueError):
        hash_password("a" * 73)

    # 37 caracteres 'ñ' ocupan 74 bytes en UTF-8
    multibyte_over_72 = "ñ" * 37
    assert len(multibyte_over_72.encode("utf-8")) == 74
    with pytest.raises(ValueError):
        hash_password(multibyte_over_72)

    valid_hash = hash_password("a" * 72)
    assert verify_password("a" * 72, valid_hash) is True
    assert verify_password("a" * 73, valid_hash) is False


# --- Pruebas de integración de endpoints de Usuarios ---


@pytest.mark.parametrize(
    "rol",
    [UserRole.ADMIN.value, UserRole.EMPLEADO.value, UserRole.CLIENTE.value],
)
def test_create_user_roles_normalization_and_hashing(client, db_session, admin_headers, rol):
    raw_email = f"  {rol}.Usuario@ComicStore.COM  "
    raw_password = f"Secret_{rol}_123"

    resp = client.post(
        "/api/v1/users/",
        json={
            "email": raw_email,
            "password": raw_password,
            "rol": rol,
            "activo": True,
        },
        headers=admin_headers,
    )
    assert resp.status_code == 201
    data = resp.json()

    expected_email = f"{rol.lower()}.usuario@comicstore.com"
    assert data["email"] == expected_email
    assert data["rol"] == rol
    assert data["activo"] is True
    assert "id" in data
    assert "fecha_creacion" in data
    assert "password" not in data
    assert "password_hash" not in data

    db_user = db_session.query(User).filter(User.id == data["id"]).first()
    assert db_user is not None
    assert db_user.email == expected_email
    assert db_user.password_hash != raw_password
    assert db_user.password_hash.startswith("$2")
    assert verify_password(raw_password, db_user.password_hash) is True


def test_create_user_duplicate_email_case_insensitive_and_validation(client, admin_headers):
    first = client.post(
        "/api/v1/users/",
        json={
            "email": "Vendedor@ComicStore.com",
            "password": "Password123",
            "rol": "Empleado",
        },
        headers=admin_headers,
    )
    assert first.status_code == 201

    duplicate = client.post(
        "/api/v1/users/",
        json={
            "email": "  vendedor@comicstore.COM ",
            "password": "OtraPassword123",
            "rol": "Cliente",
        },
        headers=admin_headers,
    )
    assert duplicate.status_code == 400

    short_pw = client.post(
        "/api/v1/users/",
        json={
            "email": "corto@comicstore.com",
            "password": "12345",
            "rol": "Cliente",
        },
        headers=admin_headers,
    )
    assert short_pw.status_code == 422

    # 37 caracteres 'é' = 74 bytes UTF-8 aunque len() == 37 <= 72
    long_utf8_pw = client.post(
        "/api/v1/users/",
        json={
            "email": "largo@comicstore.com",
            "password": "é" * 37,
            "rol": "Cliente",
        },
        headers=admin_headers,
    )
    assert long_utf8_pw.status_code == 422


def test_register_user_us02_creates_active_cliente_and_rejects_duplicate(client, db_session):
    resp = client.post(
        "/api/v1/users/register",
        json={
            "email": "  Nuevo.Cliente@Ejemplo.COM ",
            "password": "MiPasswordSegura1",
            "rol": "Admin",
            "activo": False,
        },
    )
    assert resp.status_code == 201
    data = resp.json()

    assert data["email"] == "nuevo.cliente@ejemplo.com"
    assert data["rol"] == UserRole.CLIENTE.value
    assert data["activo"] is True
    assert "password" not in data
    assert "password_hash" not in data

    db_user = db_session.query(User).filter(User.id == data["id"]).first()
    assert db_user is not None
    assert db_user.rol == "Cliente"
    assert db_user.activo is True
    assert verify_password("MiPasswordSegura1", db_user.password_hash) is True

    dup = client.post(
        "/api/v1/users/register",
        json={
            "email": "NUEVO.CLIENTE@ejemplo.com",
            "password": "OtraPassword123",
        },
    )
    assert dup.status_code == 400


def test_list_users_pagination_filters_and_validation(client, db_session):
    admin1 = User(
        email="admin1@store.com",
        password_hash=hash_password("Password1"),
        rol=UserRole.ADMIN.value,
        activo=True,
    )
    db_session.add(admin1)
    db_session.commit()
    db_session.refresh(admin1)

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin1@store.com", "password": "Password1"},
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    users_payload = [
        {"email": "emp1@store.com", "password": "Password2", "rol": "Empleado", "activo": True},
        {"email": "emp2@store.com", "password": "Password3", "rol": "Empleado", "activo": False},
        {"email": "cli1@store.com", "password": "Password4", "rol": "Cliente", "activo": True},
        {"email": "cli2@store.com", "password": "Password5", "rol": "Cliente", "activo": False},
    ]
    for payload in users_payload:
        res = client.post("/api/v1/users/", json=payload, headers=headers)
        assert res.status_code == 201

    all_resp = client.get("/api/v1/users/", headers=headers)
    assert all_resp.status_code == 200
    assert len(all_resp.json()) == 5

    # Paginación skip / limit
    page_resp = client.get("/api/v1/users/?skip=1&limit=2", headers=headers)
    assert page_resp.status_code == 200
    page_data = page_resp.json()
    assert len(page_data) == 2
    assert [u["email"] for u in page_data] == ["emp1@store.com", "emp2@store.com"]

    # Filtro por activo
    active_resp = client.get("/api/v1/users/?activo=true", headers=headers)
    assert active_resp.status_code == 200
    assert len(active_resp.json()) == 3
    assert all(u["activo"] is True for u in active_resp.json())

    inactive_resp = client.get("/api/v1/users/?activo=false", headers=headers)
    assert inactive_resp.status_code == 200
    assert len(inactive_resp.json()) == 2
    assert all(u["activo"] is False for u in inactive_resp.json())

    # Filtro por rol y combinación rol + activo
    emp_resp = client.get("/api/v1/users/?rol=Empleado", headers=headers)
    assert emp_resp.status_code == 200
    assert len(emp_resp.json()) == 2

    emp_active_resp = client.get("/api/v1/users/?rol=Empleado&activo=true", headers=headers)
    assert emp_active_resp.status_code == 200
    emp_active = emp_active_resp.json()
    assert len(emp_active) == 1
    assert emp_active[0]["email"] == "emp1@store.com"

    # Paginación inválida -> 422
    assert client.get("/api/v1/users/?skip=-1", headers=headers).status_code == 422
    assert client.get("/api/v1/users/?limit=0", headers=headers).status_code == 422
    assert client.get("/api/v1/users/?limit=101", headers=headers).status_code == 422


def test_get_user_by_id_and_404(client, admin_headers):
    created = client.post(
        "/api/v1/users/",
        json={"email": "detalle@store.com", "password": "Password123", "rol": "Cliente"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    user_id = created.json()["id"]

    found = client.get(f"/api/v1/users/{user_id}", headers=admin_headers)
    assert found.status_code == 200
    body = found.json()
    assert body["id"] == user_id
    assert body["email"] == "detalle@store.com"
    assert "password" not in body
    assert "password_hash" not in body

    assert client.get("/api/v1/users/9999", headers=admin_headers).status_code == 404
    assert client.get("/api/v1/users/0", headers=admin_headers).status_code == 422


def test_update_user_partial_password_rehash_email_and_null_guards(client, db_session, admin_headers):
    u1 = client.post(
        "/api/v1/users/",
        json={"email": "uno@store.com", "password": "OldPassword1", "rol": "Cliente"},
        headers=admin_headers,
    ).json()
    u2 = client.post(
        "/api/v1/users/",
        json={"email": "dos@store.com", "password": "OtherPassword1", "rol": "Empleado"},
        headers=admin_headers,
    ).json()

    db_u1 = db_session.query(User).filter(User.id == u1["id"]).first()
    old_hash = db_u1.password_hash

    # Actualización parcial: rol y contraseña
    upd_pw = client.put(
        f"/api/v1/users/{u1['id']}",
        json={"rol": "Empleado", "password": "NewPassword2"},
        headers=admin_headers,
    )
    assert upd_pw.status_code == 200
    upd_data = upd_pw.json()
    assert upd_data["rol"] == "Empleado"
    assert upd_data["email"] == "uno@store.com"
    assert "password" not in upd_data
    assert "password_hash" not in upd_data

    db_session.refresh(db_u1)
    assert db_u1.password_hash != old_hash
    assert verify_password("OldPassword1", db_u1.password_hash) is False
    assert verify_password("NewPassword2", db_u1.password_hash) is True

    # Actualizar con su propio email (cambiando mayúsculas) -> 200
    own_email = client.put(
        f"/api/v1/users/{u1['id']}",
        json={"email": "  UNO@store.COM "},
        headers=admin_headers,
    )
    assert own_email.status_code == 200
    assert own_email.json()["email"] == "uno@store.com"

    # Conflicto con email de otro usuario (case-insensitive) -> 400
    dup_email = client.put(
        f"/api/v1/users/{u1['id']}",
        json={"email": "DOS@STORE.COM"},
        headers=admin_headers,
    )
    assert dup_email.status_code == 400

    # Rechazo de null explícito en campos requeridos -> 422
    for field in ("email", "rol", "activo", "password"):
        null_resp = client.put(f"/api/v1/users/{u1['id']}", json={field: None}, headers=admin_headers)
        assert null_resp.status_code == 422

    # Usuario inexistente -> 404
    assert client.put("/api/v1/users/9999", json={"rol": "Admin"}, headers=admin_headers).status_code == 404


def test_soft_delete_user_preserves_row_and_404(client, db_session, admin_headers):
    created = client.post(
        "/api/v1/users/",
        json={"email": "baja@store.com", "password": "Password123", "rol": "Empleado"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    user_id = created.json()["id"]

    deleted = client.delete(f"/api/v1/users/{user_id}", headers=admin_headers)
    assert deleted.status_code == 200
    del_data = deleted.json()
    assert del_data["id"] == user_id
    assert del_data["activo"] is False

    # El registro sigue existiendo físicamente en la base de datos
    db_user = db_session.query(User).filter(User.id == user_id).first()
    assert db_user is not None
    assert db_user.activo is False

    # Sigue siendo consultable por ID y por filtro activo=false
    fetched = client.get(f"/api/v1/users/{user_id}", headers=admin_headers)
    assert fetched.status_code == 200
    assert fetched.json()["activo"] is False

    inactive_list = client.get("/api/v1/users/?activo=false", headers=admin_headers).json()
    assert any(u["id"] == user_id for u in inactive_list)

    # 404 si el usuario no existe
    assert client.delete("/api/v1/users/9999", headers=admin_headers).status_code == 404
