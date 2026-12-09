"""Lógica de negocio del juntas-actas-service: JuntaService y ActaService.

Al convocar una junta se pide a comunidades-service la comunidad y sus vecinos
y se guarda una copia (el "censo" de la junta). Así los coeficientes con los
que se vota son los del momento de la convocatoria y el resto de operaciones
(pasar lista, votar, generar el acta) no dependen de otro servicio.
"""

import threading
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from common.cliente_http import ClienteServicio
from common.persistencia import Almacen, Contador
from common.seguridad import UsuarioToken
from juntas_service.email_service import EmailService
from models.acta import Acta
from models.comunidad import Comunidad, Vivienda
from models.enums import Rol, SentidoVoto, TipoJunta
from models.errores import (
    DatosInvalidosError,
    NoEncontradoError,
    PermisoDenegadoError,
)
from models.junta import Junta, Voto
from models.usuario import Presidente, Vecino


class JuntaService:
    """Convoca juntas, registra la asistencia, las delegaciones y los votos."""

    def __init__(
        self, comunidades: ClienteServicio, email: EmailService, almacen: Optional[Almacen] = None
    ) -> None:
        """Recibe el cliente de comunidades-service y el de email, y carga las juntas guardadas."""
        self._comunidades = comunidades
        self.email = email
        self._almacen = almacen or Almacen("juntas")
        self._juntas: Dict[int, Junta] = {}
        self._ids_junta = Contador()
        self._ids_punto = Contador()
        self._ids_voto = Contador()
        self.ids_acta = Contador()  # Lo usa ActaService
        self.lock = threading.RLock()  # Lo comparte ActaService
        estado = self._almacen.cargar()
        if estado:
            self._juntas = estado["juntas"]
            self._ids_junta = estado["ids_junta"]
            self._ids_punto = estado["ids_punto"]
            self._ids_voto = estado["ids_voto"]
            self.ids_acta = estado["ids_acta"]

    def guardar(self) -> None:
        """Guarda en disco todas las juntas con sus votos y actas (tras cada cambio)."""
        self._almacen.guardar(
            {
                "juntas": self._juntas,
                "ids_junta": self._ids_junta,
                "ids_punto": self._ids_punto,
                "ids_voto": self._ids_voto,
                "ids_acta": self.ids_acta,
            }
        )

    # ----- Utilidades internas -------------------------------------------------

    def _cargar_comunidad(self, usuario: UsuarioToken, comunidad_id: int) -> Comunidad:
        """Pide la comunidad y sus vecinos a comunidades-service y crea los objetos del dominio.

        Se reenvía el token del usuario, así comunidades-service comprueba que
        tiene acceso (si no, responde 403 y el error llega tal cual al cliente).
        """
        datos = self._comunidades.get(f"/comunidades/{comunidad_id}", usuario.token)
        vecinos = self._comunidades.get(f"/comunidades/{comunidad_id}/vecinos", usuario.token)

        comunidad = Comunidad(
            datos["id"], datos["nombre"], datos["direccion"], datos["administrador_id"]
        )
        viviendas: Dict[int, Vivienda] = {}
        for v in datos["viviendas"]:
            vivienda = Vivienda(v["id"], v["piso"], v["coeficiente"])
            comunidad.añadir_vivienda(vivienda)
            viviendas[vivienda.id] = vivienda
        for v in vecinos:
            clase = Presidente if v["rol"] == Rol.PRESIDENTE.value else Vecino
            vecino = clase(v["id"], v["nombre"], v["email"])
            if v.get("vivienda") and v["vivienda"]["id"] in viviendas:
                viviendas[v["vivienda"]["id"]].añadir_vecino(vecino)
        return comunidad

    def _comprobar_acceso_comunidad(self, usuario: UsuarioToken, comunidad_id: int) -> None:
        """Pregunta a comunidades-service si el usuario puede ver la comunidad (403/404 si no)."""
        self._comunidades.get(f"/comunidades/{comunidad_id}", usuario.token)

    def _buscar(self, junta_id: int) -> Junta:
        """Devuelve la junta o lanza NoEncontradoError."""
        junta = self._juntas.get(junta_id)
        if junta is None:
            raise NoEncontradoError(f"La junta {junta_id} no existe")
        return junta

    def _junta_visible(self, usuario: UsuarioToken, junta_id: int) -> Junta:
        """Devuelve la junta si el usuario es de la comunidad o es su administrador."""
        junta = self._buscar(junta_id)
        comunidad = junta.comunidad
        if comunidad.es_miembro(usuario.id):
            return junta
        if usuario.rol == Rol.ADMINISTRADOR and comunidad.administrador_id == usuario.id:
            return junta
        # Puede ser un vecino que llegó después de la convocatoria: se pregunta al servicio.
        self._comprobar_acceso_comunidad(usuario, comunidad.id)
        return junta

    @staticmethod
    def _presidente_de(usuario: UsuarioToken, junta: Junta) -> Presidente:
        """Devuelve el presidente de la junta si es el usuario del token."""
        presidente = junta.comunidad.presidente
        if usuario.rol != Rol.PRESIDENTE or presidente is None or presidente.id != usuario.id:
            raise PermisoDenegadoError("Solo el presidente de la comunidad puede hacer esto")
        return presidente

    @staticmethod
    def _vecino_de(usuario: UsuarioToken, junta: Junta) -> Vecino:
        """Devuelve el vecino de la junta que corresponde al usuario del token."""
        if not junta.comunidad.es_miembro(usuario.id):
            raise PermisoDenegadoError("No eres vecino de la comunidad de esta junta")
        return junta.comunidad.buscar_vecino(usuario.id)

    # ----- Casos de uso -----------------------------------------------------------

    def convocar_junta(
        self,
        usuario: UsuarioToken,
        comunidad_id: int,
        fecha: datetime,
        tipo: TipoJunta,
        lugar: str,
        puntos: List[dict],
    ) -> Tuple[Junta, List[str]]:
        """Caso de uso 1 (RF-04 y RF-05): convoca la junta y avisa a los vecinos.

        Devuelve la junta y los emails a los que se envió la convocatoria.
        """
        if usuario.rol != Rol.PRESIDENTE:
            raise PermisoDenegadoError("Solo el presidente de la comunidad puede convocar juntas")
        if not puntos:
            raise DatosInvalidosError("El orden del día debe tener al menos un punto")

        comunidad = self._cargar_comunidad(usuario, comunidad_id)
        presidente = comunidad.presidente
        if presidente is None or presidente.id != usuario.id:
            raise PermisoDenegadoError("No eres el presidente de esta comunidad")

        with self.lock:
            junta = presidente.convocar_junta(
                self._ids_junta.siguiente(), fecha, TipoJunta(tipo), lugar
            )
            for punto in puntos:
                junta.añadir_punto(
                    self._ids_punto.siguiente(), punto["titulo"], punto.get("descripcion", "")
                )
            self._juntas[junta.id] = junta
            self.guardar()
        notificados = self.email.enviar_convocatoria(comunidad.obtener_vecinos(), junta)
        return junta, notificados

    def listar_juntas(
        self, usuario: UsuarioToken, comunidad_id: Optional[int] = None
    ) -> List[Junta]:
        """Juntas de una comunidad, o todas las del usuario si no se indica comunidad."""
        if comunidad_id is not None:
            self._comprobar_acceso_comunidad(usuario, comunidad_id)
            juntas = [j for j in self._juntas.values() if j.comunidad.id == comunidad_id]
        else:
            juntas = [
                j
                for j in self._juntas.values()
                if j.comunidad.es_miembro(usuario.id) or j.comunidad.administrador_id == usuario.id
            ]
        return sorted(juntas, key=lambda j: j.fecha)

    def obtener_junta(self, usuario: UsuarioToken, junta_id: int) -> Junta:
        """Devuelve una junta visible para el usuario."""
        return self._junta_visible(usuario, junta_id)

    def registrar_asistencia(self, usuario: UsuarioToken, junta_id: int, vecino_id: int) -> Junta:
        """RF-06: el presidente anota que un vecino está presente."""
        with self.lock:
            junta = self._buscar(junta_id)
            presidente = self._presidente_de(usuario, junta)
            vecino = junta.comunidad.buscar_vecino(vecino_id)
            presidente.registrar_asistencia(junta, vecino)
            self.guardar()
        return junta

    def delegar_voto(self, usuario: UsuarioToken, junta_id: int, delegado_id: int) -> Junta:
        """Extensión de RF-07: un vecino que no asiste delega su voto en otro."""
        with self.lock:
            junta = self._buscar(junta_id)
            representado = self._vecino_de(usuario, junta)
            delegado = junta.comunidad.buscar_vecino(delegado_id)
            junta.delegar_voto(representado, delegado)
            self.guardar()
        return junta

    def votar(
        self,
        usuario: UsuarioToken,
        junta_id: int,
        punto_id: int,
        sentido: SentidoVoto,
        en_nombre_de: Optional[int] = None,
    ) -> Voto:
        """Caso de uso 2 (RF-07): un vecino presente vota un punto, propio o delegado.

        Todo se hace dentro del lock para que dos peticiones a la vez no puedan
        registrar dos votos del mismo vecino en el mismo punto.
        """
        with self.lock:
            junta = self._buscar(junta_id)
            emisor = self._vecino_de(usuario, junta)
            titular = None
            if en_nombre_de is not None:
                titular = junta.comunidad.buscar_vecino(en_nombre_de)
            voto = junta.votar(
                emisor, punto_id, SentidoVoto(sentido), self._ids_voto.siguiente(), titular
            )
            self.guardar()
            return voto

    def resultado_punto(self, usuario: UsuarioToken, junta_id: int, punto_id: int) -> dict:
        """RF-08: resultado ponderado de un punto (provisional mientras la junta siga abierta)."""
        junta = self._junta_visible(usuario, junta_id)
        punto = junta.buscar_punto(punto_id)
        return {"punto_id": punto.id, "titulo": punto.titulo, **punto.calcular_resultado()}

    def buscar_para_presidente(
        self, usuario: UsuarioToken, junta_id: int
    ) -> Tuple[Junta, Presidente]:
        """Devuelve la junta y su presidente si el usuario lo es (lo usa ActaService)."""
        junta = self._buscar(junta_id)
        return junta, self._presidente_de(usuario, junta)


