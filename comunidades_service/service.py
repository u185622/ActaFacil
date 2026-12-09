"""Lógica de negocio del comunidades-service."""

import secrets
import threading
from typing import Dict, List, Optional

from common.cliente_http import ClienteServicio
from common.persistencia import Almacen, Contador
from common.seguridad import UsuarioToken
from models.comunidad import Comunidad, Vivienda
from models.enums import Rol
from models.errores import (
    ConflictoError,
    NoEncontradoError,
    PermisoDenegadoError,
)
from models.usuario import Administrador, Presidente, Vecino


class ComunidadService:
    """Guarda las comunidades (en memoria y en disco) y aplica las reglas de acceso."""

    def __init__(self, auth: ClienteServicio, almacen: Optional[Almacen] = None) -> None:
        """Recibe el cliente HTTP del auth-service y carga las comunidades guardadas."""
        self._auth = auth
        self._almacen = almacen or Almacen("comunidades")
        self._comunidades: Dict[int, Comunidad] = {}
        self._ids_comunidad = Contador()
        self._ids_vivienda = Contador()
        self._lock = threading.RLock()
        estado = self._almacen.cargar()
        if estado:
            self._comunidades = estado["comunidades"]
            self._ids_comunidad = estado["ids_comunidad"]
            self._ids_vivienda = estado["ids_vivienda"]

    def _guardar(self) -> None:
        """Guarda en disco todas las comunidades (se llama tras cada cambio)."""
        self._almacen.guardar(
            {
                "comunidades": self._comunidades,
                "ids_comunidad": self._ids_comunidad,
                "ids_vivienda": self._ids_vivienda,
            }
        )

    # ----- Utilidades internas -------------------------------------------------

    @staticmethod
    def _como_administrador(usuario: UsuarioToken) -> Administrador:
        """Construye el objeto Administrador a partir de los datos del token."""
        if usuario.rol != Rol.ADMINISTRADOR:
            raise PermisoDenegadoError("Operación reservada al administrador de fincas")
        return Administrador(usuario.id, usuario.nombre, usuario.email)

    def _buscar(self, comunidad_id: int) -> Comunidad:
        """Devuelve la comunidad o lanza NoEncontradoError."""
        comunidad = self._comunidades.get(comunidad_id)
        if comunidad is None:
            raise NoEncontradoError(f"La comunidad {comunidad_id} no existe")
        return comunidad

    def _comunidad_gestionada(self, usuario: UsuarioToken, comunidad_id: int) -> Comunidad:
        """Devuelve la comunidad si el usuario es su administrador."""
        comunidad = self._buscar(comunidad_id)
        if usuario.rol != Rol.ADMINISTRADOR or comunidad.administrador_id != usuario.id:
            raise PermisoDenegadoError("Solo el administrador de la comunidad puede hacer esto")
        return comunidad

    def _comunidad_accesible(self, usuario: UsuarioToken, comunidad_id: int) -> Comunidad:
        """Devuelve la comunidad si el usuario es su administrador o uno de sus vecinos."""
        comunidad = self._buscar(comunidad_id)
        es_su_admin = usuario.rol == Rol.ADMINISTRADOR and comunidad.administrador_id == usuario.id
        if not es_su_admin and not comunidad.es_miembro(usuario.id):
            raise PermisoDenegadoError("No perteneces a esta comunidad")
        return comunidad

    def _por_codigo(self, codigo: str) -> Comunidad:
        """Devuelve la comunidad cuyo código de invitación vigente es `codigo`."""
        for comunidad in self._comunidades.values():
            vigente = comunidad.codigo_invitacion
            if vigente is not None and secrets.compare_digest(vigente, codigo):
                return comunidad
        raise NoEncontradoError("El código de invitación no es válido o ha caducado")

    @staticmethod
    def _vivienda_libre(comunidad: Comunidad, vivienda_id: int) -> Vivienda:
        """Devuelve la vivienda si existe y no tiene todavía propietario registrado."""
        vivienda = comunidad.buscar_vivienda(vivienda_id)
        if vivienda.vecinos:
            raise ConflictoError(f"La vivienda {vivienda.piso} ya tiene un propietario registrado")
        return vivienda

    def _es_presidente_en_otra(self, usuario_id: int, excepto: Comunidad) -> bool:
        """Indica si el usuario preside alguna otra comunidad."""
        return any(
            c.presidente is not None and c.presidente.id == usuario_id
            for c in self._comunidades.values()
            if c is not excepto
        )

    # ----- Comunidades y viviendas (administrador) -----------------------------

    def crear_comunidad(self, usuario: UsuarioToken, nombre: str, direccion: str) -> Comunidad:
        """El administrador crea una comunidad (RF-02)."""
        admin = self._como_administrador(usuario)
        with self._lock:
            comunidad = admin.crear_comunidad(self._ids_comunidad.siguiente(), nombre, direccion)
            self._comunidades[comunidad.id] = comunidad
            self._guardar()
        return comunidad

    def listar_comunidades(self, usuario: UsuarioToken) -> List[Comunidad]:
        """El administrador ve las que gestiona; un vecino, aquellas a las que pertenece."""
        if usuario.rol == Rol.ADMINISTRADOR:
            return [c for c in self._comunidades.values() if c.administrador_id == usuario.id]
        return [c for c in self._comunidades.values() if c.es_miembro(usuario.id)]

    def obtener_comunidad(self, usuario: UsuarioToken, comunidad_id: int) -> Comunidad:
        """Devuelve una comunidad a la que el usuario tiene acceso."""
        return self._comunidad_accesible(usuario, comunidad_id)

    def añadir_vivienda(
        self, usuario: UsuarioToken, comunidad_id: int, piso: str, coeficiente: float
    ) -> Vivienda:
        """El administrador registra una vivienda con su coeficiente (RF-02)."""
        with self._lock:
            comunidad = self._comunidad_gestionada(usuario, comunidad_id)
            vivienda = Vivienda(self._ids_vivienda.siguiente(), piso, coeficiente)
            comunidad.añadir_vivienda(vivienda)
            self._guardar()
        return vivienda

    def listar_viviendas(self, usuario: UsuarioToken, comunidad_id: int) -> List[Vivienda]:
        """Devuelve las viviendas de la comunidad."""
        return list(self._comunidad_accesible(usuario, comunidad_id).viviendas)

    # ----- Invitaciones ---------------------------------------------------------

    def generar_invitacion(self, usuario: UsuarioToken, comunidad_id: int) -> str:
        """El administrador genera un código de invitación nuevo (RF-03)."""
        with self._lock:
            comunidad = self._comunidad_gestionada(usuario, comunidad_id)
            codigo = self._como_administrador(usuario).invitar_vecinos(comunidad)
            self._guardar()
            return codigo

    def info_invitacion(self, codigo: str) -> Comunidad:
        """Devuelve la comunidad de un código de invitación (lo que ve quien abre el enlace)."""
        return self._por_codigo(codigo)

    def unirse(self, usuario: UsuarioToken, codigo: str, vivienda_id: int) -> Vecino:
        """Un vecino registrado entra en la comunidad como propietario de una vivienda."""
        if usuario.rol == Rol.ADMINISTRADOR:
            raise PermisoDenegadoError("Un administrador de fincas no puede unirse como vecino")
        with self._lock:
            comunidad = self._por_codigo(codigo)
            if comunidad.es_miembro(usuario.id):
                raise ConflictoError("Ya perteneces a esta comunidad")
            vivienda = self._vivienda_libre(comunidad, vivienda_id)
            vecino = Vecino(usuario.id, usuario.nombre, usuario.email)
            vivienda.añadir_vecino(vecino)
            self._guardar()
        return vecino

    def registrar_con_invitacion(
        self, codigo: str, vivienda_id: int, nombre: str, email: str, password: str
    ) -> dict:
        """Registro en un solo paso desde el enlace de invitación.

        Comprueba el código y la vivienda, crea la cuenta en el auth-service y
        asigna la vivienda al nuevo vecino.
        """
        comunidad = self._por_codigo(codigo)
        self._vivienda_libre(comunidad, vivienda_id)
        registro = self._auth.post(
            "/auth/registro", {"nombre": nombre, "email": email, "password": password}
        )
        datos = registro["usuario"]
        usuario = UsuarioToken(
            id=int(datos["id"]),
            nombre=datos["nombre"],
            email=datos["email"],
            rol=Rol(datos["rol"]),
            token=registro["access_token"],
        )
        vecino = self.unirse(usuario, codigo, vivienda_id)
        return {
            "usuario": vecino.to_dict(),
            "comunidad_id": comunidad.id,
            "access_token": registro["access_token"],
            "token_type": "bearer",
        }

    # ----- Vecinos y presidente -------------------------------------------------

    def listar_vecinos(self, usuario: UsuarioToken, comunidad_id: int) -> List[Vecino]:
        """Devuelve los vecinos de la comunidad con su vivienda y coeficiente."""
        return self._comunidad_accesible(usuario, comunidad_id).obtener_vecinos()

    def nombrar_presidente(
        self, usuario: UsuarioToken, comunidad_id: int, usuario_id: int
    ) -> Presidente:
        """El administrador nombra presidente a un vecino y actualiza su rol en el auth-service."""
        with self._lock:
            comunidad = self._comunidad_gestionada(usuario, comunidad_id)
            comunidad.buscar_vecino(usuario_id)  # 404 si no es vecino de la comunidad
            anterior: Optional[Presidente] = comunidad.presidente
            if anterior is not None and anterior.id == usuario_id:
                return anterior

            # Primero se cambia el rol en el auth-service: si falla, aquí no cambia nada.
            self._auth.put(f"/auth/usuarios/{usuario_id}/rol", {"rol": "presidente"}, usuario.token)
            if anterior is not None and not self._es_presidente_en_otra(anterior.id, comunidad):
                self._auth.put(
                    f"/auth/usuarios/{anterior.id}/rol", {"rol": "vecino"}, usuario.token
                )
            presidente = comunidad.nombrar_presidente(usuario_id)
            self._guardar()
            return presidente
