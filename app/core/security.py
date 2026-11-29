from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Optional

import bcrypt
import jwt

from app.core.config import settings

MAX_BCRYPT_PASSWORD_BYTES = 72


def hash_password(password: str) -> str:
    """Genera un hash Bcrypt seguro a partir de una contraseña en texto plano."""
    if not isinstance(password, str) or not password:
        raise ValueError("La contraseña no puede estar vacía.")

    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError(
            f"La contraseña no puede superar los {MAX_BCRYPT_PASSWORD_BYTES} bytes en UTF-8."
        )

    hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica si una contraseña en texto plano coincide con un hash Bcrypt."""
    if (
        not isinstance(plain_password, str)
        or not isinstance(hashed_password, str)
        or not plain_password
        or not hashed_password
    ):
        return False

    plain_bytes = plain_password.encode("utf-8")
    if len(plain_bytes) > MAX_BCRYPT_PASSWORD_BYTES:
        return False

    try:
        return bcrypt.checkpw(plain_bytes, hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    subject: str | int,
    role: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Genera un token JWT Bearer firmado con HS256 y expiración en UTC."""
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    role_value = role.value if isinstance(role, Enum) else str(role)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "rol": role_value,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decodifica y valida un token JWT Bearer, lanzando jwt.InvalidTokenError si falla."""
    if not isinstance(token, str) or not token.strip():
        raise jwt.InvalidTokenError("Token vacío o inválido.")
    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
