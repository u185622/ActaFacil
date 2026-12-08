"""Clases del dominio de ActaFácil (diagrama de clases de la Entrega 1).

Las clases son Python puro, sin nada de la API, para que se puedan usar y
probar por separado. Los tres microservicios las importan desde aquí.
"""

from models.acta import Acta
from models.comunidad import Comunidad, Vivienda
from models.enums import Rol, SentidoVoto, TipoJunta
from models.errores import (
    ConflictoError,
    DatosInvalidosError,
    ErrorDominio,
    NoEncontradoError,
    PermisoDenegadoError,
)
from models.junta import Junta, PuntoOrdenDia, Voto
from models.usuario import Administrador, Presidente, Usuario, Vecino

__all__ = [
    "Acta",
    "Administrador",
    "Comunidad",
    "ConflictoError",
    "DatosInvalidosError",
    "ErrorDominio",
    "Junta",
    "NoEncontradoError",
    "PermisoDenegadoError",
    "Presidente",
    "PuntoOrdenDia",
    "Rol",
    "SentidoVoto",
    "TipoJunta",
    "Usuario",
    "Vecino",
    "Vivienda",
    "Voto",
]
