from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_staff
from app.crud import stock as crud_stock
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import StockMovementType, UserRole
from app.schemas.stock import StockMovementCreate, StockMovementResponse

router = APIRouter()


@router.get(
    "/movements",
    response_model=List[StockMovementResponse],
    dependencies=[Depends(require_staff)],
    summary="Listar movimientos de inventario",
    description=(
        "Retorna el registro histórico de ingresos, ventas y ajustes de stock "
        "ordenado del más reciente al más antiguo. Requiere rol Admin o Empleado."
    ),
)
def list_stock_movements(
    id_producto: Optional[int] = Query(
        None, ge=1, description="Filtrar movimientos por producto específico"
    ),
    tipo_movimiento: Optional[StockMovementType] = Query(
        None, description="Filtrar por tipo de movimiento (Ingreso, Venta, Ajuste)"
    ),
    id_usuario: Optional[int] = Query(
        None, ge=1, description="Filtrar movimientos por usuario operador"
    ),
    skip: int = Query(0, ge=0, description="Número de registros a omitir para paginación"),
    limit: int = Query(50, ge=1, le=100, description="Límite máximo de registros por página"),
    db: Session = Depends(get_db),
):
    return crud_stock.get_movements(
        db,
        id_producto=id_producto,
        tipo_movimiento=tipo_movimiento,
        id_usuario=id_usuario,
        skip=skip,
        limit=limit,
    )


@router.post(
    "/movements",
    response_model=StockMovementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar movimiento de stock",
    description=(
        "Registra un movimiento de inventario de forma atómica y actualiza el stock_actual del producto: "
        "'Ingreso' suma la cantidad al stock (solo Admin o Empleado); "
        "'Venta' descuenta la cantidad validando stock suficiente (Cliente, Empleado o Admin); "
        "'Ajuste' fija el stock_actual exactamente al valor positivo indicado en 'cantidad' "
        "(solo Admin o Empleado)."
    ),
)
def create_stock_movement(
    movement_in: StockMovementCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if (
        movement_in.tipo_movimiento in (StockMovementType.INGRESO, StockMovementType.AJUSTE)
        and current_user.rol not in (UserRole.ADMIN.value, UserRole.EMPLEADO.value)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo administradores o empleados pueden registrar ingresos o ajustes de stock.",
        )

    try:
        return crud_stock.register_movement(db, movement_in, user_id=current_user.id)
    except LookupError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo registrar el movimiento por un conflicto de integridad.",
        )
