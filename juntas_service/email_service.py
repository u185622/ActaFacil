"""Servicio de email (actor externo del diagrama de casos de uso).

En esta versión el envío es simulado: cada mensaje se escribe en el log y se
guarda en una bandeja de salida en memoria. Para enviar emails de verdad
bastaría con otra clase con el mismo método enviar_convocatoria (por ejemplo
con smtplib), sin tocar el resto del código.
"""

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, List

from models.junta import Junta
from models.usuario import Vecino

logger = logging.getLogger("actafacil.email")


@dataclass(frozen=True)
class Email:
    """Mensaje enviado."""

    destinatario: str
    asunto: str
    cuerpo: str
    fecha: datetime = field(default_factory=datetime.now)


class EmailService:
    """Envía (simula) las convocatorias a los vecinos (RF-05)."""

    def __init__(self) -> None:
        """Crea la bandeja de salida vacía."""
        self._enviados: List[Email] = []
        self._lock = threading.Lock()

    @property
    def enviados(self) -> List[Email]:
        """Copia de los emails enviados."""
        return list(self._enviados)

    def enviar_convocatoria(self, vecinos: Iterable[Vecino], junta: Junta) -> List[str]:
        """Envía la convocatoria a cada vecino y devuelve los emails notificados."""
        asunto = f"Convocatoria de junta {junta.tipo.value} - {junta.comunidad.nombre}"
        orden_del_dia = "\n".join(
            f"  {numero}. {punto.titulo}" for numero, punto in enumerate(junta.puntos, start=1)
        )
        lugar = junta.lugar or "lugar por confirmar"
        notificados: List[str] = []
        for vecino in vecinos:
            cuerpo = (
                f"Hola {vecino.nombre}:\n\n"
                f"Se convoca junta {junta.tipo.value} de la comunidad {junta.comunidad.nombre} "
                f"el {junta.fecha:%d/%m/%Y} a las {junta.fecha:%H:%M} en {lugar}.\n\n"
                f"Orden del día:\n{orden_del_dia}\n\nActaFácil"
            )
            with self._lock:
                self._enviados.append(Email(vecino.email, asunto, cuerpo))
            logger.info("Email enviado a %s: %s", vecino.email, asunto)
            notificados.append(vecino.email)
        return notificados
