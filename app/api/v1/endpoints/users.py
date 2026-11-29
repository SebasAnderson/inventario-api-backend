from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.crud import user as crud_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import UserRole
from app.schemas.user import UserCreate, UserRegister, UserResponse, UserUpdate

router = APIRouter()


def _get_user_or_404(db: Session, user_id: int) -> User:
    db_user = crud_user.get_by_id(db, user_id)
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Usuario con ID {user_id} no encontrado.",
        )
    return db_user


def _ensure_unique_email(
    db: Session,
    email: str,
    exclude_user_id: Optional[int] = None,
) -> None:
    existing = crud_user.get_by_email(db, email)
    if existing and existing.id != exclude_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ya existe un usuario registrado con el email '{email}'.",
        )


def _create_user_record(db: Session, user_in: UserCreate) -> User:
    _ensure_unique_email(db, user_in.email)
    try:
        return crud_user.create(db, user_in)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ya existe un usuario registrado con el email '{user_in.email}'.",
        )


@router.get(
    "/",
    response_model=List[UserResponse],
    dependencies=[Depends(require_admin)],
    summary="Listar usuarios",
    description="Obtiene el listado de usuarios registrados con paginación y filtros opcionales por estado activo y rol.",
)
def list_users(
    skip: int = Query(0, ge=0, description="Cantidad de registros a omitir"),
    limit: int = Query(100, ge=1, le=100, description="Máximo de registros a devolver"),
    activo: Optional[bool] = Query(None, description="Filtrar por estado activo (true/false)"),
    rol: Optional[UserRole] = Query(None, description="Filtrar por rol del usuario"),
    db: Session = Depends(get_db),
):
    return crud_user.get_all(db, skip=skip, limit=limit, activo=activo, rol=rol)


@router.post(
    "/",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Crear usuario",
    description="Registra un nuevo usuario con un rol específico y contraseña hasheada con Bcrypt.",
)
def create_user(user_in: UserCreate, db: Session = Depends(get_db)):
    return _create_user_record(db, user_in)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registro público de cliente",
    description="Registra un nuevo usuario cliente (US-02) asignando siempre rol 'Cliente' y estado activo.",
)
def register_user(user_in: UserRegister, db: Session = Depends(get_db)):
    client_user = UserCreate(
        email=user_in.email,
        password=user_in.password,
        rol=UserRole.CLIENTE,
        activo=True,
    )
    return _create_user_record(db, client_user)


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_admin)],
    summary="Obtener usuario por ID",
    description="Retorna el perfil y rol de un usuario en base a su identificador.",
)
def get_user(
    user_id: int = Path(..., description="ID del usuario", ge=1),
    db: Session = Depends(get_db),
):
    return _get_user_or_404(db, user_id)


@router.put(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_admin)],
    summary="Actualizar usuario",
    description="Modifica los datos de un usuario existente validando unicidad de email.",
)
def update_user(
    user_in: UserUpdate,
    user_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
):
    db_user = _get_user_or_404(db, user_id)
    if user_in.email is not None:
        _ensure_unique_email(db, user_in.email, exclude_user_id=user_id)

    try:
        return crud_user.update(db, db_user, user_in)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo actualizar el usuario por un conflicto de unicidad en el email.",
        )


@router.delete(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_admin)],
    summary="Baja lógica de usuario (Soft Delete)",
    description="Desactiva a un usuario (activo=False) sin eliminar físicamente su historial de operaciones.",
)
def delete_user(
    user_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
):
    db_user = _get_user_or_404(db, user_id)
    return crud_user.soft_delete(db, db_user)
