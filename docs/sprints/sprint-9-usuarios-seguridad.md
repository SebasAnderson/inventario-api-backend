# Sprint 9: Módulo de Usuarios y Seguridad

**Proyecto:** Sistema Backend de Gestión de Inventarios y API REST  
**Destinatario:** Comercio / Distribuidora de Cómics, Manga, Figuras y Coleccionables.  
**Estado:** ✅ Completado  

---

## 1. Objetivos del Sprint

* [x] Incorporar cifrado seguro de contraseñas mediante hashing **Bcrypt** (`bcrypt>=4.0.0`, `app/core/security.py` con `hash_password` y `verify_password`, soporte UTF-8 y límite de 72 bytes).
* [x] Implementar el repositorio `UserCRUD` (`app/crud/user.py`) conectado a la tabla `usuarios` en PostgreSQL con soporte de roles (`Admin`, `Empleado`, `Cliente`), búsqueda por email insensible a mayúsculas, hashing automático en alta/actualización y baja lógica (*Soft Delete*).
* [x] Conectar los endpoints de `/api/v1/users/` a PostgreSQL (`GET /`, `POST /`, `POST /register`, `GET /{user_id}`, `PUT /{user_id}`, `DELETE /{user_id}`):
  * **US-01 (Gestión de cuentas):** alta con roles, filtros por `activo`/`rol`, modificación y baja lógica (`activo=False`) preservando el historial.
  * **US-02 (Registro de clientes):** endpoint `POST /api/v1/users/register` que crea cuentas con rol `Cliente` y `activo=True`.
  * Prevención de emails duplicados (`400 Bad Request`), manejo de `404 Not Found` y protección total para no exponer jamás `password` ni `password_hash` en las respuestas.
* [x] Escribir suite de pruebas automatizadas (`tests/test_user_security.py`) y validar flujo real contra PostgreSQL.

---

## 2. Archivos Creados / Modificados

* `requirements.txt`: Dependencia `bcrypt>=4.0.0`.
* `app/core/security.py`: Funciones `hash_password` y `verify_password` sobre `bcrypt`.
* `app/schemas/user.py`, `app/schemas/__init__.py`: Normalización de email a minúsculas, esquema `UserRegister`, validación de longitud en bytes UTF-8 y rechazo de `null` en campos obligatorios de `UserUpdate`.
* `app/crud/user.py`, `app/crud/__init__.py`: Repositorio `UserCRUD` con `get_by_email`, `get_all` filtrado, `create`, `update` y `soft_delete`.
* `app/api/v1/endpoints/users.py`: Endpoints reales conectados a PostgreSQL.
* `tests/test_user_security.py`: 12 casos de prueba cubriendo hashing Bcrypt, registro, CRUD, validaciones y soft delete.

---

## 3. Verificación y Testing

```text
tests/test_api_contract.py ....
tests/test_catalog_crud.py .......
tests/test_product_crud.py ...
tests/test_product_search.py ...
tests/test_user_security.py ............
29 passed in 6.28s
```
* Smoke test end-to-end ejecutado contra PostgreSQL (`comic_store_db`, puerto `5229`): registro con hash Bcrypt verificado en base de datos, baja lógica (`activo=False`) y limpieza final verificadas exitosamente.
