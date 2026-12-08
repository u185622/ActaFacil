"""Comunidad de propietarios y sus viviendas."""

from __future__ import annotations

import secrets
from datetime import date, datetime
from typing import TYPE_CHECKING, List, Optional

from models.enums import TipoJunta
from models.errores import ConflictoError, DatosInvalidosError, NoEncontradoError

if TYPE_CHECKING:
    from models.junta import Junta
    from models.usuario import Presidente, Vecino

# Margen para los errores de redondeo al sumar coeficientes con decimales.
_TOLERANCIA = 1e-6


class Vivienda:
    """Vivienda de la comunidad. Su coeficiente pondera el voto de sus vecinos."""

    def __init__(self, id: int, piso: str, coeficiente: float) -> None:
        """Crea una vivienda. El coeficiente es un porcentaje mayor que 0 y como mucho 100."""
        if not piso or not piso.strip():
            raise DatosInvalidosError("El piso de la vivienda no puede estar vacío")
        if not 0 < coeficiente <= 100:
            raise DatosInvalidosError("El coeficiente debe ser mayor que 0 y como mucho 100")
        self.__id: int = id
        self.__piso: str = piso.strip()
        self.__coeficiente: float = float(coeficiente)
        self.comunidad: Optional[Comunidad] = None
        self.vecinos: List[Vecino] = []

    @property
    def id(self) -> int:
        """Identificador de la vivienda."""
        return self.__id

    @property
    def piso(self) -> str:
        """Piso y puerta, por ejemplo '2ºB'."""
        return self.__piso

    def get_coeficiente(self) -> float:
        """Devuelve el coeficiente de participación (en %)."""
        return self.__coeficiente

    def añadir_vecino(self, v: Vecino) -> None:
        """Asigna un vecino a la vivienda (agregación: el vecino existe por sí mismo)."""
        if v in self.vecinos:
            raise ConflictoError("El vecino ya está asignado a esta vivienda")
        v.vivienda = self
        self.vecinos.append(v)

    def reemplazar_vecino(self, anterior: Vecino, nuevo: Vecino) -> None:
        """Sustituye un vecino por otro objeto (se usa al nombrar o cesar al presidente)."""
        posicion = self.vecinos.index(anterior)
        nuevo.vivienda = self
        self.vecinos[posicion] = nuevo

    def to_dict(self) -> dict:
        """Devuelve los datos de la vivienda y los ids de sus vecinos."""
        return {
            "id": self.id,
            "piso": self.piso,
            "coeficiente": self.get_coeficiente(),
            "vecinos": [v.id for v in self.vecinos],
        }

    def __str__(self) -> str:
        """Devuelve un resumen legible de la vivienda."""
        return f"Vivienda {self.piso} ({self.get_coeficiente():.2f} %)"


