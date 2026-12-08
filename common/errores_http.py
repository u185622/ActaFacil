"""Traducción de las excepciones del dominio a respuestas HTTP y configuración común de las apps."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from common import config
from models.errores import (
    ConflictoError,
    DatosInvalidosError,
    ErrorDominio,
    NoEncontradoError,
    PermisoDenegadoError,
)


class ServicioNoDisponibleError(Exception):
    """Otro microservicio no responde o devuelve un error inesperado (HTTP 503)."""


class ErrorServicioRemoto(Exception):
    """Otro microservicio ha respondido con un error que se reenvía al cliente tal cual."""

    def __init__(self, status_code: int, detalle: str) -> None:
        """Guarda el código y el mensaje de error del servicio remoto."""
        super().__init__(detalle)
        self.status_code = status_code
        self.detalle = detalle


_CODIGOS = {
    DatosInvalidosError: 400,
    PermisoDenegadoError: 403,
    NoEncontradoError: 404,
    ConflictoError: 409,
}


def _codigo_para(error: ErrorDominio) -> int:
    """Devuelve el código HTTP que corresponde a una excepción del dominio."""
    for clase, codigo in _CODIGOS.items():
        if isinstance(error, clase):
            return codigo
    return 400


def configurar_app(app: FastAPI) -> None:
    """Registra los manejadores de errores y CORS en una app de FastAPI."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ErrorDominio)
    async def _error_dominio(_: Request, error: ErrorDominio) -> JSONResponse:
        return JSONResponse(status_code=_codigo_para(error), content={"detail": str(error)})

    @app.exception_handler(ErrorServicioRemoto)
    async def _error_remoto(_: Request, error: ErrorServicioRemoto) -> JSONResponse:
        return JSONResponse(status_code=error.status_code, content={"detail": error.detalle})

    @app.exception_handler(ServicioNoDisponibleError)
    async def _no_disponible(_: Request, error: ServicioNoDisponibleError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(error)})

    @app.get("/health", tags=["Salud"], summary="Comprueba que el servicio está vivo")
    def health() -> dict:
        return {"status": "ok", "servicio": app.title}
