"""API REST del auth-service.

Arrancar en local:  uvicorn auth_service.main:app --port 8001
Documentación:      http://localhost:8001/docs
"""

from typing import List

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from auth_service.schemas import (
    AdministradorIn,
    CambioRolIn,
    RegistroIn,
    RegistroOut,
    TokenInfoOut,
    TokenOut,
    UsuarioOut,
)
from auth_service.service import AuthService
from common import config
from common.errores_http import configurar_app
from common.seguridad import UsuarioToken, get_usuario_actual, requiere_rol
from models.enums import Rol
from models.errores import PermisoDenegadoError

app = FastAPI(
    title="ActaFácil - auth-service",
    description="Registro, login con JWT y gestión de roles de ActaFácil.",
    version="1.0.0",
)
configurar_app(app)

servicio = AuthService()
servicio.asegurar_administrador_inicial(
    config.ADMIN_NOMBRE, config.ADMIN_EMAIL, config.ADMIN_PASSWORD, config.ADMIN_NUM_COLEGIADO
)

solo_admin = requiere_rol(Rol.ADMINISTRADOR)


@app.post(
    "/auth/registro",
    response_model=RegistroOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Autenticación"],
    summary="Registrarse como vecino",
)
def registro(datos: RegistroIn) -> dict:
    """Crea una cuenta de vecino y devuelve ya un token.

    Para entrar en una comunidad hace falta además el código de invitación
    (comunidades-service, POST /comunidades/unirse).
    """
    vecino = servicio.registrar_vecino(datos.nombre, datos.email, datos.password)
    return {"usuario": vecino.to_dict(), "access_token": servicio.emitir_token(vecino)}


@app.post("/auth/login", response_model=TokenOut, tags=["Autenticación"], summary="Iniciar sesión")
def login(formulario: OAuth2PasswordRequestForm = Depends()) -> dict:
    """Recibe email (en el campo `username`) y contraseña, y devuelve un token JWT (RF-01)."""
    try:
        token = servicio.login(formulario.username, formulario.password)
    except PermisoDenegadoError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    return {"access_token": token}


@app.get("/auth/me", response_model=UsuarioOut, tags=["Autenticación"], summary="Mis datos")
def me(usuario: UsuarioToken = Depends(get_usuario_actual)) -> dict:
    """Devuelve los datos del usuario del token."""
    return servicio.obtener_usuario(usuario.id).to_dict()


@app.get(
    "/auth/verificar",
    response_model=TokenInfoOut,
    tags=["Autenticación"],
    summary="Verificar un token",
)
def verificar(usuario: UsuarioToken = Depends(get_usuario_actual)) -> dict:
    """Comprueba el token y devuelve los datos que contiene (401 si no es válido)."""
    return {"id": usuario.id, "nombre": usuario.nombre, "email": usuario.email, "rol": usuario.rol}


@app.get(
    "/auth/usuarios",
    response_model=List[UsuarioOut],
    tags=["Usuarios"],
    summary="Listar usuarios (administrador)",
)
def listar_usuarios(_: UsuarioToken = Depends(solo_admin)) -> list:
    """Devuelve todos los usuarios registrados."""
    return [u.to_dict() for u in servicio.listar_usuarios()]


@app.get(
    "/auth/usuarios/{usuario_id}",
    response_model=UsuarioOut,
    tags=["Usuarios"],
    summary="Ver un usuario",
)
def obtener_usuario(usuario_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)) -> dict:
    """Un administrador puede ver a cualquiera; el resto solo a sí mismo."""
    if usuario.rol != Rol.ADMINISTRADOR and usuario.id != usuario_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo puedes consultar tus propios datos")
    return servicio.obtener_usuario(usuario_id).to_dict()


@app.post(
    "/auth/administradores",
    response_model=UsuarioOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Usuarios"],
    summary="Dar de alta otro administrador (administrador)",
)
def crear_administrador(datos: AdministradorIn, _: UsuarioToken = Depends(solo_admin)) -> dict:
    """Solo un administrador puede crear otros administradores."""
    admin = servicio.crear_administrador(
        datos.nombre, datos.email, datos.password, datos.num_colegiado
    )
    return admin.to_dict()


@app.put(
    "/auth/usuarios/{usuario_id}/rol",
    response_model=UsuarioOut,
    tags=["Usuarios"],
    summary="Cambiar el rol de un vecino (administrador)",
)
def cambiar_rol(
    usuario_id: int, datos: CambioRolIn, _: UsuarioToken = Depends(solo_admin)
) -> dict:
    """Convierte a un vecino en presidente o al revés.

    Lo llama comunidades-service al nombrar presidente. El usuario tiene que
    volver a iniciar sesión para recibir un token con el rol nuevo.
    """
    return servicio.cambiar_rol(usuario_id, Rol(datos.rol)).to_dict()
