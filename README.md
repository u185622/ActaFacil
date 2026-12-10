# ActaFácil

Plataforma para gestionar las juntas y las actas de las comunidades de propietarios.
Proyecto de la asignatura **Arquitectura del Software** (Universidad Intercontinental de la Empresa).

Equipo: Marcos Laso García (responsable), Andrés Domínguez García, Pedro Enrique Escarda Marescot,
Unai Lama Pérez y Jaime Calviño Rodríguez.

## ¿De qué va esto?

En España cada comunidad de propietarios tiene que celebrar al menos una junta al año y dejar
constancia en un **acta** (Ley 49/1960 de Propiedad Horizontal, art. 19). Hoy casi todo se hace
a mano: se apuntan los votos en papel, se ponderan con el coeficiente de cada vivienda y después
se pasa el acta a limpio. ActaFácil lo automatiza:

1. El **administrador de fincas** crea la comunidad, da de alta las viviendas con su coeficiente
   y genera un enlace de invitación para los vecinos.
2. El **presidente** convoca la junta con su orden del día y el sistema avisa a los vecinos.
3. Durante la junta el presidente pasa lista y cada **vecino** vota desde su usuario (también se
   puede delegar el voto).
4. Al cerrar, el sistema calcula los resultados ponderados y genera el **acta en PDF**.

## Arquitectura

La solución está dividida en tres microservicios REST hechos con **FastAPI**. Cada uno tiene una
única responsabilidad, guarda sus propios datos y habla con los demás por HTTP con JSON.

Además hay un cuarto servicio, **web** (:8080), con una interfaz web básica en HTML y
JavaScript. No tiene lógica ni datos: solo entrega la página, y es el navegador el que llama a las
tres APIs con el token del usuario.

```
                     ┌──────────────────────┐
  cliente ──login──► │ auth-service  :8001  │  usuarios, contraseñas (hash), JWT y roles
     │               └──────────▲───────────┘
     │                          │ registro / cambio de rol
     │               ┌──────────┴───────────┐
     ├─────────────► │ comunidades  :8002   │  comunidades, viviendas, vecinos, invitaciones
     │               └──────────▲───────────┘
     │                          │ comunidad + vecinos (censo de la junta)
     │               ┌──────────┴───────────┐
     └─────────────► │ juntas-actas :8003   │  juntas, asistencia, votos, actas en PDF
                     └──────────────────────┘
```

Todas las peticiones llevan el token JWT en la cabecera `Authorization: Bearer <token>`. Los tres
servicios comparten el secreto `JWT_SECRET`, así que cada uno verifica el token por su cuenta
(sin estado de sesión). Cuando un servicio llama a otro reenvía el token del usuario, de modo que
los permisos se comprueban siempre en el servicio dueño de los datos.

## Cómo está organizado

```
models/                 Clases del dominio (diagrama de clases de la Entrega 1), Python puro
  usuario.py            Usuario (abstracta), Administrador, Vecino, Presidente
  comunidad.py          Comunidad, Vivienda
  junta.py              Junta, PuntoOrdenDia, Voto
  acta.py               Acta (con exportar_pdf)
  enums.py              TipoJunta, SentidoVoto, Rol
  errores.py            Excepciones del dominio
common/                 Código compartido: JWT, hash de contraseñas, configuración, errores HTTP,
                        persistencia en disco
auth_service/           service.py (AuthService), schemas.py, main.py (API)
comunidades_service/    service.py (ComunidadService), schemas.py, main.py (API)
juntas_service/         service.py (JuntaService, ActaService), email_service.py, schemas.py, main.py
web_service/            Interfaz web: main.py sirve static/ (index.html, app.js, estilos.css)
tests/                  Pruebas con pytest (dominio, cada servicio y flujo completo)
scripts/demo_api.py     Demo completa por HTTP contra los servicios en marcha
scripts/datos_demo.py   Carga un escenario fijo y limpio para presentar el producto
demo_consola.py         Demo por consola de las clases del dominio (sin API)
Dockerfile              Imagen de los microservicios
docker-compose.yml      Levanta los cuatro servicios conectados
```

Igual que en las prácticas: en `models/` están las clases, en `service.py` la lógica de negocio,
y `schemas.py` + `main.py` definen la API REST.

## Cómo ejecutarlo

### Con Docker (recomendado)

```bash
docker compose up --build
```

| Servicio            | Dirección                      |
|---------------------|--------------------------------|
| **interfaz web**    | **http://localhost:8080**      |
| auth-service        | http://localhost:8001/docs     |
| comunidades-service | http://localhost:8002/docs     |
| juntas-actas        | http://localhost:8003/docs     |

**Datos.** Cada servicio trabaja en memoria y, tras cada cambio, guarda una copia en su propio
volumen de Docker (`datos-auth`, `datos-comunidades`, `datos-juntas`). Al arrancar la vuelve a
cargar, así que lo que se crea no se pierde al reiniciar los contenedores ni el ordenador.
Para empezar de cero: `docker compose down -v`. Sin Docker se activa con la variable `DATA_DIR`
(si no se define, los datos solo viven en memoria).

Al arrancar se crea un administrador de fincas: `admin@actafacil.es` / `admin1234`. Se puede
cambiar (y también el secreto JWT) copiando `.env.example` a `.env`.

### Sin Docker

Con Python 3.12 o superior:

```bash
python -m venv .venv
.venv\Scripts\activate          # en Linux/Mac: source .venv/bin/activate
pip install -r requirements-dev.txt

uvicorn auth_service.main:app --port 8001
uvicorn comunidades_service.main:app --port 8002
uvicorn juntas_service.main:app --port 8003
uvicorn web_service.main:app --port 8080
```

