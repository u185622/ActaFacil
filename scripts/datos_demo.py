"""Carga un escenario fijo y limpio para presentar ActaFácil.

A diferencia de demo_api.py (que añade un sufijo aleatorio para poder repetirse),
este script crea siempre los mismos datos, con nombres y correos presentables.
Usa solo las APIs públicas, igual que la interfaz web.

Uso, con los servicios en marcha y los datos vacíos:

    docker compose down -v            # borra los datos anteriores
    docker compose up -d --build      # arranca de cero
    python scripts/datos_demo.py      # carga el escenario

Si los datos ya existen, el script se detiene sin tocar nada.

Escenario:
  - Residencial Los Olmos (Vigo), 6 viviendas y 6 vecinos. Ana es la presidenta.
  - Una junta ordinaria ya celebrada, cerrada y con su acta (con fecha de hoy:
    el backend no deja convocar juntas en el pasado).
  - Una junta extraordinaria abierta: Ana, Bruno y Carla presentes, y David
    ha delegado en Bruno. Nadie ha votado aún: las votaciones se hacen en directo.
  - Edificio Atlántico, con sus viviendas pero sin vecinos todavía.
"""

import os
import sys
from datetime import datetime, timedelta

import httpx

AUTH = os.getenv("AUTH_URL", "http://localhost:8001")
COMUNIDADES = os.getenv("COMUNIDADES_URL", "http://localhost:8002")
JUNTAS = os.getenv("JUNTAS_URL", "http://localhost:8003")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@actafacil.es")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin1234")

# Todos los vecinos de la demo comparten esta contraseña.
PASSWORD = "demo1234"

# (nombre, piso, coeficiente, email)
VECINOS = [
    ("Ana García", "1ºA", 18, "ana@example.com"),
    ("Bruno Pereira", "1ºB", 18, "bruno@example.com"),
    ("Carla Souto", "2ºA", 18, "carla@example.com"),
    ("David Iglesias", "2ºB", 18, "david@example.com"),
    ("Elena Varela", "Bajo A", 14, "elena@example.com"),
    ("Fernando Otero", "Bajo B", 14, "fernando@example.com"),
]


class ErrorDemo(Exception):
    """Fallo al cargar el escenario."""


def comprobar(respuesta: httpx.Response, esperado: int) -> dict:
    """Comprueba el código de estado y devuelve el JSON."""
    if respuesta.status_code != esperado:
        raise ErrorDemo(
            f"{respuesta.request.method} {respuesta.request.url} -> "
            f"{respuesta.status_code}: {respuesta.text}"
        )
    return respuesta.json() if "json" in respuesta.headers.get("content-type", "") else {}


def login(http: httpx.Client, email: str, password: str = PASSWORD) -> dict:
    """Inicia sesión y devuelve la cabecera Authorization."""
    datos = comprobar(
        http.post(f"{AUTH}/auth/login", data={"username": email, "password": password}), 200
    )
    return {"Authorization": f"Bearer {datos['access_token']}"}


def crear_comunidad(http, admin, nombre, direccion, viviendas) -> tuple:
    """Crea una comunidad con sus viviendas. Devuelve (id, {piso: vivienda_id})."""
    comunidad = comprobar(
        http.post(
            f"{COMUNIDADES}/comunidades",
            json={"nombre": nombre, "direccion": direccion},
            headers=admin,
        ),
        201,
    )
    ids = {}
    for piso, coeficiente in viviendas:
        v = comprobar(
            http.post(
                f"{COMUNIDADES}/comunidades/{comunidad['id']}/viviendas",
                json={"piso": piso, "coeficiente": coeficiente},
                headers=admin,
            ),
            201,
        )
        ids[piso] = v["id"]
    return comunidad["id"], ids


def convocar(http, token, comunidad_id, fecha, tipo, lugar, puntos) -> dict:
    return comprobar(
        http.post(
            f"{JUNTAS}/juntas",
            json={
                "comunidad_id": comunidad_id,
                "fecha": fecha.isoformat(),
                "tipo": tipo,
                "lugar": lugar,
                "puntos": puntos,
            },
            headers=token,
        ),
        201,
    )


