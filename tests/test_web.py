"""Pruebas del servicio de la interfaz web."""

from fastapi.testclient import TestClient

from web_service.main import app

cliente = TestClient(app)


def test_sirve_la_pagina_principal():
    r = cliente.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "ActaFácil" in r.text
    assert cliente.get("/app.js").status_code == 200
    assert cliente.get("/estilos.css").status_code == 200


def test_config_js_con_las_direcciones_de_las_apis():
    r = cliente.get("/config.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert "window.ACTAFACIL_CONFIG" in r.text
    for puerto in ("8001", "8002", "8003"):
        assert puerto in r.text


def test_health():
    assert cliente.get("/health").json()["status"] == "ok"
