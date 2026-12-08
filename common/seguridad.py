"""Emisión y verificación de tokens JWT, y dependencias de FastAPI para proteger rutas.

Los tres microservicios comparten el secreto JWT_SECRET, así cada uno puede
verificar el token por su cuenta sin preguntar al auth-service en cada petición
(los servicios no guardan estado de sesión). Solo el auth-service emite tokens.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from common import config
from models.enums import Rol

# Lee la cabecera "Authorization: Bearer <token>". tokenUrl lo usa el botón Authorize de /docs.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=config.LOGIN_URL)


@dataclass(frozen=True)
class UsuarioToken:
    """Datos del usuario que viajan dentro del token (claims)."""

    id: int
    nombre: str
    email: str
    rol: Rol
    token: str

    def tiene_rol(self, *roles: Rol) -> bool:
        """Indica si el usuario tiene alguno de los roles indicados."""
        return self.rol in roles


def crear_token(usuario_id: int, nombre: str, email: str, rol: Rol) -> str:
    """Crea un token JWT firmado que caduca a los JWT_EXPIRE_MINUTES minutos."""
    ahora = datetime.now(timezone.utc)
    claims = {
        "sub": str(usuario_id),
        "nombre": nombre,
        "email": email,
        "rol": Rol(rol).value,
        "iat": ahora,
        "exp": ahora + timedelta(minutes=config.JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(claims, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def _no_autorizado(detalle: str) -> HTTPException:
    """Error 401 con la cabecera que indica que hace falta un token Bearer."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detalle,
        headers={"WWW-Authenticate": "Bearer"},
    )


def verificar_token(token: str) -> UsuarioToken:
    """Comprueba la firma y la caducidad del token y devuelve sus datos (401 si no vale)."""
    try:
        claims = jwt.decode(
            token,
            config.JWT_SECRET,
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
        )
        return UsuarioToken(
            id=int(claims["sub"]),
            nombre=str(claims["nombre"]),
            email=str(claims["email"]),
            rol=Rol(claims["rol"]),
            token=token,
        )
    except jwt.ExpiredSignatureError as error:
        raise _no_autorizado("El token ha caducado, vuelve a iniciar sesión") from error
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError) as error:
        raise _no_autorizado("Token no válido") from error


def get_usuario_actual(token: str = Depends(oauth2_scheme)) -> UsuarioToken:
    """Dependencia de FastAPI: exige un token válido y devuelve el usuario (RNF-03)."""
    return verificar_token(token)


def requiere_rol(*roles: Rol) -> Callable[..., UsuarioToken]:
    """Dependencia de FastAPI: exige token válido y uno de los roles indicados (403 si no)."""

    def _dependencia(usuario: UsuarioToken = Depends(get_usuario_actual)) -> UsuarioToken:
        if not usuario.tiene_rol(*roles):
            permitidos = ", ".join(Rol(r).value for r in roles)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operación reservada a: {permitidos}",
            )
        return usuario

    return _dependencia
