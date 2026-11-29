# Sprint 10: Autenticación JWT y Protección de Rutas

**Proyecto:** Sistema Backend de Gestión de Inventarios y API REST  
**Destinatario:** Comercio / Distribuidora de Cómics, Manga, Figuras y Coleccionables.  
**Estado:** ✅ Completado  

---

## 1. Objetivos del Sprint

* [x] Incorporar librería **PyJWT** (`PyJWT>=2.9.0`) y parámetros de configuración (`SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`) en `app/core/config.py`, `.env.example` y `.env`.
* [x] Implementar emisión y decodificación de tokens JWT (`create_access_token`, `decode_access_token`) en `app/core/security.py` con claims `sub`, `rol`, `iat` y `exp` en UTC.
* [x] Implementar dependencias de autenticación y autorización por roles en `app/api/deps.py`:
  * `HTTPBearer` con respuesta `401 Unauthorized` (`WWW-Authenticate: Bearer`) ante tokens faltantes, inválidos o expirados.
  * Bloqueo `403 Forbidden` para usuarios inactivos o con permisos insuficientes.
  * `require_admin` (`Admin`) y `require_staff` (`Admin`, `Empleado`).
* [x] Implementar `POST /api/v1/auth/login` real contra PostgreSQL (verificación de contraseña Bcrypt) y `GET /api/v1/auth/me`.
* [x] Proteger rutas sensibles según matriz de roles del Sprint 1:
  * Gestión de `/api/v1/users/` exclusiva para `Admin` (manteniendo `POST /api/v1/users/register` público para US-02).
  * Operaciones de escritura (`POST`, `PUT`, `DELETE`) en `/publishers`, `/franchises`, `/demographics` y `/products` restringidas a `Admin` y `Empleado`; lecturas públicas (US-07).
* [x] Incluir script idempotente de carga demo (`scripts/seed_demo.py`) y suite de pruebas automatizadas (`tests/test_auth_jwt.py`).

---

## 2. Archivos Creados / Modificados

* `requirements.txt`, `.env.example`, `app/core/config.py`, `app/core/security.py`
* `app/api/deps.py`
* `app/api/v1/endpoints/auth.py`, `users.py`, `publishers.py`, `franchises.py`, `demographics.py`, `products.py`
* `scripts/seed_demo.py`
* `tests/test_auth_jwt.py` y actualización de autenticación Bearer en `tests/test_catalog_crud.py`, `tests/test_product_crud.py`, `tests/test_user_security.py`.
