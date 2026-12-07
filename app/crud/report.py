from decimal import Decimal, ROUND_HALF_UP
from typing import List

from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from app.models.product import Product
from app.models.stock_movement import StockMovement
from app.schemas.common import StockMovementType
from app.schemas.report import (
    InventoryExportRow,
    InventorySummaryResponse,
    TopSellingProduct,
    TypeInventoryBreakdown,
)

TWO_DECIMALS = Decimal("0.01")


def _to_money(value: object) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)


class ReportCRUD:
    """Consultas de agregación y reportes sobre inventario y movimientos de stock."""

    def get_inventory_summary(self, db: Session, threshold: int) -> InventorySummaryResponse:
        totals_row = (
            db.query(
                func.count(Product.id).label("total_productos"),
                func.coalesce(func.sum(Product.stock_actual), 0).label("total_unidades"),
                func.coalesce(func.sum(Product.precio_venta * Product.stock_actual), 0).label(
                    "valor_total_inventario"
                ),
                func.coalesce(func.sum(case((Product.stock_actual == 0, 1), else_=0)), 0).label(
                    "productos_sin_stock"
                ),
                func.coalesce(
                    func.sum(
                        case(
                            ((Product.stock_actual >= 1) & (Product.stock_actual <= threshold), 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label("productos_stock_bajo"),
            )
            .one()
        )

        breakdown_rows = (
            db.query(
                Product.tipo_producto.label("tipo_producto"),
                func.count(Product.id).label("cantidad_productos"),
                func.coalesce(func.sum(Product.stock_actual), 0).label("total_unidades"),
                func.coalesce(func.sum(Product.precio_venta * Product.stock_actual), 0).label(
                    "valor_monetario"
                ),
            )
            .group_by(Product.tipo_producto)
            .order_by(Product.tipo_producto.asc())
            .all()
        )

        desglose = [
            TypeInventoryBreakdown(
                tipo_producto=row.tipo_producto,
                cantidad_productos=int(row.cantidad_productos or 0),
                total_unidades=int(row.total_unidades or 0),
                valor_monetario=_to_money(row.valor_monetario),
            )
            for row in breakdown_rows
        ]

        return InventorySummaryResponse(
            total_productos=int(totals_row.total_productos or 0),
            total_unidades=int(totals_row.total_unidades or 0),
            valor_total_inventario=_to_money(totals_row.valor_total_inventario),
            productos_sin_stock=int(totals_row.productos_sin_stock or 0),
            productos_stock_bajo=int(totals_row.productos_stock_bajo or 0),
            umbral_stock_bajo=threshold,
            desglose_por_tipo=desglose,
        )

    def get_top_selling(self, db: Session, limit: int = 10) -> List[TopSellingProduct]:
        total_sold_expr = func.coalesce(func.sum(StockMovement.cantidad), 0).label("total_vendido")
        ops_count_expr = func.count(StockMovement.id).label("cantidad_operaciones")

        rows = (
            db.query(
                Product.id.label("id_producto"),
                Product.titulo_nombre.label("titulo_nombre"),
                Product.tipo_producto.label("tipo_producto"),
                Product.precio_venta.label("precio_venta_actual"),
                Product.stock_actual.label("stock_actual"),
                total_sold_expr,
                ops_count_expr,
            )
            .join(StockMovement, StockMovement.id_producto == Product.id)
            .filter(StockMovement.tipo_movimiento == StockMovementType.VENTA.value)
            .group_by(
                Product.id,
                Product.titulo_nombre,
                Product.tipo_producto,
                Product.precio_venta,
                Product.stock_actual,
            )
            .order_by(total_sold_expr.desc(), Product.id.asc())
            .limit(limit)
            .all()
        )

        results: List[TopSellingProduct] = []
        for row in rows:
            total_vendido = int(row.total_vendido or 0)
            precio_actual = _to_money(row.precio_venta_actual)
            results.append(
                TopSellingProduct(
                    id_producto=row.id_producto,
                    titulo_nombre=row.titulo_nombre,
                    tipo_producto=row.tipo_producto,
                    total_vendido=total_vendido,
                    cantidad_operaciones=int(row.cantidad_operaciones or 0),
                    precio_venta_actual=precio_actual,
                    ingresos_estimados=_to_money(precio_actual * total_vendido),
                    stock_actual=int(row.stock_actual),
                )
            )
        return results

    def get_export_rows(self, db: Session, threshold: int) -> List[InventoryExportRow]:
        products = (
            db.query(Product)
            .options(
                joinedload(Product.franquicia),
                joinedload(Product.editorial),
                joinedload(Product.demografia),
            )
            .order_by(Product.id.asc())
            .all()
        )

        rows: List[InventoryExportRow] = []
        for item in products:
            if item.stock_actual == 0:
                estado_stock = "AGOTADO"
            elif item.stock_actual <= threshold:
                estado_stock = "BAJO"
            else:
                estado_stock = "OK"

            precio_venta = _to_money(item.precio_venta)
            rows.append(
                InventoryExportRow(
                    id=item.id,
                    titulo_nombre=item.titulo_nombre,
                    tipo_producto=item.tipo_producto,
                    franquicia=item.franquicia.nombre if item.franquicia else "",
                    editorial=item.editorial.nombre if item.editorial else None,
                    demografia=item.demografia.nombre if item.demografia else None,
                    numero_tomo=item.numero_tomo,
                    isbn=item.isbn,
                    marca_fabricante=item.marca_fabricante,
                    precio_venta=precio_venta,
                    stock_actual=item.stock_actual,
                    valor_stock=_to_money(precio_venta * item.stock_actual),
                    estado_stock=estado_stock,
                )
            )
        return rows


report = ReportCRUD()