class ActaService:
    """Caso de uso 3 (RF-09 y RF-10): generar y consultar las actas."""

    def __init__(self, juntas: JuntaService) -> None:
        """Trabaja sobre las juntas que guarda JuntaService."""
        self._juntas = juntas

    def generar_acta(self, usuario: UsuarioToken, junta_id: int) -> Acta:
        """El presidente cierra la junta, se calculan los resultados y se crea el acta."""
        with self._juntas.lock:
            junta, presidente = self._juntas.buscar_para_presidente(usuario, junta_id)
            acta = presidente.generar_acta(junta, self._juntas.ids_acta.siguiente())
            self._juntas.guardar()
            return acta

    def obtener_acta(self, usuario: UsuarioToken, junta_id: int) -> Acta:
        """Devuelve el acta de una junta visible para el usuario."""
        junta = self._juntas.obtener_junta(usuario, junta_id)
        if junta.acta is None:
            raise NoEncontradoError("Esta junta todavía no tiene acta")
        return junta.acta

    def listar_actas(self, usuario: UsuarioToken, comunidad_id: int) -> List[Acta]:
        """Actas de una comunidad, de la más antigua a la más reciente."""
        juntas = self._juntas.listar_juntas(usuario, comunidad_id)
        return [j.acta for j in juntas if j.acta is not None]
