"""Pruebas unitarias de las clases del dominio (sin API ni red)."""

from datetime import datetime, timedelta

import pytest

from common.hashing import hashear_password
from models import (
    Administrador,
    Comunidad,
    ConflictoError,
    DatosInvalidosError,
    NoEncontradoError,
    PermisoDenegadoError,
    Presidente,
    Rol,
    SentidoVoto,
    TipoJunta,
    Usuario,
    Vecino,
    Vivienda,
)


@pytest.fixture
def comunidad() -> Comunidad:
    """Comunidad con tres viviendas (50/30/20 %), un vecino en cada una y presidenta."""
    admin = Administrador(1, "Admin", "admin@example.com")
    c = admin.crear_comunidad(1, "Olmos", "Calle Mayor 1")
    for id_, piso, coef, nombre in [
        (1, "1A", 50, "Ana"),
        (2, "1B", 30, "Bruno"),
        (3, "2A", 20, "Carla"),
    ]:
        v = Vivienda(id_, piso, coef)
        c.añadir_vivienda(v)
        v.añadir_vecino(Vecino(10 + id_, nombre, f"{nombre.lower()}@example.com"))
    c.nombrar_presidente(11)
    return c


def test_usuario_es_abstracto():
    with pytest.raises(TypeError):
        Usuario(1, "x", "x@example.com")  # type: ignore[abstract]


def test_password_se_guarda_cifrada_y_se_verifica():
    vecino = Vecino(1, "Ana", "ANA@Example.com", hashear_password("secreto123"))
    assert vecino.email == "ana@example.com"
    assert vecino.verificar_password("secreto123")
    assert not vecino.verificar_password("otra")
    assert "secreto123" not in str(vecino.to_dict())
    assert "password" not in str(vecino.to_dict())


def test_herencia_y_roles():
    presidente = Presidente(1, "P", "p@example.com")
    assert isinstance(presidente, Vecino) and isinstance(presidente, Usuario)
    assert presidente.rol == Rol.PRESIDENTE
    assert Administrador(2, "A", "a@example.com").rol == Rol.ADMINISTRADOR
    assert Vecino(3, "V", "v@example.com").rol == Rol.VECINO


def test_presidente_conserva_password_al_cambiar_de_rol():
    vecino = Vecino(1, "Ana", "ana@example.com", hashear_password("secreto123"))
    presidente = Presidente.desde_vecino(vecino)
    assert presidente.verificar_password("secreto123")
    assert presidente.a_vecino().verificar_password("secreto123")


def test_vivienda_valida_coeficiente_y_piso():
    with pytest.raises(DatosInvalidosError):
        Vivienda(1, "1A", 0)
    with pytest.raises(DatosInvalidosError):
        Vivienda(1, "1A", 100.5)
    with pytest.raises(DatosInvalidosError):
        Vivienda(1, "  ", 10)


def test_comunidad_no_supera_el_100_por_cien_ni_repite_piso(comunidad: Comunidad):
    with pytest.raises(DatosInvalidosError):
        comunidad.añadir_vivienda(Vivienda(9, "3A", 0.5))
    otra = Comunidad(2, "Otra", "Calle Sol 2", 1)
    otra.añadir_vivienda(Vivienda(1, "1A", 10))
    with pytest.raises(ConflictoError):
        otra.añadir_vivienda(Vivienda(2, "1a", 10))  # mismo piso aunque cambien mayúsculas


def test_solo_el_administrador_de_la_comunidad_invita(comunidad: Comunidad):
    propio = Administrador(1, "Admin", "admin@example.com")
    ajeno = Administrador(2, "Otro", "otro@example.com")
    codigo = propio.invitar_vecinos(comunidad)
    assert len(codigo) >= 16 and comunidad.codigo_invitacion == codigo
    assert propio.invitar_vecinos(comunidad) != codigo  # el código anterior deja de valer
    with pytest.raises(PermisoDenegadoError):
        ajeno.invitar_vecinos(comunidad)


def test_nombrar_presidente_cesa_al_anterior(comunidad: Comunidad):
    assert comunidad.presidente.id == 11
    nuevo = comunidad.nombrar_presidente(12)
    assert comunidad.presidente is nuevo
    assert type(comunidad.buscar_vecino(11)) is Vecino
    assert len(comunidad.obtener_vecinos()) == 3


