"""Acta de una junta, con su exportación a PDF."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, List

from fpdf import FPDF

if TYPE_CHECKING:
    from models.junta import Junta

_TITULOS = ("ASISTENTES", "REPRESENTADOS (VOTO DELEGADO)", "ORDEN DEL DÍA Y ACUERDOS")
_ETIQUETAS_SENTIDO = {"a_favor": "A favor", "en_contra": "En contra", "abstencion": "Abstención"}


class Acta:
    """Acta de la junta según el artículo 19 de la Ley de Propiedad Horizontal.

    El contenido se genera en el momento de crear el acta a partir de los datos
    de la junta (asistentes, orden del día y votaciones), así queda fijo aunque
    después cambie algo en la comunidad.
    """

    def __init__(self, id: int, junta: Junta) -> None:
        """Crea el acta y redacta su contenido a partir de la junta."""
        self.__id: int = id
        self.__junta: Junta = junta
        self.__fecha_generacion: datetime = datetime.now()
        self.__resultados: List[dict] = [
            {"punto_id": p.id, "titulo": p.titulo, **p.calcular_resultado()} for p in junta.puntos
        ]
        self.__contenido: str = self._redactar()

    @property
    def id(self) -> int:
        """Identificador del acta."""
        return self.__id

    @property
    def junta(self) -> Junta:
        """Junta de la que es el acta."""
        return self.__junta

    @property
    def fecha_generacion(self) -> datetime:
        """Momento en el que se generó el acta."""
        return self.__fecha_generacion

    @property
    def contenido(self) -> str:
        """Texto completo del acta."""
        return self.__contenido

    @property
    def resultados(self) -> List[dict]:
        """Resultado de cada punto del orden del día."""
        return [dict(r) for r in self.__resultados]

    def _redactar(self) -> str:
        """Redacta el texto del acta con todos los datos que exige la ley."""
        junta = self.__junta
        comunidad = junta.comunidad
        convocante = (
            f"{junta.convocada_por.nombre} (presidente)" if junta.convocada_por else "No indicado"
        )
        lineas: List[str] = [
            f"ACTA DE LA JUNTA {junta.tipo.value.upper()} DE PROPIETARIOS",
            f"Comunidad: {comunidad.nombre} ({comunidad.direccion})",
            f"Fecha y hora: {junta.fecha:%d/%m/%Y %H:%M}",
            f"Lugar: {junta.lugar or 'No indicado'}",
            f"Convocada por: {convocante}",
            "",
            _TITULOS[0],
        ]
        coeficiente_presente = 0.0
        for vecino in junta.asistentes:
            coeficiente = vecino.vivienda.get_coeficiente() if vecino.vivienda else 0.0
            coeficiente_presente += coeficiente
            piso = vecino.vivienda.piso if vecino.vivienda else "-"
            lineas.append(f"- {vecino.nombre}, vivienda {piso} ({coeficiente:.2f} %)")
        if not junta.asistentes:
            lineas.append("- Ninguno")

        representados = junta.representados()
        if representados:
            lineas.append("")
            lineas.append(_TITULOS[1])
            for vecino in representados:
                coeficiente = vecino.vivienda.get_coeficiente() if vecino.vivienda else 0.0
                coeficiente_presente += coeficiente
                delegado = junta.delegado_de(vecino)
                nombre_delegado = delegado.nombre if delegado else "-"
                lineas.append(
                    f"- {vecino.nombre} ({coeficiente:.2f} %), representado por {nombre_delegado}"
                )
        lineas.append(
            f"Total presente y representado: {coeficiente_presente:.2f} % "
            f"de {comunidad.coeficiente_total():.2f} %"
        )

        lineas.append("")
        lineas.append(_TITULOS[2])
        for numero, punto in enumerate(junta.puntos, start=1):
            resultado = punto.calcular_resultado()
            estado = "APROBADO" if resultado["aprobado"] else "NO APROBADO"
            lineas.append(f"{numero}. {punto.titulo}: {estado}")
            if punto.descripcion:
                lineas.append(f"   {punto.descripcion}")
            for sentido, etiqueta in _ETIQUETAS_SENTIDO.items():
                datos = resultado[sentido]
                nombres = ", ".join(
                    v.vecino.nombre for v in punto.votos if v.sentido.value == sentido
                )
                detalle = f" ({nombres})" if nombres else ""
                votos = f"{datos['votos']} voto" + ("" if datos["votos"] == 1 else "s")
                lineas.append(f"   {etiqueta}: {votos}, {datos['coeficiente']:.2f} %{detalle}")
        if not junta.puntos:
            lineas.append("- Sin puntos en el orden del día")

        lineas.append("")
        lineas.append(f"Acta generada por ActaFácil el {self.__fecha_generacion:%d/%m/%Y %H:%M}.")
        return "\n".join(lineas)

    def exportar_pdf(self) -> bytes:
        """Devuelve el acta en formato PDF."""
        pdf = FPDF()
        pdf.set_title(f"Acta junta {self.junta.id}")
        pdf.set_author("ActaFácil")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        lineas = self.contenido.split("\n")
        pdf.set_font("Helvetica", "B", 14)
        pdf.multi_cell(0, 8, _texto_pdf(lineas[0]), align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)
        for linea in lineas[1:]:
            es_titulo = linea in _TITULOS
            pdf.set_font("Helvetica", "B" if es_titulo else "", 11)
            if es_titulo:
                pdf.ln(2)
            pdf.multi_cell(0, 6, _texto_pdf(linea) or " ", new_x="LMARGIN", new_y="NEXT")
        return bytes(pdf.output())

    def to_dict(self) -> dict:
        """Devuelve los datos del acta."""
        return {
            "id": self.id,
            "junta_id": self.junta.id,
            "comunidad_id": self.junta.comunidad.id,
            "fecha_generacion": self.fecha_generacion.isoformat(timespec="seconds"),
            "contenido": self.contenido,
            "resultados": self.resultados,
        }


def _texto_pdf(texto: str) -> str:
    """Adapta el texto a la fuente estándar del PDF (latin-1), sustituyendo lo que no cabe."""
    return texto.encode("latin-1", errors="replace").decode("latin-1")
