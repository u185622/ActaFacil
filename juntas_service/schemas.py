"""Esquemas Pydantic de entrada y salida del juntas-actas-service."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from models.enums import SentidoVoto, TipoJunta


class PuntoIn(BaseModel):
    """Punto del orden del día."""

    titulo: str = Field(..., min_length=2, max_length=200, examples=["Aprobación de cuentas"])
    descripcion: str = Field("", max_length=2000)


class JuntaIn(BaseModel):
    """Datos para convocar una junta."""

    comunidad_id: int = Field(..., gt=0)
    fecha: datetime = Field(..., examples=["2026-12-20T18:00:00"])
    tipo: TipoJunta = TipoJunta.ORDINARIA
    lugar: str = Field("", max_length=200, examples=["Portal del edificio"])
    puntos: List[PuntoIn] = Field(..., min_length=1, max_length=50)

    @field_validator("fecha")
    @classmethod
    def fecha_futura(cls, valor: datetime) -> datetime:
        """La junta se convoca para el futuro. Las fechas con zona horaria se pasan a hora local."""
        if valor.tzinfo is not None:
            valor = valor.astimezone().replace(tzinfo=None)
        if valor <= datetime.now():
            raise ValueError("La fecha de la junta tiene que ser futura")
        return valor


class AsistenciaIn(BaseModel):
    """Vecino que asiste a la junta."""

    usuario_id: int = Field(..., gt=0)


class DelegacionIn(BaseModel):
    """Vecino en quien se delega el voto."""

    delegado_id: int = Field(..., gt=0)


class VotoIn(BaseModel):
    """Voto sobre un punto. `en_nombre_de` se usa al votar por delegación."""

    sentido: SentidoVoto
    en_nombre_de: Optional[int] = Field(None, gt=0)


class ConteoOut(BaseModel):
    """Votos y coeficiente sumado de una opción."""

    votos: int
    coeficiente: float


class ResultadoOut(BaseModel):
    """Resultado ponderado de un punto."""

    a_favor: ConteoOut
    en_contra: ConteoOut
    abstencion: ConteoOut
    votos_emitidos: int
    aprobado: bool


class PuntoOut(BaseModel):
    """Punto con su resultado (provisional si la junta sigue abierta)."""

    id: int
    titulo: str
    descripcion: str
    resultado: ResultadoOut
    votantes: List[int] = []


class ResultadoPuntoOut(ResultadoOut):
    """Resultado de un punto concreto."""

    punto_id: int
    titulo: str


class PersonaOut(BaseModel):
    """Vecino resumido."""

    id: int
    nombre: str


class RepresentadoOut(PersonaOut):
    """Vecino representado por delegación."""

    delegado_id: int


class JuntaOut(BaseModel):
    """Datos de una junta."""

    id: int
    comunidad_id: int
    comunidad: str
    fecha: str
    tipo: str
    lugar: str
    convocada_por: Optional[str] = None
    abierta: bool
    asistentes: List[PersonaOut]
    representados: List[RepresentadoOut]
    puntos: List[PuntoOut]
    tiene_acta: bool


class ConvocatoriaOut(JuntaOut):
    """Junta recién convocada con los emails a los que se avisó."""

    notificados: List[str]


class VotoOut(BaseModel):
    """Voto registrado."""

    id: int
    vecino_id: int
    vecino: str
    emitido_por_id: int
    sentido: str
    coeficiente: float
    fecha: str


class ActaOut(BaseModel):
    """Acta de una junta."""

    id: int
    junta_id: int
    comunidad_id: int
    fecha_generacion: str
    contenido: str
    resultados: List[dict]