class Comunidad:
    """Comunidad de propietarios. Agrupa viviendas y es dueña de sus juntas."""

    def __init__(self, id: int, nombre: str, direccion: str, administrador_id: int) -> None:
        """Crea una comunidad gestionada por el administrador indicado."""
        if not nombre or not nombre.strip():
            raise DatosInvalidosError("El nombre de la comunidad no puede estar vacío")
        self.__id: int = id
        self.__nombre: str = nombre.strip()
        self.__direccion: str = direccion.strip()
        self.__codigo_invitacion: Optional[str] = None
        self.administrador_id: int = administrador_id
        self.viviendas: List[Vivienda] = []
        self.juntas: List[Junta] = []

    @property
    def id(self) -> int:
        """Identificador de la comunidad."""
        return self.__id

    @property
    def nombre(self) -> str:
        """Nombre de la comunidad."""
        return self.__nombre

    @property
    def direccion(self) -> str:
        """Dirección postal del edificio."""
        return self.__direccion

    @property
    def codigo_invitacion(self) -> Optional[str]:
        """Código de invitación vigente (None si aún no se ha generado)."""
        return self.__codigo_invitacion

    def añadir_vivienda(self, v: Vivienda) -> None:
        """Añade una vivienda comprobando que el piso no se repite y que no se pasa del 100 %."""
        if any(existente.piso.lower() == v.piso.lower() for existente in self.viviendas):
            raise ConflictoError(f"Ya existe la vivienda {v.piso} en la comunidad")
        if self.coeficiente_total() + v.get_coeficiente() > 100 + _TOLERANCIA:
            raise DatosInvalidosError(
                "La suma de coeficientes superaría el 100 % "
                f"(ya asignado: {self.coeficiente_total():.4f} %)"
            )
        v.comunidad = self
        self.viviendas.append(v)

    def coeficiente_total(self) -> float:
        """Suma de los coeficientes de todas las viviendas."""
        return sum(v.get_coeficiente() for v in self.viviendas)

    def buscar_vivienda(self, vivienda_id: int) -> Vivienda:
        """Devuelve la vivienda con ese id o lanza NoEncontradoError."""
        for vivienda in self.viviendas:
            if vivienda.id == vivienda_id:
                return vivienda
        raise NoEncontradoError(f"La vivienda {vivienda_id} no existe en esta comunidad")

    def generar_invitacion(self) -> str:
        """Genera un código de invitación nuevo, aleatorio y difícil de adivinar.

        El código anterior deja de valer, así un administrador puede invalidar un
        enlace que se haya difundido por error.
        """
        self.__codigo_invitacion = secrets.token_urlsafe(16)
        return self.__codigo_invitacion

    def obtener_vecinos(self) -> List[Vecino]:
        """Devuelve todos los vecinos de todas las viviendas."""
        return [vecino for vivienda in self.viviendas for vecino in vivienda.vecinos]

    def buscar_vecino(self, usuario_id: int) -> Vecino:
        """Devuelve el vecino con ese id de usuario o lanza NoEncontradoError."""
        for vecino in self.obtener_vecinos():
            if vecino.id == usuario_id:
                return vecino
        raise NoEncontradoError(f"El usuario {usuario_id} no es vecino de esta comunidad")

    def es_miembro(self, usuario_id: int) -> bool:
        """Indica si el usuario es vecino de la comunidad."""
        return any(vecino.id == usuario_id for vecino in self.obtener_vecinos())

    @property
    def presidente(self) -> Optional[Presidente]:
        """Presidente actual de la comunidad (None si no se ha nombrado)."""
        from models.usuario import Presidente

        for vecino in self.obtener_vecinos():
            if isinstance(vecino, Presidente):
                return vecino
        return None

    def nombrar_presidente(
        self, usuario_id: int, fecha_nombramiento: Optional[date] = None
    ) -> Presidente:
        """Nombra presidente a un vecino. El presidente anterior vuelve a ser vecino."""
        from models.usuario import Presidente

        nuevo = self.buscar_vecino(usuario_id)
        if isinstance(nuevo, Presidente):
            return nuevo
        anterior = self.presidente
        if anterior is not None and anterior.vivienda is not None:
            anterior.vivienda.reemplazar_vecino(anterior, anterior.a_vecino())
        presidente = Presidente.desde_vecino(nuevo, fecha_nombramiento)
        if nuevo.vivienda is not None:
            nuevo.vivienda.reemplazar_vecino(nuevo, presidente)
        return presidente

    def crear_junta(
        self,
        id: int,
        fecha: datetime,
        tipo: TipoJunta,
        lugar: str = "",
        convocada_por: Optional[Presidente] = None,
    ) -> Junta:
        """Crea una junta de la comunidad (composición: la junta no existe sin ella)."""
        from models.junta import Junta

        junta = Junta(id, self, fecha, TipoJunta(tipo), lugar, convocada_por)
        self.juntas.append(junta)
        return junta

    def to_dict(self) -> dict:
        """Devuelve los datos de la comunidad (sin el código de invitación, que es secreto)."""
        presidente = self.presidente
        return {
            "id": self.id,
            "nombre": self.nombre,
            "direccion": self.direccion,
            "administrador_id": self.administrador_id,
            "presidente_id": presidente.id if presidente else None,
            "coeficiente_total": round(self.coeficiente_total(), 4),
            "viviendas": [v.to_dict() for v in self.viviendas],
        }

    def __str__(self) -> str:
        """Devuelve un resumen legible de la comunidad."""
        return f"[{self.id}] {self.nombre} - {self.direccion} ({len(self.viviendas)} viviendas)"
