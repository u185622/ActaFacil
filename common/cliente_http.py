"""Cliente HTTP base para que un microservicio llame a otro.

Reenvía el token del usuario que hizo la petición original, así el servicio
remoto aplica sus propios permisos (no hay "superusuario" interno).
"""

from typing import Any, Optional

import httpx

from common import config
from common.errores_http import ErrorServicioRemoto, ServicioNoDisponibleError


class ClienteServicio:
    """Llama por HTTP a otro microservicio y traduce sus errores."""

    def __init__(self, nombre: str, base_url: str, http: Optional[httpx.Client] = None) -> None:
        """Crea el cliente. En los tests se le pasa un cliente que habla con la app en memoria."""
        self.nombre = nombre
        self.base_url = base_url.rstrip("/")
        self._http = http if http is not None else httpx.Client(timeout=config.HTTP_TIMEOUT)

    def _peticion(self, metodo: str, ruta: str, token: Optional[str] = None, **kwargs: Any) -> Any:
        """Hace la petición y devuelve el JSON, o lanza la excepción que corresponda."""
        cabeceras = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            respuesta = self._http.request(
                metodo, f"{self.base_url}{ruta}", headers=cabeceras, **kwargs
            )
        except httpx.HTTPError as error:
            raise ServicioNoDisponibleError(f"{self.nombre} no está disponible") from error

        if respuesta.status_code >= 500:
            raise ServicioNoDisponibleError(f"{self.nombre} ha devuelto un error interno")
        if respuesta.status_code >= 400:
            try:
                detalle = respuesta.json().get("detail", respuesta.text)
            except ValueError:
                detalle = respuesta.text
            if not isinstance(detalle, str):
                detalle = str(detalle)
            raise ErrorServicioRemoto(respuesta.status_code, detalle)
        return respuesta.json() if respuesta.content else None

    def get(self, ruta: str, token: Optional[str] = None) -> Any:
        """Petición GET."""
        return self._peticion("GET", ruta, token)

    def post(self, ruta: str, datos: dict, token: Optional[str] = None) -> Any:
        """Petición POST con cuerpo JSON."""
        return self._peticion("POST", ruta, token, json=datos)

    def put(self, ruta: str, datos: dict, token: Optional[str] = None) -> Any:
        """Petición PUT con cuerpo JSON."""
        return self._peticion("PUT", ruta, token, json=datos)
