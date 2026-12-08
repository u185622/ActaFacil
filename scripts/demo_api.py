"""Demo de punta a punta contra los microservicios en marcha (local o Docker).

1. Levanta los servicios:   docker compose up --build
2. Ejecuta la demo:         python scripts/demo_api.py

Hace todo el recorrido por HTTP: login del administrador, comunidad, viviendas,
invitación, registro de vecinos, nombramiento de presidenta, convocatoria,
asistencia, delegación, votaciones y acta en PDF (se guarda en actas_generadas/).
"""

import os
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import httpx

AUTH = os.getenv("AUTH_URL", "http://localhost:8001")
COMUNIDADES = os.getenv("COMUNIDADES_URL", "http://localhost:8002")
JUNTAS = os.getenv("JUNTAS_URL", "http://localhost:8003")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@actafacil.es")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin1234")
PASSWORD = "clave-segura-123"


def paso(texto: str) -> None:
    """Imprime el título de un paso."""
    print(f"\n=== {texto}")


def comprobar(respuesta: httpx.Response, esperado: int) -> dict:
    """Comprueba el código de estado y devuelve el JSON (o sale con el error)."""
    if respuesta.status_code != esperado:
        print(
            f"ERROR {respuesta.status_code} en {respuesta.request.method} {respuesta.request.url}"
        )
        print(respuesta.text)
        sys.exit(1)
    return respuesta.json() if "json" in respuesta.headers.get("content-type", "") else {}


def login(http: httpx.Client, email: str, password: str = PASSWORD) -> dict:
    """Inicia sesión y devuelve la cabecera Authorization."""
    datos = comprobar(
        http.post(f"{AUTH}/auth/login", data={"username": email, "password": password}), 200
    )
    return {"Authorization": f"Bearer {datos['access_token']}"}


