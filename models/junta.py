"""Junta de propietarios, puntos del orden del día y votos."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Dict, List, Optional

from models.enums import SentidoVoto, TipoJunta
from models.errores import (
    ConflictoError,
    DatosInvalidosError,
    NoEncontradoError,
    PermisoDenegadoError,
)

if TYPE_CHECKING:
    from models.acta import Acta
    from models.comunidad import Comunidad
    from models.usuario import Presidente, Vecino


class Voto:
    """Voto de una vivienda sobre un punto del orden del día."""

    def __init__(
        self,
        id: int,
        vecino: Vecino,
        sentido: SentidoVoto,
        emitido_por: Optional[Vecino] = None,
    ) -> None:
        """Crea el voto.

        `vecino` es el titular, cuyo coeficiente cuenta. `emitido_por` es quien lo
        emite: el propio titular o el vecino en quien delegó.
        """
        self.__id: int = id
        self.__vecino: Vecino = vecino
        self.__sentido: SentidoVoto = SentidoVoto(sentido)
        self.__emitido_por: Vecino = emitido_por if emitido_por is not None else vecino
        self.__fecha: datetime = datetime.now()

    @property
    def id(self) -> int:
        """Identificador del voto."""
        return self.__id

    @property
    def vecino(self) -> Vecino:
        """Titular del voto."""
        return self.__vecino

    @property
    def sentido(self) -> SentidoVoto:
        """A favor, en contra o abstención."""
        return self.__sentido

    @property
    def emitido_por(self) -> Vecino:
        """Vecino que emitió el voto (distinto del titular si hubo delegación)."""
        return self.__emitido_por

    @property
    def fecha(self) -> datetime:
        """Momento en el que se emitió el voto."""
        return self.__fecha

    @property
    def delegado(self) -> bool:
        """Indica si el voto se emitió por delegación."""
        return self.emitido_por != self.vecino

    def coeficiente(self) -> float:
        """Peso del voto: coeficiente de la vivienda del titular."""
        if self.vecino.vivienda is None:
            return 0.0
        return self.vecino.vivienda.get_coeficiente()

    def to_dict(self) -> dict:
        """Devuelve los datos del voto."""
        return {
            "id": self.id,
            "vecino_id": self.vecino.id,
            "vecino": self.vecino.nombre,
            "emitido_por_id": self.emitido_por.id,
            "sentido": self.sentido.value,
            "coeficiente": self.coeficiente(),
            "fecha": self.fecha.isoformat(timespec="seconds"),
        }


class PuntoOrdenDia:
    """Punto del orden del día que se vota en la junta."""

    def __init__(self, id: int, titulo: str, descripcion: str = "") -> None:
        """Crea un punto del orden del día sin votos."""
        if not titulo or not titulo.strip():
            raise DatosInvalidosError("El título del punto no puede estar vacío")
        self.__id: int = id
        self.__titulo: str = titulo.strip()
        self.__descripcion: str = descripcion.strip()
        self.votos: List[Voto] = []

    @property
    def id(self) -> int:
        """Identificador del punto."""
        return self.__id

    @property
    def titulo(self) -> str:
        """Título del punto."""
        return self.__titulo

    @property
    def descripcion(self) -> str:
        """Descripción del punto."""
        return self.__descripcion

    def ha_votado(self, v: Vecino) -> bool:
        """Indica si ya hay un voto de ese titular en este punto."""
        return any(voto.vecino == v for voto in self.votos)

    def añadir_voto(self, v: Voto) -> None:
        """Añade un voto. Cada titular solo puede votar una vez cada punto (RF-07)."""
        if self.ha_votado(v.vecino):
            raise ConflictoError(f"{v.vecino.nombre} ya ha votado el punto '{self.titulo}'")
        self.votos.append(v)

    def calcular_resultado(self) -> dict:
        """Cuenta los votos y suma los coeficientes de cada opción (RF-08).

        Un punto se aprueba por doble mayoría de los votos emitidos: más
        propietarios a favor que en contra y, además, más coeficiente a favor
        que en contra. Las abstenciones no cuentan ni a favor ni en contra.
        """
        resultado: Dict[str, dict] = {
            sentido.value: {"votos": 0, "coeficiente": 0.0} for sentido in SentidoVoto
        }
        for voto in self.votos:
            resultado[voto.sentido.value]["votos"] += 1
            resultado[voto.sentido.value]["coeficiente"] += voto.coeficiente()
        for datos in resultado.values():
            datos["coeficiente"] = round(datos["coeficiente"], 4)

        a_favor = resultado[SentidoVoto.A_FAVOR.value]
        en_contra = resultado[SentidoVoto.EN_CONTRA.value]
        aprobado = (
            a_favor["votos"] > en_contra["votos"]
            and a_favor["coeficiente"] > en_contra["coeficiente"]
        )
        return {**resultado, "votos_emitidos": len(self.votos), "aprobado": aprobado}

    def to_dict(self) -> dict:
        """Devuelve los datos del punto, su resultado provisional y quién ha votado ya.

        Los votos no son secretos: el acta recoge quién votó qué (art. 19 LPH).
        """
        return {
            "id": self.id,
            "titulo": self.titulo,
            "descripcion": self.descripcion,
            "resultado": self.calcular_resultado(),
            "votantes": [voto.vecino.id for voto in self.votos],
        }


class Junta:
    """Junta de propietarios de una comunidad."""

    def __init__(
        self,
        id: int,
        comunidad: Comunidad,
        fecha: datetime,
        tipo: TipoJunta,
        lugar: str = "",
        convocada_por: Optional[Presidente] = None,
    ) -> None:
        """Crea una junta abierta, sin puntos ni asistentes."""
        self.__id: int = id
        self.__comunidad: Comunidad = comunidad
        self.__fecha: datetime = fecha
        self.__tipo: TipoJunta = TipoJunta(tipo)
        self.__lugar: str = lugar.strip()
        self.__convocada_por: Optional[Presidente] = convocada_por
        self.__abierta: bool = True
        self.__asistentes: List[Vecino] = []
        self.__delegaciones: Dict[int, Vecino] = {}
        self.puntos: List[PuntoOrdenDia] = []
        self.acta: Optional[Acta] = None

    @property
    def id(self) -> int:
        """Identificador de la junta."""
        return self.__id

    @property
    def comunidad(self) -> Comunidad:
        """Comunidad a la que pertenece la junta."""
        return self.__comunidad

    @property
    def fecha(self) -> datetime:
        """Fecha y hora de celebración."""
        return self.__fecha

    @property
    def tipo(self) -> TipoJunta:
        """Ordinaria o extraordinaria."""
        return self.__tipo

    @property
    def lugar(self) -> str:
        """Lugar de celebración."""
        return self.__lugar

    @property
    def convocada_por(self) -> Optional[Presidente]:
        """Presidente que convocó la junta."""
        return self.__convocada_por

    @property
    def abierta(self) -> bool:
        """Indica si la junta sigue abierta (se puede votar)."""
        return self.__abierta

    @property
    def asistentes(self) -> List[Vecino]:
        """Copia de la lista de vecinos presentes."""
        return list(self.__asistentes)

    def _comprobar_abierta(self) -> None:
        """Lanza ConflictoError si la junta ya está cerrada."""
        if not self.__abierta:
            raise ConflictoError("La junta está cerrada")

    def _comprobar_vecino_de_la_comunidad(self, v: Vecino) -> Vecino:
        """Devuelve el vecino tal y como está en la comunidad, o lanza NoEncontradoError."""
        return self.comunidad.buscar_vecino(v.id)

    def añadir_punto(self, id: int, titulo: str, descripcion: str = "") -> PuntoOrdenDia:
        """Añade un punto al orden del día."""
        self._comprobar_abierta()
        punto = PuntoOrdenDia(id, titulo, descripcion)
        self.puntos.append(punto)
        return punto

    def buscar_punto(self, punto_id: int) -> PuntoOrdenDia:
        """Devuelve el punto con ese id o lanza NoEncontradoError."""
        for punto in self.puntos:
            if punto.id == punto_id:
                return punto
        raise NoEncontradoError(f"El punto {punto_id} no existe en esta junta")

    def registrar_asistencia(self, v: Vecino) -> None:
        """Anota al vecino como presente (RF-06).

        Si había delegado su voto, la delegación se anula: quien asiste vota en persona.
        """
        self._comprobar_abierta()
        vecino = self._comprobar_vecino_de_la_comunidad(v)
        if self.esta_presente(vecino):
            raise ConflictoError(f"{vecino.nombre} ya figura como asistente")
        self.__delegaciones.pop(vecino.id, None)
        self.__asistentes.append(vecino)

    def esta_presente(self, v: Vecino) -> bool:
        """Indica si el vecino está en la lista de asistentes."""
        return v in self.__asistentes

    def delegar_voto(self, representado: Vecino, delegado: Vecino) -> None:
        """Un vecino que no asiste delega su voto en otro vecino (extensión de RF-07)."""
        self._comprobar_abierta()
        representado = self._comprobar_vecino_de_la_comunidad(representado)
        delegado = self._comprobar_vecino_de_la_comunidad(delegado)
        if representado == delegado:
            raise DatosInvalidosError("No puedes delegar el voto en ti mismo")
        if self.esta_presente(representado):
            raise ConflictoError("Estás presente en la junta: vota en persona")
        if representado.id in self.__delegaciones:
            raise ConflictoError("Ya has delegado tu voto en esta junta")
        if delegado.id in self.__delegaciones:
            raise ConflictoError("No se puede delegar en alguien que a su vez ha delegado su voto")
        self.__delegaciones[representado.id] = delegado

    def delegado_de(self, representado: Vecino) -> Optional[Vecino]:
        """Devuelve el vecino en quien delegó el representado (o None)."""
        return self.__delegaciones.get(representado.id)

    def representados(self) -> List[Vecino]:
        """Vecinos que no asisten pero están representados por delegación."""
        return [
            self.comunidad.buscar_vecino(vecino_id)
            for vecino_id in self.__delegaciones
            if self.comunidad.es_miembro(vecino_id)
        ]

    def votar(
        self,
        emisor: Vecino,
        punto_id: int,
        sentido: SentidoVoto,
        voto_id: int,
        en_nombre_de: Optional[Vecino] = None,
    ) -> Voto:
        """Registra un voto comprobando las reglas del diagrama de secuencia 2.

        El emisor tiene que estar presente. Si vota en nombre de otro, este tiene
        que haberle delegado el voto. Cada titular vota una sola vez cada punto.
        """
        self._comprobar_abierta()
        emisor = self._comprobar_vecino_de_la_comunidad(emisor)
        punto = self.buscar_punto(punto_id)
        if not self.esta_presente(emisor):
            raise ConflictoError(f"{emisor.nombre} no figura como asistente de la junta")

        titular: Optional[Vecino] = None
        if en_nombre_de is not None and en_nombre_de != emisor:
            titular = self._comprobar_vecino_de_la_comunidad(en_nombre_de)
            if self.delegado_de(titular) != emisor:
                raise PermisoDenegadoError(f"{titular.nombre} no te ha delegado su voto")
        return emisor.votar(punto, SentidoVoto(sentido), voto_id, en_nombre_de=titular)

    def cerrar(self) -> None:
        """Cierra la junta: a partir de aquí no se puede votar ni pasar lista."""
        self._comprobar_abierta()
        self.__abierta = False

    def generar_acta(self, id: int) -> Acta:
        """Genera el acta de la junta, que tiene que estar cerrada (composición Junta-Acta)."""
        from models.acta import Acta

        if self.__abierta:
            raise ConflictoError("Hay que cerrar la junta antes de generar el acta")
        if self.acta is not None:
            raise ConflictoError("El acta de esta junta ya se generó")
        self.acta = Acta(id, self)
        return self.acta

    def to_dict(self) -> dict:
        """Devuelve los datos de la junta con sus puntos y asistentes."""
        return {
            "id": self.id,
            "comunidad_id": self.comunidad.id,
            "comunidad": self.comunidad.nombre,
            "fecha": self.fecha.isoformat(timespec="minutes"),
            "tipo": self.tipo.value,
            "lugar": self.lugar,
            "convocada_por": self.convocada_por.nombre if self.convocada_por else None,
            "abierta": self.abierta,
            "asistentes": [{"id": v.id, "nombre": v.nombre} for v in self.asistentes],
            "representados": [
                {"id": v.id, "nombre": v.nombre, "delegado_id": self.__delegaciones[v.id].id}
                for v in self.representados()
            ],
            "puntos": [p.to_dict() for p in self.puntos],
            "tiene_acta": self.acta is not None,
        }

    def __str__(self) -> str:
        """Devuelve un resumen legible de la junta."""
        estado = "abierta" if self.abierta else "cerrada"
        return (
            f"Junta {self.tipo.value} [{self.id}] de {self.comunidad.nombre} - "
            f"{self.fecha:%d/%m/%Y %H:%M} ({estado})"
        )
