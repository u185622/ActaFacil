"""Usuarios del sistema: Usuario (abstracta), Administrador, Vecino y Presidente."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import TYPE_CHECKING, List, Optional

from common.hashing import comprobar_password
from models.enums import Rol, SentidoVoto, TipoJunta
from models.errores import ConflictoError, PermisoDenegadoError

if TYPE_CHECKING:  # Solo para las anotaciones de tipo, evita imports circulares.
    from models.acta import Acta
    from models.comunidad import Comunidad, Vivienda
    from models.junta import Junta, PuntoOrdenDia, Voto


class Usuario(ABC):
    """Persona que usa ActaFácil. Es abstracta: siempre se crea una subclase."""

    def __init__(self, id: int, nombre: str, email: str, password_hash: str = "") -> None:
        """Crea el usuario. La contraseña llega ya cifrada (nunca en texto plano)."""
        self._id: int = id
        self._nombre: str = nombre
        self._email: str = email.lower()
        self.__password_hash: str = password_hash

    @property
    def id(self) -> int:
        """Identificador del usuario (lo asigna el auth-service)."""
        return self._id

    @property
    def nombre(self) -> str:
        """Nombre completo del usuario."""
        return self._nombre

    @property
    def email(self) -> str:
        """Email del usuario, siempre en minúsculas. Sirve para iniciar sesión."""
        return self._email

    @property
    @abstractmethod
    def rol(self) -> Rol:
        """Rol del usuario. Cada subclase devuelve el suyo."""

    def verificar_password(self, pw: str) -> bool:
        """Comprueba si la contraseña en texto plano coincide con el hash guardado."""
        return comprobar_password(pw, self.__password_hash)

    def _password_hash(self) -> str:
        """Devuelve el hash. Es protegido: solo lo usan las subclases al cambiar de rol."""
        return self.__password_hash

    def to_dict(self) -> dict:
        """Devuelve los datos públicos del usuario (nunca el hash de la contraseña)."""
        return {"id": self.id, "nombre": self.nombre, "email": self.email, "rol": self.rol.value}

    def __eq__(self, otro: object) -> bool:
        """Dos usuarios son el mismo si tienen el mismo id."""
        return isinstance(otro, Usuario) and otro.id == self.id

    def __hash__(self) -> int:
        """Permite usar usuarios como claves de diccionarios y en conjuntos."""
        return hash(self.id)

    def __str__(self) -> str:
        """Devuelve un resumen legible del usuario."""
        return f"[{self.id}] {self.nombre} ({self.email}) - {self.rol.value}"


class Administrador(Usuario):
    """Administrador de fincas: crea comunidades e invita a los vecinos."""

    def __init__(
        self, id: int, nombre: str, email: str, password_hash: str = "", num_colegiado: str = ""
    ) -> None:
        """Crea un administrador con su número de colegiado."""
        super().__init__(id, nombre, email, password_hash)
        self.__num_colegiado: str = num_colegiado

    @property
    def rol(self) -> Rol:
        """Los administradores siempre tienen el rol de administrador."""
        return Rol.ADMINISTRADOR

    @property
    def num_colegiado(self) -> str:
        """Número de colegiado del administrador de fincas."""
        return self.__num_colegiado

    def crear_comunidad(self, id: int, nombre: str, direccion: str) -> Comunidad:
        """Crea una comunidad nueva gestionada por este administrador."""
        from models.comunidad import Comunidad

        return Comunidad(id, nombre, direccion, administrador_id=self.id)

    def invitar_vecinos(self, c: Comunidad) -> str:
        """Genera el código de invitación de una comunidad que gestiona este administrador."""
        if c.administrador_id != self.id:
            raise PermisoDenegadoError(
                "Solo el administrador de la comunidad puede invitar vecinos"
            )
        return c.generar_invitacion()

    def to_dict(self) -> dict:
        """Añade el número de colegiado a los datos públicos."""
        return {**super().to_dict(), "num_colegiado": self.num_colegiado}


class Vecino(Usuario):
    """Propietario de una vivienda. Vota los puntos y consulta las actas."""

    def __init__(
        self,
        id: int,
        nombre: str,
        email: str,
        password_hash: str = "",
        vivienda: Optional[Vivienda] = None,
    ) -> None:
        """Crea un vecino, que puede tener ya asignada su vivienda."""
        super().__init__(id, nombre, email, password_hash)
        self.vivienda: Optional[Vivienda] = vivienda

    @property
    def rol(self) -> Rol:
        """Rol de vecino."""
        return Rol.VECINO

    def votar(
        self,
        punto: PuntoOrdenDia,
        sentido: SentidoVoto,
        id: int,
        en_nombre_de: Optional[Vecino] = None,
    ) -> Voto:
        """Emite un voto sobre un punto, propio o en nombre de quien le delegó el voto.

        Las comprobaciones de asistencia y delegación las hace la Junta antes de
        llamar a este método. Si el titular ya ha votado, el punto lanza ConflictoError.
        """
        from models.junta import Voto

        titular = en_nombre_de if en_nombre_de is not None else self
        voto = Voto(id, titular, SentidoVoto(sentido), emitido_por=self)
        punto.añadir_voto(voto)
        return voto

    def consultar_actas(self) -> List[Acta]:
        """Devuelve las actas de las juntas ya cerradas de su comunidad."""
        if self.vivienda is None or self.vivienda.comunidad is None:
            return []
        return [junta.acta for junta in self.vivienda.comunidad.juntas if junta.acta is not None]

    def to_dict(self) -> dict:
        """Añade la vivienda (si tiene) a los datos públicos."""
        datos = super().to_dict()
        if self.vivienda is not None:
            datos["vivienda"] = {
                "id": self.vivienda.id,
                "piso": self.vivienda.piso,
                "coeficiente": self.vivienda.get_coeficiente(),
            }
        return datos


class Presidente(Vecino):
    """Vecino elegido presidente: además convoca juntas, pasa lista y genera el acta."""

    def __init__(
        self,
        id: int,
        nombre: str,
        email: str,
        password_hash: str = "",
        vivienda: Optional[Vivienda] = None,
        fecha_nombramiento: Optional[date] = None,
    ) -> None:
        """Crea un presidente con su fecha de nombramiento (hoy si no se indica)."""
        super().__init__(id, nombre, email, password_hash, vivienda)
        self.__fecha_nombramiento: date = fecha_nombramiento or date.today()

    @classmethod
    def desde_vecino(cls, vecino: Vecino, fecha_nombramiento: Optional[date] = None) -> Presidente:
        """Convierte un vecino en presidente conservando sus datos y su vivienda."""
        return cls(
            vecino.id,
            vecino.nombre,
            vecino.email,
            vecino._password_hash(),
            vecino.vivienda,
            fecha_nombramiento,
        )

    def a_vecino(self) -> Vecino:
        """Devuelve un vecino normal con sus datos (cuando deja de ser presidente)."""
        return Vecino(self.id, self.nombre, self.email, self._password_hash(), self.vivienda)

    @property
    def rol(self) -> Rol:
        """Rol de presidente."""
        return Rol.PRESIDENTE

    @property
    def fecha_nombramiento(self) -> date:
        """Fecha en la que fue nombrado presidente."""
        return self.__fecha_nombramiento

    def _comunidad(self) -> Comunidad:
        """Comunidad que preside. Falla si no tiene vivienda asignada."""
        if self.vivienda is None or self.vivienda.comunidad is None:
            raise PermisoDenegadoError("El presidente no tiene una comunidad asignada")
        return self.vivienda.comunidad

    def _comprobar_junta_propia(self, j: Junta) -> None:
        """Comprueba que la junta es de la comunidad que preside."""
        if j.comunidad is not self._comunidad():
            raise PermisoDenegadoError("La junta no pertenece a la comunidad que presides")

    def convocar_junta(self, id: int, fecha: datetime, tipo: TipoJunta, lugar: str = "") -> Junta:
        """Convoca una junta en su comunidad. Los puntos se añaden después con añadir_punto."""
        comunidad = self._comunidad()
        if comunidad.presidente != self:
            raise PermisoDenegadoError("Solo el presidente de la comunidad puede convocar juntas")
        return comunidad.crear_junta(id, fecha, TipoJunta(tipo), lugar, convocada_por=self)

    def registrar_asistencia(self, j: Junta, v: Vecino) -> None:
        """Anota que el vecino está presente en la junta."""
        self._comprobar_junta_propia(j)
        j.registrar_asistencia(v)

    def generar_acta(self, j: Junta, id: int) -> Acta:
        """Cierra la junta (si sigue abierta), calcula los resultados y genera el acta."""
        self._comprobar_junta_propia(j)
        if j.acta is not None:
            raise ConflictoError("El acta de esta junta ya se generó")
        if j.abierta:
            j.cerrar()
        return j.generar_acta(id)

    def to_dict(self) -> dict:
        """Añade la fecha de nombramiento a los datos públicos."""
        return {**super().to_dict(), "fecha_nombramiento": self.fecha_nombramiento.isoformat()}
