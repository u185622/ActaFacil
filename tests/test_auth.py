"""Pruebas del auth-service y de la seguridad JWT."""

from datetime import UTC, datetime, timedelta

import jwt

from common import config
from tests.conftest import ADMIN, PASSWORD


def test_health(sistema):
    assert sistema.auth.get("/health").json()["status"] == "ok"


def test_registro_login_y_me(sistema):
    r = sistema.auth.post(
        "/auth/registro",
        json={"nombre": "Lucía", "email": "Lucia@Example.com", "password": PASSWORD},
    )
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["usuario"]["rol"] == "vecino"
    assert cuerpo["usuario"]["email"] == "lucia@example.com"
    assert "password" not in str(cuerpo["usuario"])

    cabecera = sistema.login("lucia@example.com")
    me = sistema.auth.get("/auth/me", headers=cabecera).json()
    assert me["nombre"] == "Lucía"
    claims = jwt.decode(cabecera["Authorization"][7:], config.JWT_SECRET, algorithms=["HS256"])
    assert claims["rol"] == "vecino" and claims["sub"] == str(me["id"])


def test_registro_rechaza_email_repetido_y_datos_invalidos(sistema):
    datos = {"nombre": "Lucía", "email": "lucia@example.com", "password": PASSWORD}
    assert sistema.auth.post("/auth/registro", json=datos).status_code == 201
    assert sistema.auth.post("/auth/registro", json=datos).status_code == 409
    corto = {**datos, "email": "otra@example.com", "password": "123"}
    assert sistema.auth.post("/auth/registro", json=corto).status_code == 422
    mal_email = {**datos, "email": "no-es-un-email"}
    assert sistema.auth.post("/auth/registro", json=mal_email).status_code == 422


def test_login_incorrecto_da_401(sistema):
    r = sistema.auth.post("/auth/login", data={"username": ADMIN["email"], "password": "mal"})
    assert r.status_code == 401
    r = sistema.auth.post("/auth/login", data={"username": "nadie@example.com", "password": "x"})
    assert r.status_code == 401


def test_rutas_protegidas_sin_token_o_con_token_falso(sistema):
    assert sistema.auth.get("/auth/me").status_code == 401
    falso = {"Authorization": "Bearer esto.no.vale"}
    assert sistema.auth.get("/auth/me", headers=falso).status_code == 401
    # Token firmado con otro secreto
    ajeno = jwt.encode(
        {
            "sub": "1",
            "nombre": "x",
            "email": "x@example.com",
            "rol": "administrador",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(hours=1),
        },
        "otro-secreto-de-al-menos-32-caracteres!!",
        algorithm="HS256",
    )
    assert (
        sistema.auth.get("/auth/me", headers={"Authorization": f"Bearer {ajeno}"}).status_code
        == 401
    )


def test_token_caducado_da_401(sistema):
    antes = datetime.now(UTC) - timedelta(hours=2)
    caducado = jwt.encode(
        {
            "sub": "1",
            "nombre": "x",
            "email": "x@example.com",
            "rol": "administrador",
            "iat": antes,
            "exp": antes + timedelta(minutes=1),
        },
        config.JWT_SECRET,
        algorithm="HS256",
    )
    r = sistema.auth.get("/auth/me", headers={"Authorization": f"Bearer {caducado}"})
    assert r.status_code == 401
    assert "caducado" in r.json()["detail"]


def test_solo_admin_lista_usuarios_y_crea_admins(sistema, admin):
    sistema.auth.post(
        "/auth/registro",
        json={"nombre": "Lucía", "email": "lucia@example.com", "password": PASSWORD},
    )
    vecino = sistema.login("lucia@example.com")
    assert sistema.auth.get("/auth/usuarios", headers=vecino).status_code == 403
    assert len(sistema.auth.get("/auth/usuarios", headers=admin).json()) == 2

    nuevo = {
        "nombre": "Admin 2",
        "email": "admin2@example.com",
        "password": PASSWORD,
        "num_colegiado": "MAD-2",
    }
    assert sistema.auth.post("/auth/administradores", json=nuevo, headers=vecino).status_code == 403
    r = sistema.auth.post("/auth/administradores", json=nuevo, headers=admin)
    assert r.status_code == 201 and r.json()["rol"] == "administrador"


def test_ver_usuario_solo_uno_mismo_o_admin(sistema, admin):
    a = sistema.auth.post(
        "/auth/registro", json={"nombre": "Ana", "email": "ana@example.com", "password": PASSWORD}
    ).json()["usuario"]
    b = sistema.auth.post(
        "/auth/registro", json={"nombre": "Bea", "email": "bea@example.com", "password": PASSWORD}
    ).json()["usuario"]
    cabecera_a = sistema.login("ana@example.com")
    assert sistema.auth.get(f"/auth/usuarios/{a['id']}", headers=cabecera_a).status_code == 200
    assert sistema.auth.get(f"/auth/usuarios/{b['id']}", headers=cabecera_a).status_code == 403
    assert sistema.auth.get(f"/auth/usuarios/{b['id']}", headers=admin).status_code == 200
    assert sistema.auth.get("/auth/usuarios/999", headers=admin).status_code == 404


def test_cambio_de_rol(sistema, admin):
    usuario = sistema.auth.post(
        "/auth/registro", json={"nombre": "Ana", "email": "ana@example.com", "password": PASSWORD}
    ).json()["usuario"]
    ruta = f"/auth/usuarios/{usuario['id']}/rol"
    r = sistema.auth.put(ruta, json={"rol": "presidente"}, headers=admin)
    assert r.status_code == 200 and r.json()["rol"] == "presidente"
    # La contraseña sigue funcionando y el nuevo token trae el rol nuevo
    cabecera = sistema.login("ana@example.com")
    assert sistema.auth.get("/auth/verificar", headers=cabecera).json()["rol"] == "presidente"
    assert sistema.auth.put(ruta, json={"rol": "administrador"}, headers=admin).status_code == 422
    assert sistema.auth.put(ruta, json={"rol": "vecino"}, headers=cabecera).status_code == 403
    admin_id = sistema.auth.get("/auth/me", headers=admin).json()["id"]
    r = sistema.auth.put(f"/auth/usuarios/{admin_id}/rol", json={"rol": "vecino"}, headers=admin)
    assert r.status_code == 400
