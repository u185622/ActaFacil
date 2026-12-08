"""Demo por consola de las clases del dominio, sin API (como la práctica 1).

Ejecutar desde la carpeta del repositorio:  python demo_consola.py
"""

from datetime import datetime, timedelta

from common.hashing import hashear_password
from models import Administrador, SentidoVoto, TipoJunta, Vecino, Vivienda


def main() -> None:
    """Simula una junta completa: comunidad, vecinos, votaciones y acta."""
    admin = Administrador(1, "Marta Gil", "marta@fincas.example.com", num_colegiado="MAD-1234")
    comunidad = admin.crear_comunidad(1, "Residencial Los Olmos", "Calle Mayor 10, Madrid")

    vecinos = {}
    datos = [
        (1, "1ºA", 35.0, 10, "Ana López"),
        (2, "1ºB", 25.0, 11, "Bruno Díaz"),
        (3, "2ºA", 25.0, 12, "Carla Ruiz"),
        (4, "2ºB", 15.0, 13, "David Sanz"),
    ]
    for vivienda_id, piso, coeficiente, usuario_id, nombre in datos:
        vivienda = Vivienda(vivienda_id, piso, coeficiente)
        comunidad.añadir_vivienda(vivienda)
        email = nombre.split()[0].lower() + "@example.com"
        vecino = Vecino(usuario_id, nombre, email, hashear_password("clave-segura"))
        vivienda.añadir_vecino(vecino)
        vecinos[nombre.split()[0]] = vecino

    print("--- Comunidad ---")
    print(comunidad)
    print(f"Código de invitación: {admin.invitar_vecinos(comunidad)}")
    for vivienda in comunidad.viviendas:
        print(f"  {vivienda} -> {', '.join(v.nombre for v in vivienda.vecinos)}")

    presidenta = comunidad.nombrar_presidente(vecinos["Ana"].id)
    print(f"\nPresidenta: {presidenta}")

    junta = presidenta.convocar_junta(
        1, datetime.now() + timedelta(days=7), TipoJunta.ORDINARIA, "Portal del edificio"
    )
    cuentas = junta.añadir_punto(1, "Aprobación de cuentas 2026")
    ascensor = junta.añadir_punto(2, "Cambio del ascensor", "Presupuesto de 30.000 euros")
    print(f"\n--- Convocatoria ---\n{junta}")

    bruno, carla, david = vecinos["Bruno"], vecinos["Carla"], vecinos["David"]
    for vecino in (presidenta, bruno, carla):
        presidenta.registrar_asistencia(junta, vecino)
    junta.delegar_voto(david, bruno)  # David no va y delega en Bruno
    print(f"Asistentes: {', '.join(v.nombre for v in junta.asistentes)}")
    print(f"Representados: {', '.join(v.nombre for v in junta.representados())}")

    ids = iter(range(1, 100))
    junta.votar(presidenta, cuentas.id, SentidoVoto.A_FAVOR, next(ids))
    junta.votar(bruno, cuentas.id, SentidoVoto.A_FAVOR, next(ids))
    junta.votar(carla, cuentas.id, SentidoVoto.ABSTENCION, next(ids))
    junta.votar(bruno, cuentas.id, SentidoVoto.A_FAVOR, next(ids), en_nombre_de=david)

    junta.votar(presidenta, ascensor.id, SentidoVoto.A_FAVOR, next(ids))
    junta.votar(bruno, ascensor.id, SentidoVoto.EN_CONTRA, next(ids))
    junta.votar(carla, ascensor.id, SentidoVoto.EN_CONTRA, next(ids))
    junta.votar(bruno, ascensor.id, SentidoVoto.EN_CONTRA, next(ids), en_nombre_de=david)

    try:
        junta.votar(carla, ascensor.id, SentidoVoto.A_FAVOR, next(ids))
    except Exception as error:  # Se muestra que no se puede votar dos veces
        print(f"\nIntento de voto repetido rechazado: {error}")

    acta = presidenta.generar_acta(junta, 1)
    print(f"\n--- Acta ---\n{acta.contenido}")
    print(f"\nEl PDF del acta ocupa {len(acta.exportar_pdf())} bytes.")
    print(f"Actas que puede consultar {carla.nombre}: {len(carla.consultar_actas())}")


if __name__ == "__main__":
    main()
