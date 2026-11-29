# Sprint 11: Módulo de Movimientos de Inventario y Panel CRUD Demo

**Proyecto:** Sistema Backend de Gestión de Inventarios y API REST  
**Destinatario:** Comercio / Distribuidora de Cómics, Manga, Figuras y Coleccionables.  
**Estado:** ✅ Completado  

---

## 1. Objetivos del Sprint

* [x] Implementar `StockCRUD` (`app/crud/stock.py`) con actualización atómica del inventario en la misma transacción de base de datos (usando bloqueo de fila `.with_for_update()`):
  * **`Ingreso` (US-05):** suma la cantidad al `stock_actual` (restringido a `Admin` y `Empleado`).
  * **`Venta` (US-06):** valida stock suficiente antes de confirmar (`400 Bad Request` sin mutar el stock ni registrar movimiento si es insuficiente) y descuenta automáticamente del `stock_actual` (permitido a `Cliente`, `Empleado` y `Admin`).
  * **`Ajuste`:** fija `stock_actual` al valor positivo indicado (restringido a `Admin` y `Empleado`).
* [x] Conectar `POST /api/v1/stock/movements` y `GET /api/v1/stock/movements` a PostgreSQL registrando siempre el usuario operador (`id_usuario = current_user.id`), con filtros por `id_producto`, `tipo_movimiento`, `id_usuario` y paginación ordenada de más reciente a más antiguo.
* [x] Agregar primera página web CRUD de demostración (`/panel`, archivos estáticos en `app/static/`) servida directamente por FastAPI para mostrar avance en vivo (login/registro JWT, buscador y CRUD de productos, catálogos y movimientos de stock).
* [x] Escribir pruebas automatizadas (`tests/test_stock_movements.py`) y validar flujo real contra PostgreSQL.

---

## 2. Archivos Creados / Modificados

* `app/crud/stock.py`, `app/crud/__init__.py`: `StockCRUD` (`get_movements`, `register_movement`).
* `app/schemas/stock.py`, `app/api/v1/endpoints/stock.py`: Validaciones y endpoints reales de movimientos de stock.
* `app/main.py`, `app/static/index.html`, `app/static/styles.css`, `app/static/app.js`: Panel web CRUD simple en `/panel`.
* `tests/test_stock_movements.py`, `tests/test_api_contract.py`: Suite de pruebas completa (**43 passed, 0 failures**) y smoke test E2E en PostgreSQL.
