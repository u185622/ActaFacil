"""Pruebas del comunidades-service (incluye sus llamadas al auth-service)."""

from tests.conftest import PASSWORD


def _crear_comunidad(sistema, admin, nombre="Olmos"):
    r = sistema.comunidades.post(
        "/comunidades", json={"nombre": nombre, "direccion": "Calle Mayor 1"}, headers=admin
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_solo_un_administrador_crea_comunidades(sistema, admin):
    sistema.auth.post(
        "/auth/registro", json={"nombre": "Ana", "email": "ana@example.com", "password": PASSWORD}
    )
    vecino = sistema.login("ana@example.com")
    r = sistema.comunidades.post(
        "/comunidades", json={"nombre": "Pinos", "direccion": "Calle Luna 3"}, headers=vecino
    )
    assert r.status_code == 403
    assert (
        sistema.comunidades.post(
            "/comunidades", json={"nombre": "Pinos", "direccion": "Calle Luna 3"}
        ).status_code
        == 401
    )
    _crear_comunidad(sistema, admin)
    assert len(sistema.comunidades.get("/comunidades", headers=admin).json()) == 1


def test_viviendas_y_coeficientes(sistema, admin):
    cid = _crear_comunidad(sistema, admin)
    ruta = f"/comunidades/{cid}/viviendas"
    assert (
        sistema.comunidades.post(
            ruta, json={"piso": "1A", "coeficiente": 60}, headers=admin
        ).status_code
        == 201
    )
    assert (
        sistema.comunidades.post(
            ruta, json={"piso": "1A", "coeficiente": 10}, headers=admin
        ).status_code
        == 409
    )
    assert (
        sistema.comunidades.post(
            ruta, json={"piso": "1B", "coeficiente": 50}, headers=admin
        ).status_code
        == 400
    )
    assert (
        sistema.comunidades.post(
            ruta, json={"piso": "1B", "coeficiente": -1}, headers=admin
        ).status_code
        == 422
    )
    assert (
        sistema.comunidades.post(
            ruta, json={"piso": "1B", "coeficiente": 40}, headers=admin
        ).status_code
        == 201
    )
    comunidad = sistema.comunidades.get(f"/comunidades/{cid}", headers=admin).json()
    assert comunidad["coeficiente_total"] == 100
    assert (
        sistema.comunidades.post(
            "/comunidades/99/viviendas", json={"piso": "1", "coeficiente": 1}, headers=admin
        ).status_code
        == 404
    )


def test_otro_administrador_no_gestiona_mi_comunidad(sistema, admin):
    cid = _crear_comunidad(sistema, admin)
    sistema.auth.post(
        "/auth/administradores",
        json={"nombre": "Otro", "email": "otro@example.com", "password": PASSWORD},
        headers=admin,
    )
    otro = sistema.login("otro@example.com")
    assert sistema.comunidades.get(f"/comunidades/{cid}", headers=otro).status_code == 403
    r = sistema.comunidades.post(
        f"/comunidades/{cid}/viviendas", json={"piso": "1", "coeficiente": 1}, headers=otro
    )
    assert r.status_code == 403
    assert (
        sistema.comunidades.post(f"/comunidades/{cid}/invitacion", headers=otro).status_code == 403
    )
    assert sistema.comunidades.get("/comunidades", headers=otro).json() == []


def test_invitacion_registro_y_unirse(sistema, admin):
    cid = _crear_comunidad(sistema, admin)
    v1 = sistema.comunidades.post(
        f"/comunidades/{cid}/viviendas", json={"piso": "1A", "coeficiente": 50}, headers=admin
    ).json()["id"]
    v2 = sistema.comunidades.post(
        f"/comunidades/{cid}/viviendas", json={"piso": "1B", "coeficiente": 50}, headers=admin
    ).json()["id"]
    invitacion = sistema.comunidades.post(f"/comunidades/{cid}/invitacion", headers=admin).json()
    codigo = invitacion["codigo"]
    assert invitacion["enlace"].endswith(f"/invitaciones/{codigo}")

    info = sistema.comunidades.get(f"/invitaciones/{codigo}").json()
    assert info["comunidad"] == "Olmos" and len(info["viviendas_libres"]) == 2
    assert sistema.comunidades.get("/invitaciones/codigo-que-no-existe").status_code == 404

    # Registro en un paso desde el enlace
    r = sistema.comunidades.post(
        f"/invitaciones/{codigo}/registro",
        json={"vivienda_id": v1, "nombre": "Ana", "email": "ana@example.com", "password": PASSWORD},
    )
    assert r.status_code == 201, r.text
    assert r.json()["usuario"]["vivienda"]["piso"] == "1A"
    # La vivienda ya está ocupada
    r = sistema.comunidades.post(
        f"/invitaciones/{codigo}/registro",
        json={"vivienda_id": v1, "nombre": "Bea", "email": "bea@example.com", "password": PASSWORD},
    )
    assert r.status_code == 409
    # El email ya existe en el auth-service: el error 409 se propaga
    r = sistema.comunidades.post(
        f"/invitaciones/{codigo}/registro",
        json={
            "vivienda_id": v2,
            "nombre": "Ana 2",
            "email": "ana@example.com",
            "password": PASSWORD,
        },
    )
    assert r.status_code == 409

    # Usuario ya registrado que se une con el código
    sistema.auth.post(
        "/auth/registro", json={"nombre": "Bea", "email": "bea@example.com", "password": PASSWORD}
    )
    bea = sistema.login("bea@example.com")
    assert (
        sistema.comunidades.post(
            "/comunidades/unirse", json={"codigo": "x" * 10, "vivienda_id": v2}, headers=bea
        ).status_code
        == 404
    )
    assert (
        sistema.comunidades.post(
            "/comunidades/unirse", json={"codigo": codigo, "vivienda_id": v2}, headers=bea
        ).status_code
        == 201
    )
    assert (
        sistema.comunidades.post(
            "/comunidades/unirse", json={"codigo": codigo, "vivienda_id": v2}, headers=bea
        ).status_code
        == 409
    )
    assert (
        sistema.comunidades.post(
            "/comunidades/unirse", json={"codigo": codigo, "vivienda_id": v2}, headers=admin
        ).status_code
        == 403
    )

    vecinos = sistema.comunidades.get(f"/comunidades/{cid}/vecinos", headers=bea).json()
    assert {v["nombre"] for v in vecinos} == {"Ana", "Bea"}
    assert sistema.comunidades.get("/comunidades", headers=bea).json()[0]["id"] == cid

    # Al regenerar el código, el anterior deja de valer
    sistema.comunidades.post(f"/comunidades/{cid}/invitacion", headers=admin)
    assert sistema.comunidades.get(f"/invitaciones/{codigo}").status_code == 404


def test_un_vecino_ajeno_no_ve_la_comunidad(sistema, escenario):
    sistema.auth.post(
        "/auth/registro", json={"nombre": "Zoe", "email": "zoe@example.com", "password": PASSWORD}
    )
    zoe = sistema.login("zoe@example.com")
    assert (
        sistema.comunidades.get(f"/comunidades/{escenario.comunidad_id}", headers=zoe).status_code
        == 403
    )
    assert (
        sistema.comunidades.get(
            f"/comunidades/{escenario.comunidad_id}/vecinos", headers=zoe
        ).status_code
        == 403
    )


def test_nombrar_presidente_actualiza_el_rol_en_auth(sistema, escenario):
    admin = escenario.tokens["admin"]
    cid = escenario.comunidad_id
    comunidad = sistema.comunidades.get(f"/comunidades/{cid}", headers=admin).json()
    assert comunidad["presidente_id"] == escenario.ids["ana"]
    assert (
        sistema.auth.get("/auth/me", headers=escenario.tokens["ana"]).json()["rol"] == "presidente"
    )

    # Se nombra a Bruno: Ana vuelve a ser vecina en los dos servicios
    r = sistema.comunidades.put(
        f"/comunidades/{cid}/presidente", json={"usuario_id": escenario.ids["bruno"]}, headers=admin
    )
    assert r.status_code == 200 and r.json()["rol"] == "presidente"
    assert sistema.auth.get("/auth/me", headers=escenario.tokens["ana"]).json()["rol"] == "vecino"
    assert (
        sistema.auth.get("/auth/me", headers=escenario.tokens["bruno"]).json()["rol"]
        == "presidente"
    )
    roles = {
        v["nombre"]: v["rol"]
        for v in sistema.comunidades.get(f"/comunidades/{cid}/vecinos", headers=admin).json()
    }
    assert roles == {"Ana": "vecino", "Bruno": "presidente", "Carla": "vecino"}

    # Errores: no es vecino de la comunidad, o quien lo pide no es el administrador
    assert (
        sistema.comunidades.put(
            f"/comunidades/{cid}/presidente", json={"usuario_id": 999}, headers=admin
        ).status_code
        == 404
    )
    assert (
        sistema.comunidades.put(
            f"/comunidades/{cid}/presidente",
            json={"usuario_id": escenario.ids["ana"]},
            headers=escenario.tokens["bruno"],
        ).status_code
        == 403
    )


def test_si_auth_no_responde_se_devuelve_503(sistema, escenario):
    import httpx

    import comunidades_service.main as comunidades_main
    from common.cliente_http import ClienteServicio

    def caido(request):
        raise httpx.ConnectError("sin conexión", request=request)

    comunidades_main.servicio._auth = ClienteServicio(
        "auth-service", "http://auth", http=httpx.Client(transport=httpx.MockTransport(caido))
    )
    r = sistema.comunidades.put(
        f"/comunidades/{escenario.comunidad_id}/presidente",
        json={"usuario_id": escenario.ids["bruno"]},
        headers=escenario.tokens["admin"],
    )
    assert r.status_code == 503
    # No ha cambiado nada: Ana sigue siendo la presidenta
    comunidad = sistema.comunidades.get(
        f"/comunidades/{escenario.comunidad_id}", headers=escenario.tokens["admin"]
    ).json()
    assert comunidad["presidente_id"] == escenario.ids["ana"]
