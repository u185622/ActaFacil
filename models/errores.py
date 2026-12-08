"""Excepciones del dominio.

Las clases del dominio no saben nada de HTTP. Lanzan estas excepciones y
cada microservicio las convierte en el código de estado que corresponda
(ver common/errores_http.py).
"""


class ErrorDominio(Exception):
    """Error genérico de una regla de negocio."""


class DatosInvalidosError(ErrorDominio):
    """Los datos recibidos no cumplen una regla de negocio (HTTP 400)."""


class PermisoDenegadoError(ErrorDominio):
    """El usuario no puede hacer esta operación (HTTP 403)."""


class NoEncontradoError(ErrorDominio):
    """El recurso pedido no existe (HTTP 404)."""


class ConflictoError(ErrorDominio):
    """La operación choca con el estado actual, p. ej. votar dos veces (HTTP 409)."""