(cada `uvicorn` en una terminal distinta, desde la carpeta del repositorio).

### Interfaz web

En http://localhost:8080 cada usuario ve lo que le corresponde según su rol:

- **Administrador**: crea comunidades y viviendas, genera el enlace de invitación y nombra presidente.
- **Vecino**: se registra desde el enlace, delega su voto si no va a ir y vota con botones.
- **Presidente**: convoca la junta, pasa lista y la cierra generando el acta.
- Todos pueden ver el acta y descargarla en PDF.

La sesión se guarda por pestaña, así que en una demo se puede abrir una pestaña por usuario.

### Demo y pruebas

```bash
python scripts/demo_api.py   # con los servicios en marcha: recorre todo el flujo y guarda el acta en PDF
python demo_consola.py       # solo las clases del dominio, sin API
python -m pytest             # 47 pruebas
```

### Datos para presentar el producto

`scripts/datos_demo.py` deja siempre el mismo escenario, con nombres y correos presentables
(sin el sufijo aleatorio de `demo_api.py`). Hay que lanzarlo con los datos vacíos:

```bash
docker compose down -v           # borra los datos anteriores
docker compose up -d --build
python scripts/datos_demo.py
```

| Usuario | Email | Contraseña |
|---|---|---|
| Administrador | admin@actafacil.es | admin1234 |
| Presidenta (Ana García) | ana@example.com | demo1234 |
| Vecinos | bruno@, carla@, david@, elena@, fernando@example.com | demo1234 |

Escenario: *Residencial Los Olmos* (Vigo) con 6 vecinos, una junta ordinaria cerrada con su acta
y una extraordinaria abierta lista para votar en directo (Ana, Bruno y Carla presentes; David ha
delegado en Bruno; Elena y Fernando se pueden añadir al pasar lista). Además, *Edificio Atlántico*
con sus viviendas y sin vecinos. La sesión caduca a los 60 minutos; para una presentación larga se
puede arrancar con `JWT_EXPIRE_MINUTES=240 docker compose up -d`.

## Endpoints principales

| Servicio     | Método y ruta                                   | Quién                | RF     |
|--------------|-------------------------------------------------|----------------------|--------|
| auth         | `POST /auth/login`                              | cualquiera           | RF-01  |
| auth         | `POST /auth/registro`                           | público              |        |
| auth         | `GET /auth/me`                                  | con token            |        |
| auth         | `PUT /auth/usuarios/{id}/rol`                   | administrador        |        |
| comunidades  | `POST /comunidades`                             | administrador        | RF-02  |
| comunidades  | `POST /comunidades/{id}/viviendas`              | administrador        | RF-02  |
| comunidades  | `POST /comunidades/{id}/invitacion`             | administrador        | RF-03  |
| comunidades  | `GET /invitaciones/{codigo}`                    | público (con código) | RF-03  |
| comunidades  | `POST /invitaciones/{codigo}/registro`          | público (con código) | RF-03  |
| comunidades  | `POST /comunidades/unirse`                      | vecino               | RF-03  |
| comunidades  | `PUT /comunidades/{id}/presidente`              | administrador        |        |
| comunidades  | `GET /comunidades/{id}/vecinos`                 | miembros             |        |
| juntas-actas | `POST /juntas`                                  | presidente           | RF-04, RF-05 |
| juntas-actas | `POST /juntas/{id}/asistentes`                  | presidente           | RF-06  |
| juntas-actas | `POST /juntas/{id}/delegaciones`                | vecino               | RF-07  |
| juntas-actas | `POST /juntas/{id}/puntos/{pid}/votos`          | vecino presente      | RF-07  |
| juntas-actas | `GET /juntas/{id}/puntos/{pid}/resultado`       | miembros             | RF-08  |
| juntas-actas | `POST /juntas/{id}/acta`                        | presidente           | RF-09  |
| juntas-actas | `GET /juntas/{id}/acta` y `/acta/pdf`           | miembros             | RF-10  |
| juntas-actas | `GET /actas?comunidad_id=`                      | miembros             | RF-10  |

Códigos de error: `401` sin token o token no válido, `403` sin permiso, `404` no existe,
`409` conflicto (votar dos veces, no estar presente, junta cerrada...), `422` datos mal
formados y `503` si otro microservicio no responde.

## Reglas de negocio

- La suma de coeficientes de una comunidad no puede pasar del 100 %.
- Cada vivienda tiene un único propietario registrado, que es quien vota.
- Solo vota quien está presente. Quien no asiste puede delegar en otro vecino; si al final
  asiste, la delegación se anula.
- Cada titular vota una sola vez cada punto.
- Un punto se aprueba por **doble mayoría** de los votos emitidos: más propietarios a favor que en
  contra y más coeficiente a favor que en contra. Las abstenciones no suman a ninguno de los dos.
- Al convocar la junta se guarda el censo (vecinos y coeficientes) de ese momento.
- Tras ser nombrado presidente hay que volver a iniciar sesión para que el token lleve el rol nuevo.

## Seguridad

- Contraseñas guardadas con hash PBKDF2-SHA256 con sal (passlib), nunca en texto plano.
- Tokens JWT firmados (HS256) con caducidad; todas las rutas salvo login, registro e invitación
  exigen token, y cada operación comprueba el rol y la pertenencia a la comunidad.
- El código de invitación es aleatorio (`secrets`) y al regenerarlo el anterior deja de valer.
- El contenedor se ejecuta con un usuario sin privilegios y la configuración sensible va en
  variables de entorno.

## Limitaciones conocidas

- Los datos se guardan en un fichero por servicio (ver *Datos* arriba), no en una base de
  datos. Para este volumen basta; el siguiente paso sería una base de datos por microservicio.
- El envío de emails está simulado (se registra en el log).
