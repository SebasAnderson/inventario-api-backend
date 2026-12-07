# Sprint 13: Reportes y Métricas Básicas

**Proyecto:** Sistema Backend de Gestión de Inventarios y API REST  
**Destinatario:** Comercio / Distribuidora de Cómics, Manga, Figuras y Coleccionables.  
**Estado:** ✅ Completado  

---

## 1. Objetivos del Sprint

* [x] Crear el módulo de reportes y métricas (`app/schemas/report.py`, `app/crud/report.py`, `app/api/v1/endpoints/reports.py`) registrado en `/api/v1/reports` y protegido con `Depends(require_staff)`.
* [x] Implementar `GET /api/v1/reports/inventory-summary`: total de productos, total de unidades, valor monetario del inventario (`precio_venta * stock_actual`), conteo de agotados y stock bajo, y desglose agrupado por `tipo_producto`.
* [x] Implementar `GET /api/v1/reports/top-selling`: ranking de productos más vendidos agregando `movimientos_stock` de tipo `Venta` (unidades vendidas, cantidad de operaciones e ingresos estimados).
* [x] Implementar `GET /api/v1/reports/inventory-export`: exportación de informe en **CSV** descargable con BOM UTF-8 (`inventario_reporte.csv`, compatible con Excel) o **JSON** estructurado (`generado_en`, `resumen`, `productos`).
* [x] Integrar el dashboard de **Alertas & Reportes** en el panel gótico `/panel` (`app/static/index.html`, `styles.css`, `app.js`): tarjetas KPI, tabla de alertas con acción *"Reponer"*, desglose por tipo, top vendidos y botón de descarga CSV autenticado.
* [x] Escribir pruebas automatizadas (`tests/test_reports.py`) y validar contra PostgreSQL real (**54 passed** en la suite completa).

---

## 2. Archivos Creados / Modificados

* `app/schemas/report.py`, `app/schemas/__init__.py`: DTOs `TypeInventoryBreakdown`, `InventorySummaryResponse`, `TopSellingProduct`, `InventoryExportRow`, `InventoryJsonExportResponse`.
* `app/crud/report.py`, `app/crud/__init__.py`: Agregaciones SQLAlchemy y consultas de exportación.
* `app/api/v1/endpoints/reports.py`, `app/api/v1/router.py`: Endpoints `/inventory-summary`, `/top-selling`, `/inventory-export`.
* `app/static/index.html`, `app/static/styles.css`, `app/static/app.js`: Estética gótica + pestaña interactiva **Alertas & Reportes**.
* `tests/test_reports.py`: Suite completa de métricas, exportación CSV/JSON y control de roles.
