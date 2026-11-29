from typing import List, Optional
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.stock_movement import StockMovement
from app.schemas.common import StockMovementType
from app.schemas.stock import StockMovementCreate


class StockCRUD:
    """Operaciones CRUD y lógica transaccional para movimientos de inventario."""

    def get_movements(
        self,
        db: Session,
        id_producto: Optional[int] = None,
        tipo_movimiento: Optional[StockMovementType] = None,
        id_usuario: Optional[int] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> List[StockMovement]:
        """Lista el historial de movimientos con filtros opcionales, del más reciente al más antiguo."""
        query = db.query(StockMovement)

        if id_producto is not None:
            query = query.filter(StockMovement.id_producto == id_producto)
        if tipo_movimiento is not None:
            tipo_val = (
                tipo_movimiento.value
                if isinstance(tipo_movimiento, StockMovementType)
                else str(tipo_movimiento)
            )
            query = query.filter(StockMovement.tipo_movimiento == tipo_val)
        if id_usuario is not None:
            query = query.filter(StockMovement.id_usuario == id_usuario)

        return (
            query.order_by(StockMovement.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def register_movement(
        self,
        db: Session,
        movement_in: StockMovementCreate,
        user_id: int,
    ) -> StockMovement:
        """Registra un movimiento de stock y actualiza el stock_actual del producto en una única transacción."""
        if movement_in.cantidad <= 0:
            raise ValueError("La cantidad del movimiento debe ser mayor a cero.")

        product = (
            db.query(Product)
            .filter(Product.id == movement_in.id_producto)
            .with_for_update()
            .first()
        )
        if not product:
            raise LookupError(f"Producto con ID {movement_in.id_producto} no encontrado.")

        if movement_in.tipo_movimiento == StockMovementType.INGRESO:
            product.stock_actual += movement_in.cantidad
        elif movement_in.tipo_movimiento == StockMovementType.VENTA:
            if product.stock_actual < movement_in.cantidad:
                raise ValueError(
                    f"Stock insuficiente para '{product.titulo_nombre}'. "
                    f"Disponible: {product.stock_actual}, solicitado: {movement_in.cantidad}."
                )
            product.stock_actual -= movement_in.cantidad
        elif movement_in.tipo_movimiento == StockMovementType.AJUSTE:
            product.stock_actual = movement_in.cantidad
        else:
            raise ValueError(f"Tipo de movimiento no soportado: {movement_in.tipo_movimiento}")

        movement = StockMovement(
            id_producto=product.id,
            id_usuario=user_id,
            tipo_movimiento=movement_in.tipo_movimiento.value,
            cantidad=movement_in.cantidad,
        )
        db.add(movement)
        db.commit()
        db.refresh(movement)
        return movement


stock = StockCRUD()
