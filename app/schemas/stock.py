from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.common import StockMovementType
from app.schemas.product import ProductResponse


class StockMovementBase(BaseModel):
    id_producto: int = Field(..., examples=[1])
    tipo_movimiento: StockMovementType = Field(
        ...,
        description=(
            "Tipo de movimiento: 'Ingreso' suma al stock, 'Venta' descuenta del stock "
            "y 'Ajuste' fija el stock_actual al valor positivo indicado."
        ),
        examples=[StockMovementType.INGRESO],
    )
    cantidad: int = Field(
        ...,
        gt=0,
        description=(
            "Cantidad positiva de unidades. Para 'Ajuste', fija el stock_actual "
            "directamente al valor positivo indicado."
        ),
        examples=[10],
    )


class StockMovementCreate(StockMovementBase):
    id_producto: int = Field(..., ge=1, examples=[1])


class StockMovementResponse(StockMovementBase):
    id: int = Field(..., examples=[1])
    id_usuario: int = Field(..., examples=[2])
    fecha_movimiento: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = ConfigDict(from_attributes=True)


class LowStockAlert(BaseModel):
    producto: ProductResponse
    stock_actual: int = Field(..., examples=[2])
    stock_minimo_umbral: int = Field(..., examples=[3])
    nivel_alerta: Literal["CRITICO", "BAJO"] = Field(..., examples=["BAJO"])
    mensaje: str = Field(..., examples=["Alerta: Stock bajo (2 unidades), igual o inferior al umbral (3)."])

