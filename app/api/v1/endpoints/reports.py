import csv
import io
from datetime import datetime, timezone
from typing import List, Literal, Optional, Union

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import require_staff
from app.core.config import settings
from app.crud import report as crud_report
from app.db.session import get_db
from app.schemas.report import (
    InventoryExportRow,
    InventoryJsonExportResponse,
    InventorySummaryResponse,
    TopSellingProduct,
)

router = APIRouter(dependencies=[Depends(require_staff)])

CSV_COLUMNS = [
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


def _resolve_threshold(threshold: Optional[int]) -> int:
    return settings.LOW_STOCK_THRESHOLD if threshold is None else threshold


def _render_inventory_csv(rows: List[InventoryExportRow]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.titulo_nombre,
                row.tipo_producto,
                row.franquicia,
                row.editorial or "",
                row.demografia or "",
                row.numero_tomo or "",
                row.isbn or "",
                row.marca_fabricante or "",
                f"{row.precio_venta:.2f}",
                row.stock_actual,
                f"{row.valor_stock:.2f}",
                row.estado_stock,
            ]
        )
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


@router.get(
    "/inventory-summary",
    response_model=InventorySummaryResponse,
    summary="Resumen general del inventario",
    description=(
        "Calcula métricas globales del catálogo (cantidad de productos, unidades totales, "
        "valorización monetaria, productos sin stock y con stock bajo) más desglose por tipo."
    ),
)
def get_inventory_summary(
    threshold: Optional[int] = Query(
        None,
        ge=0,
        description="Umbral máximo de stock para clasificar productos con stock bajo",
    ),
    db: Session = Depends(get_db),
):
    effective_threshold = _resolve_threshold(threshold)
    return crud_report.get_inventory_summary(db, threshold=effective_threshold)


@router.get(
    "/top-selling",
    response_model=List[TopSellingProduct],
    summary="Ranking de productos más vendidos",
    description=(
        "Devuelve los productos con mayor volumen de unidades vendidas según los movimientos "
        "históricos de tipo 'Venta'."
    ),
)
def get_top_selling_products(
    limit: int = Query(10, ge=1, le=50, description="Cantidad máxima de productos en el ranking"),
    db: Session = Depends(get_db),
):
    return crud_report.get_top_selling(db, limit=limit)


@router.get(
    "/inventory-export",
    response_model=InventoryJsonExportResponse,
    summary="Exportar inventario (CSV o JSON)",
    description=(
        "Genera un reporte completo del inventario actual con clasificaciones y valorización "
        "en formato CSV (UTF-8 con BOM) o JSON estructurado."
    ),
)
def export_inventory(
    format: Literal["csv", "json"] = Query("csv", description="Formato de exportación ('csv' o 'json')"),
    threshold: Optional[int] = Query(
        None,
        ge=0,
        description="Umbral máximo de stock para etiquetar estado_stock ('AGOTADO', 'BAJO', 'OK')",
    ),
    db: Session = Depends(get_db),
) -> Union[Response, InventoryJsonExportResponse]:
    effective_threshold = _resolve_threshold(threshold)
    rows = crud_report.get_export_rows(db, threshold=effective_threshold)

    if format == "csv":
        csv_bytes = _render_inventory_csv(rows)
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="inventario_reporte.csv"'},
        )

    summary = crud_report.get_inventory_summary(db, threshold=effective_threshold)
    return InventoryJsonExportResponse(
        generado_en=datetime.now(timezone.utc),
        resumen=summary,
        productos=rows,
    )
