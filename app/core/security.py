import bcrypt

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
    if not plain_password or not hashed_password:
        return False

    plain_bytes = plain_password.encode("utf-8")
    if len(plain_bytes) > MAX_BCRYPT_PASSWORD_BYTES:
        return False

    try:
        return bcrypt.checkpw(plain_bytes, hashed_password.encode("utf-8"))
    except ValueError:
        return False
