"""Fixtures comunes: levanta los tres microservicios en memoria y conectados entre sí.

Las llamadas entre servicios (comunidades -> auth, juntas -> comunidades) pasan
por un TestClient en lugar de por la red, pero siguen siendo peticiones HTTP
completas con su token, sus códigos de estado y su JSON.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict

import pytest
from fastapi.testclient import TestClient

import auth_service.main as auth_main
import comunidades_service.main as comunidades_main
import juntas_service.main as juntas_main
from auth_service.service import AuthService
from common import config
from common.cliente_http import ClienteServicio
from common.persistencia import Almacen
from comunidades_service.service import ComunidadService
from juntas_service.email_service import EmailService
from juntas_service.service import ActaService, JuntaService

ADMIN = {"email": config.ADMIN_EMAIL, "password": config.ADMIN_PASSWORD}
PASSWORD = "clave-segura-123"


@dataclass
class Sistema:
    """Los tres servicios listos para recibir peticiones."""

    auth: TestClient
    comunidades: TestClient
    juntas: TestClient
    email: EmailService

    def login(self, email: str, password: str = PASSWORD) -> Dict[str, str]:
        """Inicia sesión y devuelve la cabecera Authorization."""
        respuesta = self.auth.post("/auth/login", data={"username": email, "password": password})
        assert respuesta.status_code == 200, respuesta.text
        return {"Authorization": f"Bearer {respuesta.json()['access_token']}"}


def crear_sistema(carpeta: str = "") -> Sistema:
    """Crea los tres servicios y los conecta entre sí.

    Sin `carpeta` trabajan solo en memoria. Con `carpeta` guardan sus datos ahí y,
    si ya había datos, los cargan (es lo que pasa al reiniciar un servicio).
    """
    auth_main.servicio = AuthService(Almacen("auth", carpeta))
    auth_main.servicio.asegurar_administrador_inicial(
        config.ADMIN_NOMBRE, config.ADMIN_EMAIL, config.ADMIN_PASSWORD
    )
    auth = TestClient(auth_main.app)

    comunidades_main.servicio = ComunidadService(
        ClienteServicio("auth-service", "http://auth", http=auth), Almacen("comunidades", carpeta)
    )
    comunidades = TestClient(comunidades_main.app)

    email = EmailService()
    juntas_main.email_service = email
    juntas_main.junta_service = JuntaService(
        ClienteServicio("comunidades-service", "http://comunidades", http=comunidades),
        email,
        Almacen("juntas", carpeta),
    )
    juntas_main.acta_service = ActaService(juntas_main.junta_service)
    juntas = TestClient(juntas_main.app)

    return Sistema(auth, comunidades, juntas, email)


@pytest.fixture
def sistema() -> Sistema:
    """Servicios nuevos (sin datos y sin guardar en disco) para cada test."""
    return crear_sistema()


@pytest.fixture
def admin(sistema: Sistema) -> Dict[str, str]:
    """Cabecera del administrador inicial."""
    return sistema.login(ADMIN["email"], ADMIN["password"])


@dataclass
class Escenario:
    """Comunidad con cuatro viviendas, tres vecinos registrados y un presidente."""

    comunidad_id: int
    viviendas: Dict[str, int]
    ids: Dict[str, int]
    tokens: Dict[str, Dict[str, str]]
    codigo: str


@pytest.fixture
def escenario(sistema: Sistema, admin: Dict[str, str]) -> Escenario:
    """Prepara una comunidad lista para convocar juntas.

    Viviendas: 1ºA 40 %, 1ºB 30 %, 2ºA 20 %, 2ºB 10 % (libre).
    Vecinos: ana (1ºA, presidenta), bruno (1ºB) y carla (2ºA).
    """
    r = sistema.comunidades.post(
        "/comunidades",
        json={"nombre": "Residencial Olmos", "direccion": "Calle Mayor 1"},
        headers=admin,
    )
    assert r.status_code == 201, r.text
    comunidad_id = r.json()["id"]

    viviendas: Dict[str, int] = {}
    for piso, coeficiente in [("1ºA", 40), ("1ºB", 30), ("2ºA", 20), ("2ºB", 10)]:
        r = sistema.comunidades.post(
            f"/comunidades/{comunidad_id}/viviendas",
            json={"piso": piso, "coeficiente": coeficiente},
            headers=admin,
        )
        assert r.status_code == 201, r.text
        viviendas[piso] = r.json()["id"]

    codigo = sistema.comunidades.post(
        f"/comunidades/{comunidad_id}/invitacion", headers=admin
    ).json()["codigo"]

    ids: Dict[str, int] = {}
    for nombre, piso in [("ana", "1ºA"), ("bruno", "1ºB"), ("carla", "2ºA")]:
        r = sistema.comunidades.post(
            f"/invitaciones/{codigo}/registro",
            json={
                "vivienda_id": viviendas[piso],
                "nombre": nombre.capitalize(),
                "email": f"{nombre}@example.com",
                "password": PASSWORD,
            },
        )
        assert r.status_code == 201, r.text
        ids[nombre] = r.json()["usuario"]["id"]

    r = sistema.comunidades.put(
        f"/comunidades/{comunidad_id}/presidente", json={"usuario_id": ids["ana"]}, headers=admin
    )
    assert r.status_code == 200, r.text

    # Tras el nombramiento se vuelve a iniciar sesión para tener el rol nuevo en el token.
    tokens = {nombre: sistema.login(f"{nombre}@example.com") for nombre in ids}
    tokens["admin"] = admin
    return Escenario(comunidad_id, viviendas, ids, tokens, codigo)


def fecha_futura(dias: int = 7) -> str:
    """Fecha en formato ISO dentro de unos días."""
    return (datetime.now() + timedelta(days=dias)).replace(microsecond=0).isoformat()


@pytest.fixture
def junta(sistema: Sistema, escenario: Escenario) -> dict:
    """Junta convocada por la presidenta con dos puntos."""
    r = sistema.juntas.post(
        "/juntas",
        json={
            "comunidad_id": escenario.comunidad_id,
            "fecha": fecha_futura(),
            "tipo": "ordinaria",
            "lugar": "Portal",
            "puntos": [
                {"titulo": "Aprobación de cuentas", "descripcion": "Ejercicio 2026"},
                {"titulo": "Cambio de ascensor"},
            ],
        },
        headers=escenario.tokens["ana"],
    )
    assert r.status_code == 201, r.text
    return r.json()
