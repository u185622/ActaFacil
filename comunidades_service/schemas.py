"""Esquemas Pydantic de entrada y salida del comunidades-service."""

from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class ComunidadIn(BaseModel):
    """Datos para crear una comunidad."""

    nombre: str = Field(..., min_length=2, max_length=120, examples=["Residencial Los Olmos"])
    direccion: str = Field(..., min_length=2, max_length=200, examples=["Calle Mayor 10, Madrid"])


class ViviendaIn(BaseModel):
    """Datos para registrar una vivienda."""

    piso: str = Field(..., min_length=1, max_length=20, examples=["2ºB"])
    coeficiente: float = Field(..., gt=0, le=100, examples=[12.5])


class ViviendaOut(BaseModel):
    """Vivienda con los ids de sus vecinos."""

    id: int
    piso: str
    coeficiente: float
    vecinos: List[int] = []


class ComunidadOut(BaseModel):
    """Datos de una comunidad."""

    id: int
    nombre: str
    direccion: str
    administrador_id: int
    presidente_id: Optional[int] = None
    coeficiente_total: float
    viviendas: List[ViviendaOut] = []


class InvitacionOut(BaseModel):
    """Código de invitación generado y el enlace para compartirlo."""

    codigo: str
    enlace: str


class InvitacionInfoOut(BaseModel):
    """Lo que ve quien abre el enlace de invitación."""

    comunidad_id: int
    comunidad: str
    direccion: str
    viviendas_libres: List[ViviendaOut]
    instrucciones: str


class UnirseIn(BaseModel):
    """Datos para entrar en una comunidad con un código de invitación."""

    codigo: str = Field(..., min_length=8, max_length=64)
    vivienda_id: int = Field(..., gt=0)


class RegistroInvitacionIn(BaseModel):
    """Registro en un solo paso desde el enlace de invitación."""

    vivienda_id: int = Field(..., gt=0)
    nombre: str = Field(..., min_length=2, max_length=100, examples=["Lucía Martín"])
    email: EmailStr = Field(..., examples=["lucia@example.com"])
    password: str = Field(..., min_length=8, max_length=128)


class ViviendaResumenOut(BaseModel):
    """Vivienda de un vecino."""

    id: int
    piso: str
    coeficiente: float


class VecinoOut(BaseModel):
    """Vecino de la comunidad con su vivienda."""

    id: int
    nombre: str
    email: str
    rol: str
    vivienda: Optional[ViviendaResumenOut] = None
    fecha_nombramiento: Optional[str] = None


class RegistroInvitacionOut(BaseModel):
    """Resultado del registro con invitación: el vecino creado y su token."""

    usuario: VecinoOut
    comunidad_id: int
    access_token: str
    token_type: str = "bearer"


class PresidenteIn(BaseModel):
    """Vecino que se nombra presidente."""

    usuario_id: int = Field(..., gt=0)
