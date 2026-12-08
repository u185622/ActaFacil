"""API REST del juntas-actas-service.

Arrancar en local:  uvicorn juntas_service.main:app --port 8003
Documentación:      http://localhost:8003/docs
"""

from typing import List, Optional

from fastapi import Depends, FastAPI, Query, Response, status

from common import config
from common.cliente_http import ClienteServicio
from common.errores_http import configurar_app
from common.seguridad import UsuarioToken, get_usuario_actual, requiere_rol
from juntas_service.email_service import EmailService
from juntas_service.schemas import (
    ActaOut,
    AsistenciaIn,
    ConvocatoriaOut,
    DelegacionIn,
    JuntaIn,
    JuntaOut,
    ResultadoPuntoOut,
    VotoIn,
    VotoOut,
)
from juntas_service.service import ActaService, JuntaService
from models.enums import Rol

app = FastAPI(
    title="ActaFácil - juntas-actas-service",
    description="Juntas, orden del día, asistencia, votaciones y actas de ActaFácil.",
    version="1.0.0",
)
configurar_app(app)

email_service = EmailService()
junta_service = JuntaService(
    ClienteServicio("comunidades-service", config.COMUNIDADES_URL), email_service
)
acta_service = ActaService(junta_service)

solo_presidente = requiere_rol(Rol.PRESIDENTE)
vecino_o_presidente = requiere_rol(Rol.VECINO, Rol.PRESIDENTE)


# ----- Juntas --------------------------------------------------------------------


@app.post(
    "/juntas",
    response_model=ConvocatoriaOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Juntas"],
    summary="Convocar junta (presidente)",
)
def convocar_junta(datos: JuntaIn, usuario: UsuarioToken = Depends(solo_presidente)) -> dict:
    """Crea la junta con su orden del día y envía la convocatoria a los vecinos (RF-04, RF-05)."""
    junta, notificados = junta_service.convocar_junta(
        usuario,
        datos.comunidad_id,
        datos.fecha,
        datos.tipo,
        datos.lugar,
        [p.model_dump() for p in datos.puntos],
    )
    return {**junta.to_dict(), "notificados": notificados}


@app.get("/juntas", response_model=List[JuntaOut], tags=["Juntas"], summary="Listar juntas")
def listar_juntas(
    comunidad_id: Optional[int] = Query(None, gt=0),
    usuario: UsuarioToken = Depends(get_usuario_actual),
) -> list:
    """Juntas de una comunidad, o todas las del usuario si no se indica comunidad."""
    return [j.to_dict() for j in junta_service.listar_juntas(usuario, comunidad_id)]


@app.get("/juntas/{junta_id}", response_model=JuntaOut, tags=["Juntas"], summary="Ver una junta")
def obtener_junta(junta_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)) -> dict:
    """Datos de la junta con sus puntos, asistentes y resultados provisionales."""
    return junta_service.obtener_junta(usuario, junta_id).to_dict()


@app.post(
    "/juntas/{junta_id}/asistentes",
    response_model=JuntaOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Juntas"],
    summary="Registrar asistencia (presidente)",
)
def registrar_asistencia(
    junta_id: int, datos: AsistenciaIn, usuario: UsuarioToken = Depends(solo_presidente)
) -> dict:
    """El presidente anota que un vecino está presente (RF-06)."""
    return junta_service.registrar_asistencia(usuario, junta_id, datos.usuario_id).to_dict()


@app.post(
    "/juntas/{junta_id}/delegaciones",
    response_model=JuntaOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Votaciones"],
    summary="Delegar mi voto",
)
def delegar_voto(
    junta_id: int, datos: DelegacionIn, usuario: UsuarioToken = Depends(vecino_o_presidente)
) -> dict:
    """Un vecino que no asiste delega su voto en otro vecino (extensión de RF-07)."""
    return junta_service.delegar_voto(usuario, junta_id, datos.delegado_id).to_dict()


@app.post(
    "/juntas/{junta_id}/puntos/{punto_id}/votos",
    response_model=VotoOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Votaciones"],
    summary="Votar un punto",
)
def votar(
    junta_id: int,
    punto_id: int,
    datos: VotoIn,
    usuario: UsuarioToken = Depends(vecino_o_presidente),
) -> dict:
    """Un vecino presente vota una sola vez cada punto; 409 si no asiste o ya votó (RF-07)."""
    voto = junta_service.votar(usuario, junta_id, punto_id, datos.sentido, datos.en_nombre_de)
    return voto.to_dict()


@app.get(
    "/juntas/{junta_id}/puntos/{punto_id}/resultado",
    response_model=ResultadoPuntoOut,
    tags=["Votaciones"],
    summary="Resultado de un punto",
)
def resultado_punto(
    junta_id: int, punto_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)
) -> dict:
    """Votos y coeficientes a favor, en contra y abstención (RF-08)."""
    return junta_service.resultado_punto(usuario, junta_id, punto_id)


# ----- Actas ---------------------------------------------------------------------


@app.post(
    "/juntas/{junta_id}/acta",
    response_model=ActaOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Actas"],
    summary="Cerrar la junta y generar el acta (presidente)",
)
def generar_acta(junta_id: int, usuario: UsuarioToken = Depends(solo_presidente)) -> dict:
    """Cierra la junta, calcula los resultados ponderados y genera el acta (RF-09)."""
    return acta_service.generar_acta(usuario, junta_id).to_dict()


@app.get(
    "/juntas/{junta_id}/acta", response_model=ActaOut, tags=["Actas"], summary="Ver el acta"
)
def obtener_acta(junta_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)) -> dict:
    """Acta de una junta de mi comunidad (RF-10)."""
    return acta_service.obtener_acta(usuario, junta_id).to_dict()


@app.get(
    "/juntas/{junta_id}/acta/pdf",
    tags=["Actas"],
    summary="Descargar el acta en PDF",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def descargar_acta_pdf(
    junta_id: int, usuario: UsuarioToken = Depends(get_usuario_actual)
) -> Response:
    """Devuelve el acta en PDF (RF-09 y RF-10)."""
    acta = acta_service.obtener_acta(usuario, junta_id)
    return Response(
        content=acta.exportar_pdf(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="acta_junta_{junta_id}.pdf"'},
    )


@app.get("/actas", response_model=List[ActaOut], tags=["Actas"], summary="Actas de una comunidad")
def listar_actas(
    comunidad_id: int = Query(..., gt=0), usuario: UsuarioToken = Depends(get_usuario_actual)
) -> list:
    """Todas las actas de una comunidad a la que pertenezco (RF-10)."""
    return [a.to_dict() for a in acta_service.listar_actas(usuario, comunidad_id)]