def main() -> None:
    with httpx.Client(timeout=10) as http:
        for url in (AUTH, COMUNIDADES, JUNTAS):
            try:
                comprobar(http.get(f"{url}/health"), 200)
            except httpx.HTTPError:
                raise ErrorDemo(f"No se puede conectar con {url}. ¿Has hecho 'docker compose up'?")

        admin = login(http, ADMIN_EMAIL, ADMIN_PASSWORD)
        existentes = comprobar(http.get(f"{COMUNIDADES}/comunidades", headers=admin), 200)
        if existentes:
            raise ErrorDemo(
                "Ya hay datos cargados. Para empezar de cero: "
                "docker compose down -v && docker compose up -d --build"
            )

        print("Creando Residencial Los Olmos...")
        cid, viviendas = crear_comunidad(
            http, admin, "Residencial Los Olmos", "Calle Venezuela 32, Vigo",
            [(piso, coef) for _, piso, coef, _ in VECINOS],
        )

        invitacion = comprobar(
            http.post(f"{COMUNIDADES}/comunidades/{cid}/invitacion", headers=admin), 201
        )
        ids = {}
        for nombre, piso, _, email in VECINOS:
            r = comprobar(
                http.post(
                    f"{COMUNIDADES}/invitaciones/{invitacion['codigo']}/registro",
                    json={
                        "vivienda_id": viviendas[piso],
                        "nombre": nombre,
                        "email": email,
                        "password": PASSWORD,
                    },
                ),
                201,
            )
            ids[nombre.split()[0]] = r["usuario"]["id"]

        comprobar(
            http.put(
                f"{COMUNIDADES}/comunidades/{cid}/presidente",
                json={"usuario_id": ids["Ana"]},
                headers=admin,
            ),
            200,
        )
        # Se vuelve a iniciar sesión después del nombramiento para que Ana tenga el rol nuevo.
        tokens = {nombre.split()[0]: login(http, email) for nombre, _, _, email in VECINOS}

        print("Celebrando la junta ordinaria (cerrada, con acta)...")
        # El backend solo admite juntas con fecha futura, así que la "ya celebrada"
        # se fecha a los pocos minutos y la abierta, una hora después.
        ahora = datetime.now().replace(second=0, microsecond=0)
        fecha_ordinaria = ahora + timedelta(minutes=2)
        fecha_extra = (ahora + timedelta(hours=1)).replace(minute=0) + timedelta(minutes=30)
        ordinaria = convocar(
            http, tokens["Ana"], cid,
            fecha_ordinaria,
            "ordinaria", "Local social, planta baja",
            [
                {"titulo": "Aprobación de las cuentas de 2026"},
                {"titulo": "Presupuesto para 2027", "descripcion": "Cuota mensual de 65 € por vivienda"},
                {"titulo": "Cambio de empresa de limpieza", "descripcion": "Ahorro estimado de 1.200 € al año"},
            ],
        )
        jid = ordinaria["id"]
        cuentas, presupuesto, limpieza = (p["id"] for p in ordinaria["puntos"])
        for nombre in ("Ana", "Bruno", "Carla", "Elena", "Fernando"):
            comprobar(
                http.post(f"{JUNTAS}/juntas/{jid}/asistentes", json={"usuario_id": ids[nombre]},
                          headers=tokens["Ana"]),
                201,
            )
        comprobar(
            http.post(f"{JUNTAS}/juntas/{jid}/delegaciones", json={"delegado_id": ids["Carla"]},
                      headers=tokens["David"]),
            201,
        )
        votos = {
            cuentas: {"Ana": "a_favor", "Bruno": "a_favor", "Carla": "a_favor", "David": "a_favor",
                      "Elena": "abstencion", "Fernando": "a_favor"},
            presupuesto: {"Ana": "a_favor", "Bruno": "a_favor", "Carla": "en_contra", "David": "en_contra",
                          "Elena": "a_favor", "Fernando": "a_favor"},
            limpieza: {"Ana": "a_favor", "Bruno": "en_contra", "Carla": "en_contra", "David": "en_contra",
                       "Elena": "en_contra", "Fernando": "abstencion"},
        }
        for punto, por_vecino in votos.items():
            for votante, sentido in por_vecino.items():
                cuerpo = {"sentido": sentido}
                emisor = votante
                if votante == "David":  # vota Carla en su nombre
                    emisor, cuerpo["en_nombre_de"] = "Carla", ids["David"]
                comprobar(
                    http.post(f"{JUNTAS}/juntas/{jid}/puntos/{punto}/votos", json=cuerpo,
                              headers=tokens[emisor]),
                    201,
                )
        comprobar(http.post(f"{JUNTAS}/juntas/{jid}/acta", headers=tokens["Ana"]), 201)

        print("Convocando la junta extraordinaria (abierta, para votar en directo)...")
        extra = convocar(
            http, tokens["Ana"], cid,
            fecha_extra,
            "extraordinaria", "Local social, planta baja",
            [
                {"titulo": "Instalación de placas solares",
                 "descripcion": "Presupuesto de 18.400 € con subvención del 40 %"},
                {"titulo": "Pintura de la fachada",
                 "descripcion": "Derrama de 300 € por vivienda en dos plazos"},
            ],
        )
        for nombre in ("Ana", "Bruno", "Carla"):
            comprobar(
                http.post(f"{JUNTAS}/juntas/{extra['id']}/asistentes", json={"usuario_id": ids[nombre]},
                          headers=tokens["Ana"]),
                201,
            )
        comprobar(
            http.post(f"{JUNTAS}/juntas/{extra['id']}/delegaciones", json={"delegado_id": ids["Bruno"]},
                      headers=tokens["David"]),
            201,
        )

        print("Creando Edificio Atlántico...")
        crear_comunidad(
            http, admin, "Edificio Atlántico", "Avenida de Beiramar 42, Vigo",
            [("Bajo", 12), ("1ºA", 16), ("1ºB", 16), ("2ºA", 16), ("2ºB", 16), ("Ático", 24)],
        )

    print("\nEscenario de demo listo en http://localhost:8080\n")
    print(f"  Administrador   {ADMIN_EMAIL} / {ADMIN_PASSWORD}")
    for nombre, piso, _, email in VECINOS:
        rol = "Presidenta" if nombre.startswith("Ana") else "Vecino/a"
        print(f"  {rol:<15} {email:<22} ({nombre}, {piso})")
    print(f"\n  Contraseña de todos los vecinos: {PASSWORD}")
    print("  Elena y Fernando no están en la junta abierta: Ana puede pasarles lista en directo.")


if __name__ == "__main__":
    try:
        main()
    except ErrorDemo as e:
        print(f"ERROR: {e}")
        sys.exit(1)
