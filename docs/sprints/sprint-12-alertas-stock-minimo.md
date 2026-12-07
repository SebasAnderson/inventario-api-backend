# Sprint 12: Alertas de Stock Mínimo

**Proyecto:** Sistema Backend de Gestión de Inventarios y API REST  
**Destinatario:** Comercio / Distribuidora de Cómics, Manga, Figuras y Coleccionables.  
**Estado:** ✅ Completado  

---

## 1. Objetivos del Sprint

* [x] Definir umbral global configurable `LOW_STOCK_THRESHOLD=3` en `app/core/config.py`, `.env.example` y `.env` (US-08, sin alterar el esquema de la tabla `productos`).
* [x] Implementar `product.get_low_stock(...)` en `app/crud/product.py` filtrando `stock_actual <= threshold`, con filtros opcionales (`tipo_producto`, `id_editorial`, `id_franquicia`), paginación y ordenamiento ascendente por criticidad (`stock_actual ASC, id ASC`).
* [x] Reemplazar el mock del Sprint 4 en `GET /api/v1/products/low-stock` por consulta real a PostgreSQL protegida con `Depends(require_staff)` (`Admin` y `Empleado`).
* [x] Enriquecer `LowStockAlert` (`app/schemas/stock.py`) con `nivel_alerta` (`"CRITICO"` para agotados `stock_actual == 0` y `"BAJO"` para `1 <= stock_actual <= threshold`) y mensajes descriptivos diferenciados.
* [x] Reflejar las alertas visualmente en el panel gótico `/panel` (badge contador en pestaña, tabla de alertas con botón rápido *"Reponer"* y resaltado de stock bajo en Productos).
* [x] Crear pruebas automatizadas en `tests/test_low_stock_alerts.py` y verificar E2E contra PostgreSQL.

---

## 2. Archivos Creados / Modificados

* `app/core/config.py`, `.env.example`: Configuración `LOW_STOCK_THRESHOLD`.
* `app/schemas/stock.py`, `app/crud/product.py`, `app/api/v1/endpoints/products.py`: Lógica real de alertas y control de acceso `require_staff`.
* `tests/test_low_stock_alerts.py`, `tests/test_api_contract.py`: Pruebas de umbrales, criticidad, filtros, paginación y RBAC.
