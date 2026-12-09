"""Pruebas del juntas-actas-service: los tres casos de uso principales de punta a punta."""

from tests.conftest import PASSWORD, fecha_futura


def _votar(sistema, junta_id, punto_id, token, sentido, en_nombre_de=None):
    datos = {"sentido": sentido}
    if en_nombre_de is not None:
        datos["en_nombre_de"] = en_nombre_de
    return sistema.juntas.post(
        f"/juntas/{junta_id}/puntos/{punto_id}/votos", json=datos, headers=token
    )


def _asistencia(sistema, junta_id, usuario_id, token):
    return sistema.juntas.post(
        f"/juntas/{junta_id}/asistentes", json={"usuario_id": usuario_id}, headers=token
    )


# ----- Caso de uso 1: convocar junta ---------------------------------------------


def test_convocar_junta_notifica_a_todos(sistema, escenario, junta):
    assert junta["abierta"] and junta["tipo"] == "ordinaria"
    assert junta["convocada_por"] == "Ana"
    assert [p["titulo"] for p in junta["puntos"]] == ["Aprobación de cuentas", "Cambio de ascensor"]
    assert sorted(junta["notificados"]) == [
        "ana@example.com",
        "bruno@example.com",
        "carla@example.com",
    ]
    assert len(sistema.email.enviados) == 3
    assert "Aprobación de cuentas" in sistema.email.enviados[0].cuerpo


def test_convocar_junta_errores(sistema, escenario):
    base = {
        "comunidad_id": escenario.comunidad_id,
        "fecha": fecha_futura(),
        "puntos": [{"titulo": "Punto"}],
    }
    # Sin token -> 401; vecino o administrador -> 403
    assert sistema.juntas.post("/juntas", json=base).status_code == 401
    assert (
        sistema.juntas.post("/juntas", json=base, headers=escenario.tokens["bruno"]).status_code
        == 403
    )
    assert (
        sistema.juntas.post("/juntas", json=base, headers=escenario.tokens["admin"]).status_code
        == 403
    )
    # Fecha pasada, sin puntos o tipo inventado -> 422
    for malo in (
        {**base, "fecha": "2020-01-01T10:00:00"},
        {**base, "puntos": []},
        {**base, "tipo": "rara"},
    ):
        assert (
            sistema.juntas.post("/juntas", json=malo, headers=escenario.tokens["ana"]).status_code
            == 422
        )
    # Comunidad que no existe -> 404 (lo dice comunidades-service)
    r = sistema.juntas.post(
        "/juntas", json={**base, "comunidad_id": 999}, headers=escenario.tokens["ana"]
    )
    assert r.status_code == 404


def test_presidente_de_otra_comunidad_no_convoca(sistema, escenario):
    admin = escenario.tokens["admin"]
    otra = sistema.comunidades.post(
        "/comunidades", json={"nombre": "Otra", "direccion": "Calle Sol 2"}, headers=admin
    ).json()["id"]
    vivienda = sistema.comunidades.post(
        f"/comunidades/{otra}/viviendas", json={"piso": "1", "coeficiente": 100}, headers=admin
    ).json()["id"]
    codigo = sistema.comunidades.post(f"/comunidades/{otra}/invitacion", headers=admin).json()[
        "codigo"
    ]
    # Bruno entra también en la otra comunidad y es nombrado su presidente
    sistema.comunidades.post(
        "/comunidades/unirse",
        json={"codigo": codigo, "vivienda_id": vivienda},
        headers=escenario.tokens["bruno"],
    )
    sistema.comunidades.put(
        f"/comunidades/{otra}/presidente",
        json={"usuario_id": escenario.ids["bruno"]},
        headers=admin,
    )
    bruno = sistema.login("bruno@example.com")
    datos = {
        "comunidad_id": escenario.comunidad_id,
        "fecha": fecha_futura(),
        "puntos": [{"titulo": "Presupuesto"}],
    }
    assert sistema.juntas.post("/juntas", json=datos, headers=bruno).status_code == 403
    assert (
        sistema.juntas.post(
            "/juntas", json={**datos, "comunidad_id": otra}, headers=bruno
        ).status_code
        == 201
    )


# ----- Caso de uso 2: votar ------------------------------------------------------


