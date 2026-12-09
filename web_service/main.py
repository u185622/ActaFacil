"""Servicio de la interfaz web de ActaFácil.

Sirve una página HTML + JavaScript (carpeta static/) que se ejecuta en el
navegador y llama directamente a las APIs de auth, comunidades y juntas con el
token JWT del usuario. Este servicio no guarda datos ni contiene lógica de
negocio: solo entrega los ficheros y la configuración (direcciones de las APIs).

Arrancar en local:  uvicorn web_service.main:app --port 8080
Abrir:              http://localhost:8080
"""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from common import config
from common.errores_http import configurar_app

CARPETA_ESTATICA = Path(__file__).parent / "static"

app = FastAPI(
    title="ActaFácil - web",
    description="Interfaz web básica de ActaFácil.",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
configurar_app(app)


@app.get("/config.js", include_in_schema=False)
def configuracion() -> Response:
    """Direcciones públicas de las APIs, que la página lee al cargar."""
    datos = {
        "auth": config.PUBLIC_AUTH_URL,
        "comunidades": config.PUBLIC_COMUNIDADES_URL,
        "juntas": config.PUBLIC_JUNTAS_URL,
    }
    return Response(
        content=f"window.ACTAFACIL_CONFIG = {json.dumps(datos)};",
        media_type="application/javascript",
        headers={"Cache-Control": "no-store"},
    )


# Se monta al final para que /health y /config.js tengan prioridad.
app.mount("/", StaticFiles(directory=CARPETA_ESTATICA, html=True), name="web")
