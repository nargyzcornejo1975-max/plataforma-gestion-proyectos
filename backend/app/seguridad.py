"""Contraseñas y fichas de sesión."""
import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()
LARGO_MINIMO = 12
# Hash de una clave al azar: se verifica cuando el correo no existe, para no revelarlo por el tiempo de respuesta.
_SEÑUELO = _hasher.hash(secrets.token_hex(32))


def cifrar(clave: str) -> str:
    if len(clave) < LARGO_MINIMO:
        raise ValueError(f"La contraseña necesita al menos {LARGO_MINIMO} caracteres.")
    return _hasher.hash(clave)


def coincide(hash_guardado: str | None, clave: str) -> bool:
    try:
        return _hasher.verify(hash_guardado or _SEÑUELO, clave) and hash_guardado is not None
    except (VerificationError, InvalidHashError):
        return False


def nueva_ficha() -> str:
    return secrets.token_urlsafe(32)


def huella(ficha: str) -> str:
    # En la base solo queda la huella: quien lea la tabla no puede usar las sesiones.
    return hashlib.sha256(ficha.encode()).hexdigest()