def main() -> None:
    """Recorre los tres casos de uso principales."""
    sufijo = uuid.uuid4().hex[:6]  # para poder ejecutar la demo varias veces seguidas
    with httpx.Client(timeout=10) as http:
        paso("Comprobando que los tres servicios están vivos")
        for url in (AUTH, COMUNIDADES, JUNTAS):
            try:
                print(" ", comprobar(http.get(f"{url}/health"), 200))
            except httpx.HTTPError:
                print(f"No se puede conectar con {url}. ¿Has hecho 'docker compose up'?")
                sys.exit(1)

        paso("El administrador inicia sesión (JWT)")
        admin = login(http, ADMIN_EMAIL, ADMIN_PASSWORD)
        print("  Token recibido:", admin["Authorization"][:40] + "...")

        paso("Crea la comunidad y sus viviendas")
        comunidad = comprobar(
            http.post(
                f"{COMUNIDADES}/comunidades",
                json={"nombre": f"Residencial Los Olmos {sufijo}", "direccion": "Calle Mayor 10"},
                headers=admin,
            ),
            201,
        )
        cid = comunidad["id"]
        viviendas = {}
        for piso, coeficiente in [("1ºA", 35), ("1ºB", 25), ("2ºA", 25), ("2ºB", 15)]:
            v = comprobar(
                http.post(
                    f"{COMUNIDADES}/comunidades/{cid}/viviendas",
                    json={"piso": piso, "coeficiente": coeficiente},
                    headers=admin,
                ),
                201,
            )
            viviendas[piso] = v["id"]
            print(f"  Vivienda {piso}: {coeficiente} %")

        paso("Genera el enlace de invitación")
        invitacion = comprobar(
            http.post(f"{COMUNIDADES}/comunidades/{cid}/invitacion", headers=admin), 201
        )
        print("  Enlace:", invitacion["enlace"])

        paso("Los vecinos se registran desde el enlace")
        ids = {}
        for nombre, piso in [("Ana", "1ºA"), ("Bruno", "1ºB"), ("Carla", "2ºA"), ("David", "2ºB")]:
            r = comprobar(
                http.post(
                    f"{COMUNIDADES}/invitaciones/{invitacion['codigo']}/registro",
                    json={
                        "vivienda_id": viviendas[piso],
                        "nombre": nombre,
                        "email": f"{nombre.lower()}.{sufijo}@example.com",
                        "password": PASSWORD,
                    },
                ),
                201,
            )
            ids[nombre] = r["usuario"]["id"]
            print(f"  {nombre} -> vivienda {piso}")

        paso("El administrador nombra presidenta a Ana")
        comprobar(
            http.put(
                f"{COMUNIDADES}/comunidades/{cid}/presidente",
                json={"usuario_id": ids["Ana"]},
                headers=admin,
            ),
            200,
        )
        tokens = {n: login(http, f"{n.lower()}.{sufijo}@example.com") for n in ids}

        paso("Caso de uso 1: Ana convoca la junta")
        fecha = (datetime.now() + timedelta(days=7)).replace(second=0, microsecond=0)
        junta = comprobar(
            http.post(
                f"{JUNTAS}/juntas",
                json={
                    "comunidad_id": cid,
                    "fecha": fecha.isoformat(),
                    "tipo": "ordinaria",
                    "lugar": "Portal del edificio",
                    "puntos": [
                        {"titulo": "Aprobación de cuentas 2026"},
                        {
                            "titulo": "Cambio del ascensor",
                            "descripcion": "Presupuesto de 30.000 euros",
                        },
                    ],
                },
                headers=tokens["Ana"],
            ),
            201,
        )
        jid = junta["id"]
        cuentas, ascensor = (p["id"] for p in junta["puntos"])
        print(f"  Junta {jid} convocada: {len(junta['notificados'])} vecinos notificados")
        for email in junta["notificados"]:
            print(f"    - {email}")

        paso("Ana pasa lista; David no asiste y delega en Bruno")
        for nombre in ("Ana", "Bruno", "Carla"):
            comprobar(
                http.post(
                    f"{JUNTAS}/juntas/{jid}/asistentes",
                    json={"usuario_id": ids[nombre]},
                    headers=tokens["Ana"],
                ),
                201,
            )
        comprobar(
            http.post(
                f"{JUNTAS}/juntas/{jid}/delegaciones",
                json={"delegado_id": ids["Bruno"]},
                headers=tokens["David"],
            ),
            201,
        )

        paso("Caso de uso 2: votaciones")
        votos = [
            ("Ana", cuentas, "a_favor", None),
            ("Bruno", cuentas, "a_favor", None),
            ("Carla", cuentas, "abstencion", None),
            ("Bruno", cuentas, "a_favor", "David"),
            ("Ana", ascensor, "a_favor", None),
            ("Bruno", ascensor, "en_contra", None),
            ("Carla", ascensor, "en_contra", None),
            ("Bruno", ascensor, "en_contra", "David"),
        ]
        for emisor, punto, sentido, representado in votos:
            cuerpo = {"sentido": sentido}
            if representado:
                cuerpo["en_nombre_de"] = ids[representado]
            comprobar(
                http.post(
                    f"{JUNTAS}/juntas/{jid}/puntos/{punto}/votos",
                    json=cuerpo,
                    headers=tokens[emisor],
                ),
                201,
            )
            extra = f" (en nombre de {representado})" if representado else ""
            print(f"  {emisor}{extra}: {sentido} en el punto {punto}")

        repetido = http.post(
            f"{JUNTAS}/juntas/{jid}/puntos/{cuentas}/votos",
            json={"sentido": "en_contra"},
            headers=tokens["Carla"],
        )
        detalle = repetido.json()["detail"]
        print(f"  Carla intenta votar dos veces -> {repetido.status_code}: {detalle}")
        sin_permiso = http.post(f"{JUNTAS}/juntas/{jid}/acta", headers=tokens["Bruno"])
        detalle = sin_permiso.json()["detail"]
        print(f"  Bruno intenta generar el acta -> {sin_permiso.status_code}: {detalle}")

        paso("Caso de uso 3: Ana cierra la junta y genera el acta")
        acta = comprobar(http.post(f"{JUNTAS}/juntas/{jid}/acta", headers=tokens["Ana"]), 201)
        print(acta["contenido"])

        pdf = http.get(f"{JUNTAS}/juntas/{jid}/acta/pdf", headers=tokens["Carla"])
        comprobar(pdf, 200)
        carpeta = Path("actas_generadas")
        carpeta.mkdir(exist_ok=True)
        fichero = carpeta / f"acta_junta_{jid}_{sufijo}.pdf"
        fichero.write_bytes(pdf.content)
        print(f"\nPDF descargado por Carla en {fichero} ({len(pdf.content)} bytes)")
        print("\nDemo terminada correctamente.")


if __name__ == "__main__":
    main()
