from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.security import MAX_BCRYPT_PASSWORD_BYTES
from app.schemas.common import UserRole

NON_NULLABLE_UPDATE_FIELDS = ("email", "rol", "activo", "password")


def _normalize_email(value: Optional[str]) -> Optional[str]:
    """Normaliza correos electrónicos eliminando espacios y pasando a minúsculas."""
    if isinstance(value, str):
        return value.strip().lower()
    return value


def _validate_password_bytes(value: Optional[str]) -> Optional[str]:
    """Valida que la contraseña en UTF-8 no exceda el límite de Bcrypt (72 bytes)."""
    if value is not None and len(value.encode("utf-8")) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError(
            f"La contraseña no puede superar los {MAX_BCRYPT_PASSWORD_BYTES} bytes."
        )
    return value


class UserBase(BaseModel):
    email: EmailStr = Field(..., examples=["usuario@ejemplo.com"])
    rol: UserRole = Field(UserRole.CLIENTE, examples=[UserRole.CLIENTE])
    activo: bool = Field(True, examples=[True])

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_email(value)


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, max_length=72, examples=["contraseñaSegura123"])

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        return _validate_password_bytes(value)  # type: ignore[return-value]


class UserRegister(BaseModel):
    """Esquema público de registro de clientes (US-02), siempre con rol Cliente."""

    email: EmailStr = Field(..., examples=["cliente@ejemplo.com"])
    password: str = Field(..., min_length=6, max_length=72, examples=["contraseñaSegura123"])

    @property
    def rol(self) -> UserRole:
        return UserRole.CLIENTE

    @property
    def activo(self) -> bool:
        return True

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        return _validate_password_bytes(value)  # type: ignore[return-value]


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    rol: Optional[UserRole] = None
    activo: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=6, max_length=72)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_email(value)

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: Optional[str]) -> Optional[str]:
        return _validate_password_bytes(value)

    @model_validator(mode="after")
    def reject_null_on_required_fields(self) -> "UserUpdate":
        for field_name in NON_NULLABLE_UPDATE_FIELDS:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"El campo '{field_name}' no puede ser nulo.")
        return self


class UserResponse(UserBase):
    id: int = Field(..., examples=[1])
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = ConfigDict(from_attributes=True)