def test_votacion_ponderada_con_delegacion(sistema, escenario, junta):
    jid = junta["id"]
    p1, p2 = (p["id"] for p in junta["puntos"])
    ana, bruno, carla = (escenario.tokens[n] for n in ("ana", "bruno", "carla"))
    ids = escenario.ids

    # Ana (40 %) y Bruno (30 %) asisten; Carla (20 %) delega en Bruno
    assert _asistencia(sistema, jid, ids["ana"], ana).status_code == 201
    assert _asistencia(sistema, jid, ids["bruno"], ana).status_code == 201
    r = sistema.juntas.post(
        f"/juntas/{jid}/delegaciones", json={"delegado_id": ids["bruno"]}, headers=carla
    )
    assert r.status_code == 201
    assert r.json()["representados"] == [
        {"id": ids["carla"], "nombre": "Carla", "delegado_id": ids["bruno"]}
    ]

    # Punto 1: Ana a favor; Bruno en contra por él y por Carla -> 1 voto/40 % frente a 2 votos/50 %
    assert _votar(sistema, jid, p1, ana, "a_favor").status_code == 201
    assert _votar(sistema, jid, p1, bruno, "en_contra").status_code == 201
    r = _votar(sistema, jid, p1, bruno, "en_contra", en_nombre_de=ids["carla"])
    assert (
        r.status_code == 201
        and r.json()["vecino"] == "Carla"
        and r.json()["emitido_por_id"] == ids["bruno"]
    )
    resultado = sistema.juntas.get(f"/juntas/{jid}/puntos/{p1}/resultado", headers=carla).json()
    assert resultado["a_favor"] == {"votos": 1, "coeficiente": 40.0}
    assert resultado["en_contra"] == {"votos": 2, "coeficiente": 50.0}
    assert resultado["aprobado"] is False

    # Punto 2: Ana y Bruno a favor, Carla (vía Bruno) se abstiene -> aprobado
    _votar(sistema, jid, p2, ana, "a_favor")
    _votar(sistema, jid, p2, bruno, "a_favor")
    _votar(sistema, jid, p2, bruno, "abstencion", en_nombre_de=ids["carla"])
    resultado = sistema.juntas.get(f"/juntas/{jid}/puntos/{p2}/resultado", headers=ana).json()
    assert resultado["a_favor"]["coeficiente"] == 70.0 and resultado["aprobado"] is True


def test_reglas_de_voto_por_api(sistema, escenario, junta):
    jid = junta["id"]
    p1 = junta["puntos"][0]["id"]
    ana, bruno, carla = (escenario.tokens[n] for n in ("ana", "bruno", "carla"))
    ids = escenario.ids

    assert _votar(sistema, jid, p1, bruno, "a_favor").status_code == 409  # no está presente
    assert (
        _asistencia(sistema, jid, ids["bruno"], bruno).status_code == 403
    )  # solo la presidenta pasa lista
    _asistencia(sistema, jid, ids["bruno"], ana)
    assert _asistencia(sistema, jid, ids["bruno"], ana).status_code == 409  # ya está
    assert _asistencia(sistema, jid, 999, ana).status_code == 404
    assert _votar(sistema, jid, p1, bruno, "a_favor").status_code == 201
    assert _votar(sistema, jid, p1, bruno, "en_contra").status_code == 409  # ya votó
    assert _votar(sistema, jid, p1, bruno, "talvez").status_code == 422
    assert _votar(sistema, jid, 999, bruno, "a_favor").status_code == 404
    assert (
        _votar(sistema, jid, p1, bruno, "a_favor", en_nombre_de=ids["carla"]).status_code == 403
    )  # sin delegación
    assert (
        _votar(sistema, jid, p1, escenario.tokens["admin"], "a_favor").status_code == 403
    )  # admin no vota
    assert _votar(sistema, 999, p1, bruno, "a_favor").status_code == 404

    # Delegaciones no válidas
    assert (
        sistema.juntas.post(
            f"/juntas/{jid}/delegaciones", json={"delegado_id": ids["ana"]}, headers=bruno
        ).status_code
        == 409
    )  # está presente
    assert (
        sistema.juntas.post(
            f"/juntas/{jid}/delegaciones", json={"delegado_id": ids["carla"]}, headers=carla
        ).status_code
        == 400
    )  # en sí misma

    # Un usuario ajeno a la comunidad no puede ver ni votar
    sistema.auth.post(
        "/auth/registro", json={"nombre": "Zoe", "email": "zoe@example.com", "password": PASSWORD}
    )
    zoe = sistema.login("zoe@example.com")
    assert sistema.juntas.get(f"/juntas/{jid}", headers=zoe).status_code == 403
    assert _votar(sistema, jid, p1, zoe, "a_favor").status_code == 403


# ----- Caso de uso 3: generar acta -------------------------------------------------


