from typing import List, Optional, Union
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.crud.base import CRUDBase
from app.models.user import User
from app.schemas.common import UserRole
from app.schemas.user import UserCreate, UserRegister, UserUpdate


class UserCRUD(CRUDBase[User, UserCreate, UserUpdate]):
    """Operaciones CRUD para la gestión de usuarios, roles y baja lógica."""

    def get_by_email(self, db: Session, email: str) -> Optional[User]:
        normalized = email.strip().lower()
        return db.query(User).filter(func.lower(User.email) == normalized).first()

    def get_all(
        self,
        db: Session,
        skip: int = 0,
        limit: int = 100,
        activo: Optional[bool] = None,
        rol: Optional[UserRole] = None,
    ) -> List[User]:
        query = db.query(User)
        if activo is not None:
            query = query.filter(User.activo == activo)
        if rol is not None:
            query = query.filter(User.rol == rol.value)
        return query.order_by(User.id).offset(skip).limit(limit).all()

    def create(self, db: Session, obj_in: Union[UserCreate, UserRegister]) -> User:
        rol = obj_in.rol.value if isinstance(obj_in.rol, UserRole) else str(obj_in.rol)
        db_obj = User(
            email=obj_in.email.strip().lower(),
            password_hash=hash_password(obj_in.password),
            rol=rol,
            activo=obj_in.activo,
        )
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: User, obj_in: UserUpdate) -> User:
        update_data = obj_in.model_dump(exclude_unset=True)

        if "password" in update_data:
            raw_password = update_data.pop("password")
            if raw_password is not None:
                update_data["password_hash"] = hash_password(raw_password)

        if "rol" in update_data and update_data["rol"] is not None:
            rol_val = update_data["rol"]
            update_data["rol"] = rol_val.value if isinstance(rol_val, UserRole) else str(rol_val)

        if "email" in update_data and update_data["email"] is not None:
            update_data["email"] = update_data["email"].strip().lower()

        for field, value in update_data.items():
            setattr(db_obj, field, value)

        db.commit()
        db.refresh(db_obj)
        return db_obj

    def soft_delete(self, db: Session, db_obj: User) -> User:
        """Desactiva lógicamente al usuario sin eliminar su registro ni historial."""
        db_obj.activo = False
        db.commit()
        db.refresh(db_obj)
        return db_obj


user = UserCRUD(User)
