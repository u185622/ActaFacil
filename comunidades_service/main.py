"""API REST del comunidades-service.

Arrancar en local:  uvicorn comunidades_service.main:app --port 8002
Documentación:      http://localhost:8002/docs
"""

from typing import List

from fastapi import Depends, FastAPI, status

from common import config
from common.cliente_http import ClienteServicio
from common.errores_http import configurar_app
from common.seguridad import UsuarioToken, get_usuario_actual, requiere_rol
from comunidades_service.schemas import (
    ComunidadIn,
    ComunidadOut,
    InvitacionInfoOut,
    InvitacionOut,
    PresidenteIn,
    RegistroInvitacionIn,
    RegistroInvitacionOut,
    UnirseIn,
    VecinoOut,
    ViviendaIn,
    ViviendaOut,
)
from comunidades_service.service import ComunidadService
from models.enums import Rol

app = FastAPI(
    title="ActaFácil - comunidades-service",
    description="Comunidades, viviendas, vecinos e invitaciones de ActaFácil.",
    version="1.0.0",
)
configurar_app(app)

servicio = ComunidadService(ClienteServicio("auth-service", config.AUTH_URL))

solo_admin = requiere_rol(Rol.ADMINISTRADOR)


# ----- Comunidades -------------------------------------------------------------


@app.post(
    "/comunidades",
    response_model=ComunidadOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Comunidades"],
    summary="Crear comunidad (administrador)",
)
def crear_comunidad(datos: ComunidadIn, usuario: UsuarioToken = Depends(solo_admin)) -> dict:
    """El administrador de fincas crea una comunidad nueva (RF-02)."""
    return servicio.crear_comunidad(usuario, datos.nombre, datos.direccion).to_dict()


@app.get(
    "/comunidades",
    response_model=List[ComunidadOut],
    tags=["Comunidades"],
    summary="Mis comunidades",
)
def listar_comunidades(usuario: UsuarioToken = Depends(get_usuario_actual)) -> list:
    """Administrador: las que gestiona. Vecino o presidente: a las que pertenece."""
    return [c.to_dict() for c in servicio.listar_comunidades(usuario)]


@app.get(
    "/comunidades/{comunidad_id}",
    response_model=ComunidadOut,
    tags=["Comunidades"],
    summary="Ver una comunidad",
)
def obtener_comunidad(
    comunidad_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)
) -> dict:
    """Solo para su administrador y sus vecinos."""
    return servicio.obtener_comunidad(usuario, comunidad_id).to_dict()


# ----- Viviendas ---------------------------------------------------------------


@app.post(
    "/comunidades/{comunidad_id}/viviendas",
    response_model=ViviendaOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Viviendas"],
    summary="Añadir vivienda (administrador)",
)
def añadir_vivienda(
    comunidad_id: int, datos: ViviendaIn, usuario: UsuarioToken = Depends(solo_admin)
) -> dict:
    """Registra una vivienda con su coeficiente. La suma no puede pasar del 100 % (RF-02)."""
    return servicio.añadir_vivienda(usuario, comunidad_id, datos.piso, datos.coeficiente).to_dict()


@app.get(
    "/comunidades/{comunidad_id}/viviendas",
    response_model=List[ViviendaOut],
    tags=["Viviendas"],
    summary="Listar viviendas",
)
def listar_viviendas(
    comunidad_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)
) -> list:
    """Viviendas de la comunidad con su coeficiente."""
    return [v.to_dict() for v in servicio.listar_viviendas(usuario, comunidad_id)]


# ----- Invitaciones ------------------------------------------------------------


@app.post(
    "/comunidades/{comunidad_id}/invitacion",
    response_model=InvitacionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Invitaciones"],
    summary="Generar enlace de invitación (administrador)",
)
def generar_invitacion(comunidad_id: int, usuario: UsuarioToken = Depends(solo_admin)) -> dict:
    """Genera un código nuevo (el anterior deja de valer) y el enlace para compartir (RF-03)."""
    codigo = servicio.generar_invitacion(usuario, comunidad_id)
    return {"codigo": codigo, "enlace": f"{config.INVITACION_URL_BASE}/invitaciones/{codigo}"}


@app.get(
    "/invitaciones/{codigo}",
    response_model=InvitacionInfoOut,
    tags=["Invitaciones"],
    summary="Abrir un enlace de invitación (público)",
)
def info_invitacion(codigo: str) -> dict:
    """Muestra la comunidad y las viviendas libres. No necesita token: el código es el permiso."""
    comunidad = servicio.info_invitacion(codigo)
    return {
        "comunidad_id": comunidad.id,
        "comunidad": comunidad.nombre,
        "direccion": comunidad.direccion,
        "viviendas_libres": [v.to_dict() for v in comunidad.viviendas if not v.vecinos],
        "instrucciones": (
            f"Regístrate con POST /invitaciones/{codigo}/registro indicando tu vivienda, "
            "o, si ya tienes cuenta, usa POST /comunidades/unirse."
        ),
    }


@app.post(
    "/invitaciones/{codigo}/registro",
    response_model=RegistroInvitacionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Invitaciones"],
    summary="Registrarse desde la invitación (público)",
)
def registro_con_invitacion(codigo: str, datos: RegistroInvitacionIn) -> dict:
    """Crea la cuenta del vecino en el auth-service y le asigna su vivienda en un solo paso."""
    return servicio.registrar_con_invitacion(
        codigo, datos.vivienda_id, datos.nombre, datos.email, datos.password
    )


@app.post(
    "/comunidades/unirse",
    response_model=VecinoOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Invitaciones"],
    summary="Unirse a una comunidad con el código",
)
def unirse(datos: UnirseIn, usuario: UsuarioToken = Depends(get_usuario_actual)) -> dict:
    """Un usuario ya registrado entra en la comunidad como propietario de una vivienda libre."""
    return servicio.unirse(usuario, datos.codigo, datos.vivienda_id).to_dict()


# ----- Vecinos -----------------------------------------------------------------


@app.get(
    "/comunidades/{comunidad_id}/vecinos",
    response_model=List[VecinoOut],
    tags=["Vecinos"],
    summary="Listar vecinos",
)
def listar_vecinos(
    comunidad_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)
) -> list:
    """Vecinos con su vivienda y coeficiente. Lo usa también juntas-actas-service."""
    return [v.to_dict() for v in servicio.listar_vecinos(usuario, comunidad_id)]


@app.put(
    "/comunidades/{comunidad_id}/presidente",
    response_model=VecinoOut,
    tags=["Vecinos"],
    summary="Nombrar presidente (administrador)",
)
def nombrar_presidente(
    comunidad_id: int, datos: PresidenteIn, usuario: UsuarioToken = Depends(solo_admin)
) -> dict:
    """Nombra presidente a un vecino. Tendrá que volver a iniciar sesión para usar su nuevo rol."""
    return servicio.nombrar_presidente(usuario, comunidad_id, datos.usuario_id).to_dict()
