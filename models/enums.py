"""Enumeraciones del dominio: tipos de junta, sentidos de voto y roles."""

from enum import Enum


class TipoJunta(str, Enum):
    """Tipo de junta de propietarios según la Ley de Propiedad Horizontal."""

    ORDINARIA = "ordinaria"
    EXTRAORDINARIA = "extraordinaria"


class SentidoVoto(str, Enum):
    """Sentido en el que un vecino vota un punto del orden del día."""

    A_FAVOR = "a_favor"
    EN_CONTRA = "en_contra"
    ABSTENCION = "abstencion"


class Rol(str, Enum):
    """Roles de usuario. Viajan dentro del token JWT."""

    ADMINISTRADOR = "administrador"
    PRESIDENTE = "presidente"
    VECINO = "vecino"
