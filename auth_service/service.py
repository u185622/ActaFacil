"""Lógica de negocio del auth-service: usuarios, contraseñas, tokens y roles."""

import threading
from typing import Dict, List, Optional

from common.hashing import comprobar_password, hashear_password
from common.persistencia import Almacen, Contador
from common.seguridad import crear_token
from models.enums import Rol
from models.errores import (
    ConflictoError,
    DatosInvalidosError,
    NoEncontradoError,
    PermisoDenegadoError,
)
from models.usuario import Administrador, Presidente, Usuario, Vecino

LONGITUD_MINIMA_PASSWORD = 8
_HASH_FICTICIO = hashear_password("contraseña-que-nadie-tiene")


class AuthService:
    """Guarda los usuarios (en memoria y en disco) y se encarga del login y de los roles."""

    def __init__(self, almacen: Optional[Almacen] = None) -> None:
        """Carga los usuarios guardados, o empieza vacío si no hay ninguno."""
        self._almacen = almacen or Almacen("auth")
        self._usuarios: Dict[int, Usuario] = {}
        self._ids = Contador()
        self._lock = threading.Lock()
        estado = self._almacen.cargar()
        if estado:
            self._usuarios, self._ids = estado["usuarios"], estado["ids"]

    def _guardar(self) -> None:
        """Guarda en disco todos los usuarios (se llama tras cada cambio)."""
        self._almacen.guardar({"usuarios": self._usuarios, "ids": self._ids})

    # ----- Utilidades internas -------------------------------------------------

    @staticmethod
    def _validar_password(password: str) -> None:
        """Exige una longitud mínima de contraseña."""
        if len(password) < LONGITUD_MINIMA_PASSWORD:
            raise DatosInvalidosError(
                f"La contraseña debe tener al menos {LONGITUD_MINIMA_PASSWORD} caracteres"
            )

    def _buscar_por_email(self, email: str) -> Optional[Usuario]:
        """Devuelve el usuario con ese email (sin distinguir mayúsculas) o None."""
        email = email.strip().lower()
        return next((u for u in self._usuarios.values() if u.email == email), None)

    def _comprobar_email_libre(self, email: str) -> None:
        """Lanza ConflictoError si el email ya está registrado."""
        if self._buscar_por_email(email) is not None:
            raise ConflictoError("Ya existe un usuario con ese email")

    # ----- Casos de uso ---------------------------------------------------------

    def crear_administrador(
        self, nombre: str, email: str, password: str, num_colegiado: str = ""
    ) -> Administrador:
        """Da de alta un administrador de fincas."""
        self._validar_password(password)
        with self._lock:
            self._comprobar_email_libre(email)
            admin = Administrador(
                self._ids.siguiente(),
                nombre.strip(),
                email.strip(),
                hashear_password(password),
                num_colegiado.strip(),
            )
            self._usuarios[admin.id] = admin
            self._guardar()
        return admin

    def asegurar_administrador_inicial(
        self, nombre: str, email: str, password: str, num_colegiado: str = ""
    ) -> Administrador:
        """Crea el administrador inicial si todavía no existe (se llama al arrancar)."""
        existente = self._buscar_por_email(email)
        if isinstance(existente, Administrador):
            return existente
        return self.crear_administrador(nombre, email, password, num_colegiado)

    def registrar_vecino(self, nombre: str, email: str, password: str) -> Vecino:
        """Registra un vecino. Para entrar en una comunidad necesitará el código de invitación."""
        self._validar_password(password)
        with self._lock:
            self._comprobar_email_libre(email)
            vecino = Vecino(
                self._ids.siguiente(), nombre.strip(), email.strip(), hashear_password(password)
            )
            self._usuarios[vecino.id] = vecino
            self._guardar()
        return vecino

    def login(self, email: str, password: str) -> str:
        """Comprueba las credenciales y devuelve un token JWT (RF-01)."""
        usuario = self._buscar_por_email(email)
        if usuario is None:
            # Se calcula un hash igualmente para que la respuesta tarde lo mismo
            # exista o no el email (así no se puede averiguar qué emails hay).
            comprobar_password(password, _HASH_FICTICIO)
            raise PermisoDenegadoError("Email o contraseña incorrectos")
        if not usuario.verificar_password(password):
            raise PermisoDenegadoError("Email o contraseña incorrectos")
        return self.emitir_token(usuario)

    @staticmethod
    def emitir_token(usuario: Usuario) -> str:
        """Genera el token JWT del usuario con su rol actual."""
        return crear_token(usuario.id, usuario.nombre, usuario.email, usuario.rol)

    def obtener_usuario(self, usuario_id: int) -> Usuario:
        """Devuelve el usuario con ese id o lanza NoEncontradoError."""
        usuario = self._usuarios.get(usuario_id)
        if usuario is None:
            raise NoEncontradoError(f"El usuario {usuario_id} no existe")
        return usuario

    def listar_usuarios(self) -> List[Usuario]:
        """Devuelve todos los usuarios ordenados por id."""
        return sorted(self._usuarios.values(), key=lambda u: u.id)

    def cambiar_rol(self, usuario_id: int, rol: Rol) -> Usuario:
        """Cambia un vecino a presidente o al revés. Los administradores no cambian de rol."""
        rol = Rol(rol)
        if rol == Rol.ADMINISTRADOR:
            raise DatosInvalidosError("No se puede convertir a un vecino en administrador")
        with self._lock:
            usuario = self.obtener_usuario(usuario_id)
            if isinstance(usuario, Administrador):
                raise DatosInvalidosError("No se puede cambiar el rol de un administrador")
            if usuario.rol == rol:
                return usuario
            if rol == Rol.PRESIDENTE:
                nuevo: Usuario = Presidente.desde_vecino(usuario)  # type: ignore[arg-type]
            else:
                nuevo = usuario.a_vecino()  # type: ignore[union-attr]
            self._usuarios[usuario_id] = nuevo
            self._guardar()
        return nuevo
