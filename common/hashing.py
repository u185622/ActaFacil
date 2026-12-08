"""Cifrado de contraseñas mediante hash (RNF-04).

Se usa passlib con el algoritmo PBKDF2-SHA256: es un estándar (RFC 8018),
añade una sal aleatoria a cada contraseña y no necesita librerías en C.
Las contraseñas nunca se guardan en texto plano, solo su hash.
"""

from passlib.context import CryptContext

_contexto = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hashear_password(password: str) -> str:
    """Devuelve el hash (con sal) de una contraseña en texto plano."""
    return _contexto.hash(password)


def comprobar_password(password: str, password_hash: str) -> bool:
    """Indica si la contraseña coincide con el hash guardado."""
    if not password_hash:
        return False
    try:
        return _contexto.verify(password, password_hash)
    except ValueError:
        # El hash guardado no tiene un formato válido.
        return False
