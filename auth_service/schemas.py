"""Esquemas Pydantic de entrada y salida del auth-service."""

from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field


class RegistroIn(BaseModel):
    """Datos para registrarse como vecino."""

    nombre: str = Field(..., min_length=2, max_length=100, examples=["Lucía Martín"])
    email: EmailStr = Field(..., examples=["lucia@example.com"])
    password: str = Field(..., min_length=8, max_length=128, examples=["clave-segura"])


class AdministradorIn(RegistroIn):
    """Datos para dar de alta a otro administrador de fincas."""

    num_colegiado: str = Field("", max_length=30, examples=["MAD-1234"])


class CambioRolIn(BaseModel):
    """Nuevo rol de un vecino."""

    rol: Literal["presidente", "vecino"]


class UsuarioOut(BaseModel):
    """Datos públicos de un usuario (nunca la contraseña)."""

    id: int
    nombre: str
    email: str
    rol: str
    num_colegiado: Optional[str] = None
    fecha_nombramiento: Optional[str] = None


class TokenOut(BaseModel):
    """Respuesta del login."""

    access_token: str
    token_type: str = "bearer"


class RegistroOut(TokenOut):
    """Respuesta del registro: el usuario creado y ya un token para usarlo."""

    usuario: UsuarioOut


class TokenInfoOut(BaseModel):
    """Datos contenidos en un token válido."""

    id: int
    nombre: str
    email: str
    rol: str
