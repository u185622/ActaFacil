"""Persistencia sencilla en disco para los microservicios.

Cada servicio trabaja en memoria con los objetos del dominio y, después de cada
cambio, guarda una copia completa de su estado en un fichero propio dentro de
DATA_DIR. Al arrancar la vuelve a cargar, así que los datos sobreviven a un
reinicio. Si DATA_DIR está vacío (por ejemplo en las pruebas) no se guarda nada.

El fichero se escribe primero con otro nombre y después se renombra: si el
servicio se cae a mitad de escritura, el fichero anterior sigue intacto.
Lo escribe y lo lee solo el propio servicio, en una carpeta a la que no llega
nadie más (un volumen de Docker).
"""

import os
import pickle
from pathlib import Path
from typing import Any, Optional

from common import config
from common.config import logger


class Contador:
    """Genera ids consecutivos y se puede guardar en disco junto al resto del estado."""

    def __init__(self, inicio: int = 1) -> None:
        """Empieza a contar en `inicio`."""
        self.valor = inicio

    def siguiente(self) -> int:
        """Devuelve el siguiente id."""
        actual = self.valor
        self.valor += 1
        return actual


class Almacen:
    """Fichero donde un servicio guarda su estado."""

    def __init__(self, nombre: str, carpeta: Optional[str] = None) -> None:
        """`nombre` identifica el fichero; `carpeta` por defecto es config.DATA_DIR."""
        carpeta = config.DATA_DIR if carpeta is None else carpeta
        self.ruta: Optional[Path] = Path(carpeta) / f"{nombre}.pkl" if carpeta else None

    def cargar(self) -> Optional[Any]:
        """Devuelve el estado guardado, o None si no hay nada (o la persistencia está apagada)."""
        if self.ruta is None or not self.ruta.exists():
            return None
        try:
            with self.ruta.open("rb") as fichero:
                estado = pickle.load(fichero)  # noqa: S301 - fichero escrito por el propio servicio
        except Exception:
            logger.exception("No se pudieron cargar los datos de %s; se empieza vacío", self.ruta)
            return None
        logger.info("Datos cargados de %s", self.ruta)
        return estado

    def guardar(self, estado: Any) -> None:
        """Guarda el estado completo de forma atómica."""
        if self.ruta is None:
            return
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.ruta.with_suffix(".tmp")
        with temporal.open("wb") as fichero:
            pickle.dump(estado, fichero, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(temporal, self.ruta)