def test_generar_y_consultar_acta(sistema, escenario, junta):
    jid = junta["id"]
    p1 = junta["puntos"][0]["id"]
    ana, bruno, carla = (escenario.tokens[n] for n in ("ana", "bruno", "carla"))
    _asistencia(sistema, jid, escenario.ids["ana"], ana)
    _votar(sistema, jid, p1, ana, "a_favor")

    assert sistema.juntas.get(f"/juntas/{jid}/acta", headers=bruno).status_code == 404  # aún no hay
    assert sistema.juntas.post(f"/juntas/{jid}/acta", headers=bruno).status_code == 403
    r = sistema.juntas.post(f"/juntas/{jid}/acta", headers=ana)
    assert r.status_code == 201, r.text
    acta = r.json()
    assert acta["junta_id"] == jid
    assert "Aprobación de cuentas: APROBADO" in acta["contenido"]
    assert "Cambio de ascensor: NO APROBADO" in acta["contenido"]
    assert "Ana, vivienda 1ºA (40.00 %)" in acta["contenido"]
    assert (
        sistema.juntas.post(f"/juntas/{jid}/acta", headers=ana).status_code == 409
    )  # solo una vez

    # La junta queda cerrada
    assert sistema.juntas.get(f"/juntas/{jid}", headers=bruno).json()["abierta"] is False
    assert _votar(sistema, jid, p1, ana, "en_contra").status_code == 409

    # Todos los vecinos y el administrador consultan el acta (RF-10)
    for token in (bruno, carla, escenario.tokens["admin"]):
        assert sistema.juntas.get(f"/juntas/{jid}/acta", headers=token).status_code == 200
    pdf = sistema.juntas.get(f"/juntas/{jid}/acta/pdf", headers=carla)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    actas = sistema.juntas.get(
        f"/actas?comunidad_id={escenario.comunidad_id}", headers=bruno
    ).json()
    assert [a["id"] for a in actas] == [acta["id"]]


def test_vecino_nuevo_puede_ver_actas_anteriores(sistema, escenario, junta):
    sistema.juntas.post(f"/juntas/{junta['id']}/acta", headers=escenario.tokens["ana"])
    r = sistema.comunidades.post(
        f"/invitaciones/{escenario.codigo}/registro",
        json={
            "vivienda_id": escenario.viviendas["2ºB"],
            "nombre": "Dani",
            "email": "dani@example.com",
            "password": PASSWORD,
        },
    )
    dani = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert sistema.juntas.get(f"/juntas/{junta['id']}/acta", headers=dani).status_code == 200
    assert (
        len(
            sistema.juntas.get(f"/actas?comunidad_id={escenario.comunidad_id}", headers=dani).json()
        )
        == 1
    )


def test_listar_juntas(sistema, escenario, junta):
    bruno = escenario.tokens["bruno"]
    assert [j["id"] for j in sistema.juntas.get("/juntas", headers=bruno).json()] == [junta["id"]]
    assert (
        len(
            sistema.juntas.get(
                f"/juntas?comunidad_id={escenario.comunidad_id}", headers=escenario.tokens["admin"]
            ).json()
        )
        == 1
    )
    assert sistema.juntas.get("/juntas?comunidad_id=999", headers=bruno).status_code == 404


def test_si_comunidades_no_responde_se_devuelve_503(sistema, escenario):
    import httpx

    import juntas_service.main as juntas_main
    from common.cliente_http import ClienteServicio

    def caido(request):
        raise httpx.ConnectError("sin conexión", request=request)

    juntas_main.junta_service._comunidades = ClienteServicio(
        "comunidades-service",
        "http://comunidades",
        http=httpx.Client(transport=httpx.MockTransport(caido)),
    )
    datos = {
        "comunidad_id": escenario.comunidad_id,
        "fecha": fecha_futura(),
        "puntos": [{"titulo": "Presupuesto"}],
    }
    r = sistema.juntas.post("/juntas", json=datos, headers=escenario.tokens["ana"])
    assert r.status_code == 503
    assert "comunidades-service" in r.json()["detail"]


def test_la_junta_indica_quien_ha_votado_cada_punto(sistema, escenario, junta):
    jid = junta["id"]
    p1 = junta["puntos"][0]["id"]
    ana = escenario.tokens["ana"]
    _asistencia(sistema, jid, escenario.ids["ana"], ana)
    _votar(sistema, jid, p1, ana, "a_favor")
    puntos = sistema.juntas.get(f"/juntas/{jid}", headers=escenario.tokens["bruno"]).json()[
        "puntos"
    ]
    assert puntos[0]["votantes"] == [escenario.ids["ana"]]
    assert puntos[1]["votantes"] == []
