"""Los datos se guardan en disco y sobreviven a un reinicio de los servicios."""

import pytest

from common.persistencia import Almacen, Contador
from tests.conftest import PASSWORD, crear_sistema, fecha_futura


@pytest.fixture
def carpeta(tmp_path):
    """Carpeta de datos temporal para cada test."""
    return str(tmp_path)


@pytest.fixture
def sistema(carpeta):
    """En este módulo los servicios guardan sus datos en la carpeta temporal."""
    return crear_sistema(carpeta)


def test_almacen_guarda_y_carga(carpeta):
    almacen = Almacen("prueba", carpeta)
    assert almacen.cargar() is None
    contador = Contador()
    contador.siguiente()
    almacen.guardar({"datos": [1, 2, 3], "ids": contador})
    estado = Almacen("prueba", carpeta).cargar()
    assert estado["datos"] == [1, 2, 3]
    assert estado["ids"].siguiente() == 2


def test_sin_carpeta_no_guarda_nada(tmp_path):
    almacen = Almacen("prueba", "")
    almacen.guardar({"x": 1})
    assert almacen.cargar() is None
    assert list(tmp_path.iterdir()) == []


def test_un_fichero_corrupto_no_impide_arrancar(carpeta, tmp_path):
    (tmp_path / "prueba.pkl").write_bytes(b"esto no es un pickle")
    assert Almacen("prueba", carpeta).cargar() is None


def test_todo_sigue_ahi_tras_reiniciar(sistema, escenario, junta, carpeta):
    jid = junta["id"]
    p1 = junta["puntos"][0]["id"]
    ana = escenario.tokens["ana"]
    assert (
        sistema.juntas.post(
            f"/juntas/{jid}/asistentes", json={"usuario_id": escenario.ids["ana"]}, headers=ana
        ).status_code
        == 201
    )
    r = sistema.juntas.post(
        f"/juntas/{jid}/puntos/{p1}/votos", json={"sentido": "a_favor"}, headers=ana
    )
    assert r.status_code == 201, r.text

    # Se "reinician" los tres servicios: objetos nuevos que leen los mismos ficheros.
    reiniciado = crear_sistema(carpeta)

    # Las cuentas siguen existiendo y el token anterior sigue valiendo.
    ana_nueva = reiniciado.login("ana@example.com", PASSWORD)
    assert reiniciado.auth.get("/auth/me", headers=ana).json()["rol"] == "presidente"

    # La comunidad, sus viviendas y vecinos siguen ahí.
    comunidad = reiniciado.comunidades.get(
        f"/comunidades/{escenario.comunidad_id}", headers=ana_nueva
    ).json()
    assert comunidad["presidente_id"] == escenario.ids["ana"]
    assert (
        len(
            reiniciado.comunidades.get(
                f"/comunidades/{escenario.comunidad_id}/vecinos", headers=ana_nueva
            ).json()
        )
        == 3
    )

    # La junta conserva la asistencia y el voto, y no se puede votar dos veces.
    junta_cargada = reiniciado.juntas.get(f"/juntas/{jid}", headers=ana_nueva).json()
    assert junta_cargada["puntos"][0]["votantes"] == [escenario.ids["ana"]]
    r = reiniciado.juntas.post(
        f"/juntas/{jid}/puntos/{p1}/votos", json={"sentido": "en_contra"}, headers=ana_nueva
    )
    assert r.status_code == 409

    # Los ids continúan donde se quedaron (no se repiten).
    nueva = reiniciado.juntas.post(
        "/juntas",
        json={
            "comunidad_id": escenario.comunidad_id,
            "fecha": fecha_futura(),
            "tipo": "extraordinaria",
            "puntos": [{"titulo": "Pintar el portal"}],
        },
        headers=ana_nueva,
    ).json()
    assert nueva["id"] == jid + 1

    # Se puede cerrar la junta y su acta también se guarda.
    assert reiniciado.juntas.post(f"/juntas/{jid}/acta", headers=ana_nueva).status_code == 201
    otra_vez = crear_sistema(carpeta)
    acta = otra_vez.juntas.get(f"/juntas/{jid}/acta", headers=ana_nueva).json()
    assert "Aprobación de cuentas: APROBADO" in acta["contenido"]
