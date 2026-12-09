"""Configuración leída de variables de entorno, con valores por defecto para desarrollo."""

import logging
import os

logger = logging.getLogger("actafacil")

# Los mensajes de la aplicación (p. ej. los emails) se ven en la consola y en `docker logs`.
if not logger.handlers:
    _manejador = logging.StreamHandler()
    _manejador.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
    logger.addHandler(_manejador)
logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
logger.propagate = False

_SECRETO_DESARROLLO = "secreto-de-desarrollo-cambiar-en-produccion-0123456789"


def _leer(nombre: str, por_defecto: str) -> str:
    """Lee una variable de entorno; si no existe o está vacía usa el valor por defecto."""
    valor = os.getenv(nombre, "").strip()
    return valor or por_defecto


# Secreto con el que se firman los tokens. Los tres servicios tienen que compartirlo.
JWT_SECRET: str = _leer("JWT_SECRET", _SECRETO_DESARROLLO)
JWT_ALGORITHM: str = "HS256"
JWT_EXPIRE_MINUTES: int = int(_leer("JWT_EXPIRE_MINUTES", "60"))

# Direcciones de los otros microservicios (en Docker se resuelven por nombre de servicio).
AUTH_URL: str = _leer("AUTH_URL", "http://localhost:8001").rstrip("/")
COMUNIDADES_URL: str = _leer("COMUNIDADES_URL", "http://localhost:8002").rstrip("/")

# Dirección pública del login, la usa el botón "Authorize" de la documentación /docs.
LOGIN_URL: str = _leer("LOGIN_URL", "http://localhost:8001/auth/login")

# Plantilla del enlace de invitación. Con la interfaz web apunta a su formulario de registro.
INVITACION_URL: str = _leer("INVITACION_URL", "http://localhost:8002/invitaciones/{codigo}")

# Direcciones públicas de las APIs, las que usa el navegador desde la interfaz web.
PUBLIC_AUTH_URL: str = _leer("PUBLIC_AUTH_URL", "http://localhost:8001").rstrip("/")
PUBLIC_COMUNIDADES_URL: str = _leer("PUBLIC_COMUNIDADES_URL", "http://localhost:8002").rstrip("/")
PUBLIC_JUNTAS_URL: str = _leer("PUBLIC_JUNTAS_URL", "http://localhost:8003").rstrip("/")

# Administrador de fincas inicial que crea el auth-service al arrancar.
ADMIN_EMAIL: str = _leer("ADMIN_EMAIL", "admin@actafacil.es")
ADMIN_PASSWORD: str = _leer("ADMIN_PASSWORD", "admin1234")
ADMIN_NOMBRE: str = _leer("ADMIN_NOMBRE", "Administración de Fincas")
ADMIN_NUM_COLEGIADO: str = _leer("ADMIN_NUM_COLEGIADO", "MAD-0001")

# Carpeta donde cada servicio guarda sus datos. Vacía = solo en memoria (se pierden al reiniciar).
DATA_DIR: str = _leer("DATA_DIR", "")

# Orígenes permitidos para peticiones desde el navegador (separados por comas).
CORS_ORIGINS: list = [o.strip() for o in _leer("CORS_ORIGINS", "*").split(",") if o.strip()]

# Tiempo máximo de espera en las llamadas entre microservicios (segundos).
HTTP_TIMEOUT: float = float(_leer("HTTP_TIMEOUT", "5"))

if JWT_SECRET == _SECRETO_DESARROLLO:
    logger.warning("JWT_SECRET no está definido: se usa el secreto de desarrollo")