def test_flujo_completo_de_una_junta(comunidad: Comunidad):
    presidenta = comunidad.presidente
    bruno, carla = comunidad.buscar_vecino(12), comunidad.buscar_vecino(13)
    junta = presidenta.convocar_junta(
        1, datetime.now() + timedelta(days=1), TipoJunta.ORDINARIA, "Portal"
    )
    punto = junta.añadir_punto(1, "Pintar fachada")

    presidenta.registrar_asistencia(junta, presidenta)
    presidenta.registrar_asistencia(junta, bruno)
    junta.delegar_voto(carla, bruno)

    junta.votar(presidenta, 1, SentidoVoto.A_FAVOR, 1)
    junta.votar(bruno, 1, SentidoVoto.EN_CONTRA, 2)
    junta.votar(bruno, 1, SentidoVoto.EN_CONTRA, 3, en_nombre_de=carla)

    resultado = punto.calcular_resultado()
    assert resultado["a_favor"] == {"votos": 1, "coeficiente": 50.0}
    assert resultado["en_contra"] == {"votos": 2, "coeficiente": 50.0}
    assert resultado["votos_emitidos"] == 3
    assert resultado["aprobado"] is False  # doble mayoría: ni en personas ni en coeficiente

    acta = presidenta.generar_acta(junta, 1)
    assert not junta.abierta and junta.acta is acta
    assert "Pintar fachada: NO APROBADO" in acta.contenido
    assert "Carla (20.00 %), representado por Bruno" in acta.contenido
    assert acta.exportar_pdf().startswith(b"%PDF")
    assert bruno.consultar_actas() == [acta]


def test_reglas_de_votacion(comunidad: Comunidad):
    presidenta = comunidad.presidente
    bruno, carla = comunidad.buscar_vecino(12), comunidad.buscar_vecino(13)
    junta = presidenta.convocar_junta(1, datetime.now(), TipoJunta.EXTRAORDINARIA)
    junta.añadir_punto(1, "Punto")

    with pytest.raises(ConflictoError):  # no está presente
        junta.votar(bruno, 1, SentidoVoto.A_FAVOR, 1)
    presidenta.registrar_asistencia(junta, bruno)
    with pytest.raises(ConflictoError):  # asistencia duplicada
        presidenta.registrar_asistencia(junta, bruno)
    with pytest.raises(PermisoDenegadoError):  # carla no le ha delegado
        junta.votar(bruno, 1, SentidoVoto.A_FAVOR, 1, en_nombre_de=carla)
    with pytest.raises(NoEncontradoError):  # punto inexistente
        junta.votar(bruno, 99, SentidoVoto.A_FAVOR, 1)

    junta.votar(bruno, 1, SentidoVoto.A_FAVOR, 1)
    with pytest.raises(ConflictoError):  # ya votó
        junta.votar(bruno, 1, SentidoVoto.EN_CONTRA, 2)

    with pytest.raises(ConflictoError):  # delegar estando presente
        junta.delegar_voto(bruno, carla)
    with pytest.raises(DatosInvalidosError):
        junta.delegar_voto(carla, carla)

    junta.cerrar()
    with pytest.raises(ConflictoError):
        junta.votar(bruno, 1, SentidoVoto.A_FAVOR, 3)
    with pytest.raises(ConflictoError):
        junta.cerrar()


def test_asistir_anula_la_delegacion(comunidad: Comunidad):
    presidenta = comunidad.presidente
    bruno, carla = comunidad.buscar_vecino(12), comunidad.buscar_vecino(13)
    junta = presidenta.convocar_junta(1, datetime.now(), TipoJunta.ORDINARIA)
    junta.añadir_punto(1, "Punto")
    junta.delegar_voto(carla, bruno)
    presidenta.registrar_asistencia(junta, carla)
    assert junta.delegado_de(carla) is None
    assert junta.representados() == []


def test_solo_el_presidente_convoca(comunidad: Comunidad):
    bruno = comunidad.buscar_vecino(12)
    falso = Presidente.desde_vecino(bruno)  # se cree presidente pero la comunidad no lo dice
    with pytest.raises(PermisoDenegadoError):
        falso.convocar_junta(1, datetime.now(), TipoJunta.ORDINARIA)
    sin_comunidad = Presidente(99, "X", "x@example.com")
    with pytest.raises(PermisoDenegadoError):
        sin_comunidad.convocar_junta(1, datetime.now(), TipoJunta.ORDINARIA)


def test_el_presidente_no_gestiona_juntas_de_otra_comunidad(comunidad: Comunidad):
    otra = Comunidad(2, "Otra", "x", 1)
    vivienda = Vivienda(9, "1A", 10)
    otra.añadir_vivienda(vivienda)
    vivienda.añadir_vecino(Vecino(50, "Eva", "eva@example.com"))
    otra.nombrar_presidente(50)
    junta_ajena = otra.presidente.convocar_junta(1, datetime.now(), TipoJunta.ORDINARIA)
    with pytest.raises(PermisoDenegadoError):
        comunidad.presidente.generar_acta(junta_ajena, 1)


def test_acta_solo_una_vez_y_con_junta_cerrada(comunidad: Comunidad):
    presidenta = comunidad.presidente
    junta = presidenta.convocar_junta(1, datetime.now(), TipoJunta.ORDINARIA)
    with pytest.raises(ConflictoError):
        junta.generar_acta(1)  # sigue abierta
    presidenta.generar_acta(junta, 1)
    with pytest.raises(ConflictoError):
        presidenta.generar_acta(junta, 2)
