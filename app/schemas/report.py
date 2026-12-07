from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class TypeInventoryBreakdown(BaseModel):
    tipo_producto: str = Field(..., examples=["Manga"])
    cantidad_productos: int = Field(..., ge=0, examples=[10])
    total_unidades: int = Field(..., ge=0, examples=[85])
    valor_monetario: Decimal = Field(..., examples=["765000.00"])


class InventorySummaryResponse(BaseModel):
    total_productos: int = Field(..., ge=0, examples=[20])
    total_unidades: int = Field(..., ge=0, examples=[140])
    valor_total_inventario: Decimal = Field(..., examples=["1850000.00"])
    productos_sin_stock: int = Field(..., ge=0, examples=[2])
    productos_stock_bajo: int = Field(..., ge=0, examples=[4])
    umbral_stock_bajo: int = Field(..., ge=0, examples=[3])
    desglose_por_tipo: List[TypeInventoryBreakdown]


class TopSellingProduct(BaseModel):
    id_producto: int = Field(..., ge=1, examples=[1])
    titulo_nombre: str = Field(..., examples=["Chainsaw Man Vol. 1"])
    tipo_producto: str = Field(..., examples=["Manga"])
    total_vendido: int = Field(..., ge=1, examples=[24])
    cantidad_operaciones: int = Field(..., ge=1, examples=[6])
    precio_venta_actual: Decimal = Field(..., examples=["8500.00"])
    ingresos_estimados: Decimal = Field(..., examples=["204000.00"])
    stock_actual: int = Field(..., ge=0, examples=[5])


class InventoryExportRow(BaseModel):
    id: int = Field(..., ge=1, examples=[1])
    titulo_nombre: str = Field(..., examples=["Chainsaw Man Vol. 1"])
    tipo_producto: str = Field(..., examples=["Manga"])
    franquicia: str = Field(..., examples=["Chainsaw Man"])
    editorial: Optional[str] = Field(None, examples=["Editorial Ivrea"])
    demografia: Optional[str] = Field(None, examples=["Shonen"])
    numero_tomo: Optional[str] = Field(None, examples=["1"])
    isbn: Optional[str] = Field(None, examples=["978-987-807-000-1"])
    marca_fabricante: Optional[str] = Field(None, examples=[None])
    precio_venta: Decimal = Field(..., examples=["8500.00"])
    stock_actual: int = Field(..., ge=0, examples=[15])
    valor_stock: Decimal = Field(..., examples=["127500.00"])
    estado_stock: Literal["AGOTADO", "BAJO", "OK"] = Field(..., examples=["OK"])


class InventoryJsonExportResponse(BaseModel):
    generado_en: datetime
    resumen: InventorySummaryResponse
    productos: List[InventoryExportRow]
