/*
 * Interfaz web de ActaFácil.
 *
 * Es una página de una sola pantalla en JavaScript sin librerías. No tiene
 * lógica de negocio: todo lo decide la API. La página solo llama a los tres
 * microservicios (auth, comunidades y juntas) con el token JWT del usuario y
 * pinta lo que devuelven. La sesión se guarda en sessionStorage, así que cada
 * pestaña del navegador puede tener un usuario distinto (útil para la demo).
 */
"use strict";

const CFG = window.ACTAFACIL_CONFIG;
const app = document.getElementById("app");
let sesion = JSON.parse(sessionStorage.getItem("actafacil_sesion") || "null");

// ----------------------------------------------------------------------------
// Utilidades
// ----------------------------------------------------------------------------

/** Crea un elemento del DOM. El texto se añade siempre como texto (nunca HTML). */
function h(etiqueta, atributos = {}, ...hijos) {
  const el = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos || {})) {
    if (valor === undefined || valor === null || valor === false) continue;
    if (clave.startsWith("on")) el.addEventListener(clave.slice(2), valor);
    else if (clave === "class") el.className = valor;
    else if (valor === true) el.setAttribute(clave, "");
    else el.setAttribute(clave, valor);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === undefined || hijo === null || hijo === false) continue;
    el.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return el;
}

function avisar(texto, esError = false) {
  const aviso = document.getElementById("aviso");
  aviso.textContent = texto;
  aviso.className = "aviso" + (esError ? " error" : "");
  clearTimeout(avisar.temporizador);
  avisar.temporizador = setTimeout(() => aviso.classList.add("oculto"), esError ? 7000 : 3500);
}

function formatoFecha(iso) {
  const f = new Date(iso);
  return f.toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "short" });
}

// Iconos de línea (24x24) dibujados con un único path
const ICONOS = {
  calendario: "M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z",
  voto: "M9 11l3 3 8-8M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9",
  documento: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h5",
  escudo: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
  descarga: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3",
  si: "M20 6L9 17l-5-5",
  mas: "M12 5v14M5 12h14",
  flecha: "M9 18l6-6-6-6",
  edificio: "M4 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16M16 9h2a2 2 0 0 1 2 2v10M2 21h20M8 7h4M8 11h4M8 15h4",
  casa: "M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z",
  personas: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75",
  enlace: "M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71",
  no: "M18 6L6 18M6 6l12 12",
  neutro: "M5 12h14",
  imprimir: "M6 9V2h12v7M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M6 14h12v8H6z",
};

function icono(nombre) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icono");
  svg.setAttribute("aria-hidden", "true");
  const trazo = document.createElementNS(ns, "path");
  trazo.setAttribute("d", ICONOS[nombre]);
  svg.append(trazo);
  return svg;
}

const ETIQUETAS_SENTIDO ={ a_favor: "A favor", en_contra: "En contra", abstencion: "Abstención" };

/** Llama a una API. Lanza un Error con el mensaje que devuelva el servicio. */
async function api(servicio, ruta, { metodo = "GET", cuerpo, formulario, binario } = {}) {
  const cabeceras = {};
  if (sesion) cabeceras.Authorization = "Bearer " + sesion.token;
  let body;
  if (formulario) {
    body = new URLSearchParams(formulario);
  } else if (cuerpo !== undefined) {
    cabeceras["Content-Type"] = "application/json";
    body = JSON.stringify(cuerpo);
  }
  let respuesta;
  try {
    respuesta = await fetch(CFG[servicio] + ruta, { method: metodo, headers: cabeceras, body });
  } catch (e) {
    throw new Error(`No se puede conectar con ${servicio}. ¿Están los servicios en marcha?`);
  }
  if (respuesta.status === 401 && sesion) {
    cerrarSesion();
    throw new Error("Tu sesión ha caducado. Vuelve a iniciar sesión.");
  }
  if (!respuesta.ok) {
    let detalle;
    try { detalle = (await respuesta.json()).detail; } catch (e) { /* sin cuerpo JSON */ }
    if (Array.isArray(detalle)) {
      detalle = detalle.map((d) => String(d.msg).replace(/^Value error, /, "")).join(". ");
    }
    throw new Error(detalle || `Error ${respuesta.status}`);
  }
  if (binario) return respuesta.blob();
  return respuesta.status === 204 ? null : respuesta.json();
}

/** Ejecuta una acción mostrando el error si falla. Devuelve true si fue bien. */
async function intentar(accion, mensajeOk) {
  try {
    await accion();
    if (mensajeOk) avisar(mensajeOk);
    return true;
  } catch (e) {
    avisar(e.message, true);
    return false;
  }
}

function datosFormulario(evento) {
  evento.preventDefault();
  return Object.fromEntries(new FormData(evento.target).entries());
}

// ----------------------------------------------------------------------------
// Sesión
// ----------------------------------------------------------------------------

async function iniciarSesion(email, password) {
  const datos = await api("auth", "/auth/login", { metodo: "POST", formulario: { username: email, password } });
  await guardarSesion(datos.access_token);
}

async function guardarSesion(token) {
  sesion = { token };
  const yo = await api("auth", "/auth/me");
  sesion = { token, id: yo.id, nombre: yo.nombre, email: yo.email, rol: yo.rol };
  sessionStorage.setItem("actafacil_sesion", JSON.stringify(sesion));
}

function cerrarSesion() {
  sesion = null;
  sessionStorage.removeItem("actafacil_sesion");
  pintarCabecera();
  vistaAcceso();
}

function pintarCabecera() {
  const zona = document.getElementById("usuario");
  zona.replaceChildren();
  if (!sesion) return;
  document.body.classList.remove("sin-sesion");
  zona.append(
    h("span", {}, sesion.nombre),
    h("span", { class: "rol" }, sesion.rol),
    h("button", { class: "secundario pequeno", onclick: cerrarSesion }, "Cerrar sesión"),
  );
}

function migas(...pasos) {
  const nav = h("div", { class: "migas" });
  pasos.forEach(([texto, accion], i) => {
    if (i > 0) nav.append(" / ");
    nav.append(accion ? h("a", { onclick: accion }, texto) : h("span", {}, texto));
  });
  return nav;
}

// ----------------------------------------------------------------------------
// Acceso: login y registro con invitación
// ----------------------------------------------------------------------------

function vistaAcceso(codigoInicial = "") {
  detenerRefresco();
  document.body.classList.add("sin-sesion");

  const login = h("form", {
    class: "formulario-acceso",
    onsubmit: async (e) => {
      const d = datosFormulario(e);
      const boton = e.target.querySelector("button[type=submit]");
      boton.disabled = true;
      boton.textContent = "Entrando…";
      if (await intentar(() => iniciarSesion(d.email, d.password))) arrancar();
      else { boton.disabled = false; boton.textContent = "Entrar"; }
    },
  },
    h("label", {}, "Email",
      h("input", { name: "email", type: "email", required: true, autocomplete: "username", placeholder: "tu@email.com" })),
    h("label", {}, "Contraseña",
      h("input", { name: "password", type: "password", required: true, autocomplete: "current-password", placeholder: "••••••••" })),
    h("button", { type: "submit", class: "ancho" }, "Entrar"),
  );

  const zonaRegistro = h("div", { class: "zona-registro" });
  const invitacion = h("div", {},
    h("form", {
      class: "formulario-acceso",
      onsubmit: async (e) => {
        const d = datosFormulario(e);
        await mostrarRegistro(zonaRegistro, d.codigo.trim());
      },
    },
      h("p", { class: "ayuda" }, "Pega el código que te ha enviado el administrador de tu comunidad para darte de alta."),
      h("label", {}, "Código de invitación",
        h("input", { name: "codigo", required: true, value: codigoInicial, placeholder: "Ej.: 7f3k9q2m", autocomplete: "off" })),
      h("button", { type: "submit", class: "secundario ancho" }, "Buscar mi comunidad"),
    ),
    zonaRegistro,
  );

  // Pestañas: entrar / tengo una invitación
  const contenido = h("div", { class: "panel-contenido" });
  const pestanas = [
    ["Iniciar sesión", login],
    ["Tengo una invitación", invitacion],
  ].map(([texto, panel]) => {
    const boton = h("button", {
      type: "button", class: "pestana", role: "tab",
      onclick: () => {
        pestanas.forEach((p) => p.classList.toggle("activa", p === boton));
        contenido.replaceChildren(panel);
      },
    }, texto);
    return boton;
  });
  const inicial = codigoInicial ? 1 : 0;
  pestanas[inicial].classList.add("activa");
  contenido.append([login, invitacion][inicial]);

  const ventaja = (ic, titulo, texto) => h("li", {},
    h("span", { class: "ventaja-icono" }, icono(ic)),
    h("div", {}, h("strong", {}, titulo), h("span", {}, texto)),
  );

  // Pequeña muestra visual del producto en la portada
  const muestra = h("div", { class: "hero-muestra", "aria-hidden": "true" },
    h("div", { class: "muestra-cab" },
      h("span", {}, "Punto 2 · Cambio del ascensor"),
      h("span", { class: "veredicto no" }, "No aprobado"),
    ),
    h("div", { class: "barra-apilada" },
      h("span", { class: "seg a_favor", style: "width:35%" }),
      h("span", { class: "seg en_contra", style: "width:65%" }),
    ),
    h("div", { class: "muestra-leyenda" },
      h("span", {}, h("i", { class: "punto-color a_favor" }), "A favor 35 %"),
      h("span", {}, h("i", { class: "punto-color en_contra" }), "En contra 65 %"),
    ),
  );

  app.replaceChildren(
    h("div", { class: "acceso" },
      h("section", { class: "hero" },
        h("div", { class: "marca-hero" }, h("span", { class: "logo" }, "AF"), h("span", { class: "nombre" }, "ActaFácil")),
        h("h1", {}, "Las juntas de tu comunidad, ", h("em", {}, "sin papeles.")),
        h("p", { class: "hero-sub" },
          "Convoca, vota con el coeficiente de cada vivienda y ten el acta lista para firmar en cuanto se cierra la junta."),
        h("ul", { class: "ventajas" },
          ventaja("calendario", "Convocatoria en un minuto", "Orden del día y aviso a todos los vecinos."),
          ventaja("voto", "Votación ponderada en directo", "Cada voto cuenta según su coeficiente, también los delegados."),
          ventaja("documento", "Acta automática en PDF", "Asistentes, acuerdos y resultados, sin pasar nada a limpio."),
        ),
        muestra,
        h("p", { class: "hero-ley" }, icono("escudo"), "Pensado según la Ley 49/1960 de Propiedad Horizontal"),
      ),
      h("section", { class: "panel-acceso" },
        h("h2", {}, "Bienvenido"),
        h("p", { class: "ayuda" }, "Entra con tu cuenta o date de alta con la invitación de tu comunidad."),
        h("div", { class: "pestanas", role: "tablist" }, pestanas),
        contenido,
      ),
    ),
  );
  if (codigoInicial) mostrarRegistro(zonaRegistro, codigoInicial);
}

async function mostrarRegistro(zona, codigo) {
  let info;
  if (!(await intentar(async () => { info = await api("comunidades", `/invitaciones/${encodeURIComponent(codigo)}`); }))) return;
  if (!info.viviendas_libres.length) {
    zona.replaceChildren(h("p", { class: "ayuda" }, `En ${info.comunidad} no quedan viviendas libres.`));
    return;
  }
  zona.replaceChildren(
    h("form", {
      onsubmit: async (e) => {
        const d = datosFormulario(e);
        await intentar(async () => {
          const r = await api("comunidades", `/invitaciones/${encodeURIComponent(codigo)}/registro`, {
            metodo: "POST",
            cuerpo: { vivienda_id: Number(d.vivienda_id), nombre: d.nombre, email: d.email, password: d.password },
          });
          await guardarSesion(r.access_token);
          history.replaceState(null, "", location.pathname);
          arrancar();
        }, "Te has registrado. ¡Bienvenido a tu comunidad!");
      },
    },
      h("p", {}, h("strong", {}, info.comunidad), ` · ${info.direccion}`),
      h("div", { class: "fila" },
        h("label", {}, "Tu vivienda",
          h("select", { name: "vivienda_id", required: true },
            info.viviendas_libres.map((v) => h("option", { value: v.id }, `${v.piso} (${v.coeficiente} %)`)))),
      ),
      h("div", { class: "fila" },
        h("label", {}, "Nombre", h("input", { name: "nombre", required: true, minlength: 2 })),
        h("label", {}, "Email", h("input", { name: "email", type: "email", required: true })),
      ),
      h("div", { class: "fila" },
        h("label", {}, "Contraseña (mínimo 8)", h("input", { name: "password", type: "password", required: true, minlength: 8 })),
      ),
      h("button", { type: "submit", class: "ambar" }, "Registrarme"),
    ),
  );
}

// ----------------------------------------------------------------------------
// Mis comunidades
// ----------------------------------------------------------------------------

async function vistaComunidades(codigoInvitacion = "") {
  detenerRefresco();
  let comunidades = [];
  if (!(await intentar(async () => { comunidades = await api("comunidades", "/comunidades"); }))) return;
  let juntas = [];
  try { juntas = await api("juntas", "/juntas"); } catch (e) { /* el panel funciona sin juntas */ }
  const esAdmin = sesion.rol === "administrador";

  const juntasDe = (cid) => juntas.filter((j) => j.comunidad_id === cid);
  const abiertas = juntas.filter((j) => j.abierta);
  const actas = juntas.filter((j) => j.tiene_acta);
  const viviendas = comunidades.flatMap((c) => c.viviendas);
  const ocupadas = viviendas.filter((v) => v.vecinos.length).length;

  // Saludo y acción principal
  const formNueva = h("form", {
    class: "tarjeta form-nueva oculto",
    onsubmit: async (e) => {
      const d = datosFormulario(e);
      let nueva;
      if (await intentar(async () => { nueva = await api("comunidades", "/comunidades", { metodo: "POST", cuerpo: d }); }, "Comunidad creada")) {
        vistaComunidad(nueva.id);
      }
    },
  },
    h("h2", {}, "Nueva comunidad"),
    h("div", { class: "fila" },
      h("label", {}, "Nombre", h("input", { name: "nombre", required: true, minlength: 2, placeholder: "Residencial Los Olmos" })),
      h("label", {}, "Dirección", h("input", { name: "direccion", required: true, minlength: 2, placeholder: "Calle Mayor 10, Vigo" })),
    ),
    h("div", { class: "botones" },
      h("button", { type: "submit" }, "Crear comunidad"),
      h("button", { type: "button", class: "secundario", onclick: () => formNueva.classList.add("oculto") }, "Cancelar"),
    ),
  );
  const abrirNueva = () => {
    formNueva.classList.remove("oculto");
    formNueva.querySelector("input").focus();
  };

  const hora = new Date().getHours();
  const saludo = hora < 14 ? "Buenos días" : hora < 21 ? "Buenas tardes" : "Buenas noches";
  const bloques = [
    h("div", { class: "panel-cabecera" },
      h("div", {},
        h("h1", {}, esAdmin ? saludo : `${saludo}, ${sesion.nombre.split(" ")[0]}`),
        h("p", { class: "ayuda" }, new Date().toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" })),
      ),
      esAdmin ? h("button", { class: "ambar", onclick: abrirNueva }, icono("mas"), "Nueva comunidad") : null,
    ),
  ];
  if (esAdmin) bloques.push(formNueva);

  // Cifras de un vistazo (administrador)
  if (esAdmin && comunidades.length) {
    const cifra = (ic, valor, etiqueta, extra, clase = "") => h("div", { class: `cifra ${clase}` },
      h("span", { class: "cifra-icono" }, icono(ic)),
      h("div", {}, h("strong", {}, valor), h("span", {}, etiqueta), extra ? h("small", {}, extra) : null),
    );
    bloques.push(h("div", { class: "cifras" },
      cifra("edificio", comunidades.length, comunidades.length === 1 ? "Comunidad" : "Comunidades"),
      cifra("casa", `${ocupadas}/${viviendas.length}`, "Viviendas con vecino",
        viviendas.length ? `${Math.round((ocupadas / viviendas.length) * 100)} % dados de alta` : null),
      cifra("calendario", abiertas.length, abiertas.length === 1 ? "Junta en curso" : "Juntas en curso", null, abiertas.length ? "activa" : ""),
      cifra("documento", actas.length, actas.length === 1 ? "Acta generada" : "Actas generadas"),
    ));
  }

  // Juntas en curso o próximas
  if (abiertas.length) {
    bloques.push(h("div", { class: "tarjeta" },
      h("h2", {}, "Juntas en curso y próximas"),
      h("ul", { class: "lista-juntas" }, abiertas.map((j) => filaJunta(j, true))),
    ));
  }

  // Comunidades
  const tarjetaComunidad = (c) => {
    const ocup = c.viviendas.filter((v) => v.vecinos.length).length;
    const js = juntasDe(c.id);
    const ultimaActa = js.filter((j) => j.tiene_acta).at(-1);
    const enCurso = js.some((j) => j.abierta);
    const coefOk = Math.abs(c.coeficiente_total - 100) < 0.01;
    return h("button", { class: "tarjeta-comunidad", onclick: () => vistaComunidad(c.id) },
      h("div", { class: "tc-cab" },
        h("span", { class: "avatar-comunidad" }, iniciales(c.nombre)),
        h("div", { class: "tc-nombre" }, h("strong", {}, c.nombre), h("span", {}, c.direccion)),
        enCurso ? h("span", { class: "en-directo mini" }, h("i", {}), "Junta") : null,
      ),
      h("div", { class: "tc-ocupacion" },
        h("div", { class: "tc-fila" }, h("span", {}, "Viviendas con vecino"), h("strong", {}, `${ocup} de ${c.viviendas.length}`)),
        h("div", { class: "barra-apilada" },
          h("span", { class: "seg quorum-seg", style: `width:${c.viviendas.length ? (ocup / c.viviendas.length) * 100 : 0}%` })),
      ),
      h("div", { class: "tc-pie" },
        h("span", {}, icono("calendario"), `${js.length} junta${js.length === 1 ? "" : "s"}`),
        h("span", {}, icono("documento"), ultimaActa ? `Última acta: ${new Date(ultimaActa.fecha).toLocaleDateString("es-ES", { day: "numeric", month: "short" })}` : "Sin actas"),
        !coefOk && c.viviendas.length
          ? h("span", { class: "aviso-coef" }, `Coeficientes al ${c.coeficiente_total} %`)
          : null,
      ),
    );
  };

  bloques.push(h("div", { class: "seccion-comunidades" },
    h("h2", {}, esAdmin ? "Tus comunidades" : "Mis comunidades"),
    comunidades.length
      ? h("div", { class: "rejilla-comunidades" }, comunidades.map(tarjetaComunidad))
      : h("div", { class: "tarjeta vacio" },
          h("span", { class: "vacio-icono" }, icono("edificio")),
          h("h3", {}, esAdmin ? "Aún no gestionas ninguna comunidad" : "Aún no perteneces a ninguna comunidad"),
          h("p", { class: "ayuda" }, esAdmin
            ? "Crea la primera, añade sus viviendas con el coeficiente y envía el enlace de invitación a los vecinos."
            : "Pide a tu administrador de fincas el código de invitación de tu comunidad."),
          esAdmin ? h("button", { class: "ambar", onclick: abrirNueva }, icono("mas"), "Crear mi primera comunidad") : null,
        ),
  ));

  if (!esAdmin) {
    const zona = h("div");
    bloques.push(h("div", { class: "tarjeta" },
      h("h2", {}, "Unirme a otra comunidad"),
      h("form", {
        onsubmit: async (e) => {
          const d = datosFormulario(e);
          await mostrarUnirse(zona, d.codigo.trim());
        },
      },
        h("div", { class: "fila" },
          h("label", {}, "Código de invitación", h("input", { name: "codigo", required: true })),
          h("button", { type: "submit", class: "secundario" }, "Buscar"),
        ),
      ),
      zona,
    ));
    if (codigoInvitacion) mostrarUnirse(zona, codigoInvitacion);
  }
  app.replaceChildren(...bloques);
}

function iniciales(texto) {
  return texto.split(/\s+/).filter((p) => p.length > 2 || /^[A-ZÁÉÍÓÚÑ]/.test(p)).slice(0, 2)
    .map((p) => p[0].toUpperCase()).join("") || texto.slice(0, 2).toUpperCase();
}

/** Una junta en una lista: fecha en calendario, tipo, estado y acceso. */
function filaJunta(j, conComunidad = false) {
  const f = new Date(j.fecha);
  return h("li", {},
    h("button", { class: "fila-junta", onclick: () => vistaJunta(j.id) },
      h("span", { class: "fecha-cal" },
        h("small", {}, f.toLocaleDateString("es-ES", { month: "short" }).replace(".", "")),
        h("strong", {}, String(f.getDate())),
      ),
      h("span", { class: "fj-texto" },
        h("strong", {}, `Junta ${j.tipo}`),
        h("span", {}, [
          conComunidad ? j.comunidad : null,
          f.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" }) + " h",
          j.lugar || null,
          `${j.puntos.length} punto${j.puntos.length === 1 ? "" : "s"}`,
        ].filter(Boolean).join(" · ")),
      ),
      j.abierta
        ? h("span", { class: "en-directo mini" }, h("i", {}), "Abierta")
        : j.tiene_acta
          ? h("span", { class: "etiqueta-acta" }, icono("documento"), "Acta")
          : h("span", { class: "etiqueta cerrada" }, "Cerrada"),
      h("span", { class: "fj-flecha" }, icono("flecha")),
    ),
  );
}

async function mostrarUnirse(zona, codigo) {
  let info;
  if (!(await intentar(async () => { info = await api("comunidades", `/invitaciones/${encodeURIComponent(codigo)}`); }))) return;
  zona.replaceChildren(h("form", {
    onsubmit: async (e) => {
      const d = datosFormulario(e);
      if (await intentar(() => api("comunidades", "/comunidades/unirse", {
        metodo: "POST", cuerpo: { codigo, vivienda_id: Number(d.vivienda_id) },
      }), `Te has unido a ${info.comunidad}`)) vistaComunidades();
    },
  },
    h("p", {}, h("strong", {}, info.comunidad)),
    h("div", { class: "fila" },
      h("label", {}, "Tu vivienda",
        h("select", { name: "vivienda_id", required: true },
          info.viviendas_libres.map((v) => h("option", { value: v.id }, `${v.piso} (${v.coeficiente} %)`)))),
      h("button", { type: "submit", class: "ambar" }, "Unirme"),
    ),
  ));
}

// ----------------------------------------------------------------------------
// Una comunidad
// ----------------------------------------------------------------------------

async function vistaComunidad(id) {
  detenerRefresco();
  let comunidad, vecinos, juntas;
  const ok = await intentar(async () => {
    [comunidad, vecinos, juntas] = await Promise.all([
      api("comunidades", `/comunidades/${id}`),
      api("comunidades", `/comunidades/${id}/vecinos`),
      api("juntas", `/juntas?comunidad_id=${id}`),
    ]);
  });
  if (!ok) return;

  const esAdmin = sesion.rol === "administrador";
  const soyPresidente = comunidad.presidente_id === sesion.id;
  const bloques = [];

  const ocupadas = comunidad.viviendas.filter((v) => v.vecinos.length).length;
  const coefOk = Math.abs(comunidad.coeficiente_total - 100) < 0.01;
  const presidente = vecinos.find((v) => v.rol === "presidente");
  const dato = (etiqueta, valor, clase = "") => h("div", { class: `dato-comunidad ${clase}` }, h("span", {}, etiqueta), h("strong", {}, valor));

  bloques.push(h("div", { class: "tarjeta cabecera-comunidad" },
    h("div", { class: "tc-cab" },
      h("span", { class: "avatar-comunidad grande" }, iniciales(comunidad.nombre)),
      h("div", {},
        h("h1", {}, comunidad.nombre),
        h("p", { class: "meta-junta" }, comunidad.direccion),
      ),
    ),
    h("div", { class: "datos-comunidad" },
      dato("Viviendas", `${ocupadas} de ${comunidad.viviendas.length} con vecino`),
      dato("Coeficientes", `${comunidad.coeficiente_total} %${coefOk ? "" : " · faltan por asignar"}`, coefOk ? "" : "alerta"),
      dato("Presidencia", presidente ? presidente.nombre : "Sin nombrar", presidente ? "" : "alerta"),
      dato("Juntas", `${juntas.length} · ${juntas.filter((j) => j.tiene_acta).length} con acta`),
    ),
    soyPresidente && sesion.rol !== "presidente"
      ? h("p", { class: "estado-vecino espera" }, "Te han nombrado presidente: cierra sesión y vuelve a entrar para activar tu nuevo rol.")
      : null,
  ));

  // Juntas (las más recientes primero)
  const puedeConvocar = soyPresidente && sesion.rol === "presidente";
  const convocar = puedeConvocar ? formularioConvocar(id) : null;
  if (convocar) convocar.classList.add("oculto", "form-convocar");
  const listaJuntas = juntas.length
    ? h("ul", { class: "lista-juntas" }, [...juntas].reverse().map((j) => filaJunta(j)))
    : h("div", { class: "vacio compacto" },
        h("span", { class: "vacio-icono" }, icono("calendario")),
        h("p", { class: "ayuda" }, puedeConvocar ? "Todavía no hay juntas. Convoca la primera con su orden del día." : "Todavía no se ha convocado ninguna junta."),
      );
  bloques.push(h("div", { class: "tarjeta" },
    h("div", { class: "titulo-seccion" },
      h("h2", {}, "Juntas"),
      puedeConvocar
        ? h("button", { class: "ambar", onclick: () => { convocar.classList.toggle("oculto"); convocar.querySelector("input")?.focus(); } },
            icono("mas"), "Convocar junta")
        : null,
    ),
    convocar,
    listaJuntas,
  ));

  // Vecinos
  bloques.push(h("div", { class: "tarjeta" },
    h("div", { class: "titulo-seccion" },
      h("h2", {}, "Vecinos"),
      h("span", { class: "ayuda", style: "margin:0" }, `${vecinos.length} registrado${vecinos.length === 1 ? "" : "s"}`),
    ),
    vecinos.length
      ? h("ul", { class: "lista-vecinos" }, vecinos.map((v) => h("li", {},
          h("span", { class: "avatar-vecino" + (v.rol === "presidente" ? " presi" : "") }, iniciales(v.nombre)),
          h("div", { class: "lv-texto" },
            h("strong", {}, v.nombre, v.rol === "presidente" ? h("span", { class: "etiqueta ambar" }, "Presidencia") : null),
            h("span", {}, v.vivienda ? `${v.vivienda.piso} · ${v.vivienda.coeficiente} %` : "Sin vivienda"),
          ),
          esAdmin && v.rol !== "presidente"
            ? h("button", { class: "secundario pequeno", onclick: () => nombrarPresidente(id, v) }, "Nombrar presidente")
            : null,
        )))
      : h("div", { class: "vacio compacto" },
          h("span", { class: "vacio-icono" }, icono("personas")),
          h("p", { class: "ayuda" }, esAdmin
            ? "Todavía no se ha registrado ningún vecino. Genera el enlace de invitación y compártelo."
            : "Todavía no se ha registrado ningún vecino."),
        ),
  ));

  if (esAdmin) bloques.push(...bloquesAdministrador(comunidad));

  app.replaceChildren(migas(["Mis comunidades", () => vistaComunidades()], [comunidad.nombre]), ...bloques);
}

async function nombrarPresidente(comunidadId, vecino) {
  if (!confirm(`¿Nombrar presidente a ${vecino.nombre}?`)) return;
  if (await intentar(() => api("comunidades", `/comunidades/${comunidadId}/presidente`, {
    metodo: "PUT", cuerpo: { usuario_id: vecino.id },
  }), `${vecino.nombre} es el nuevo presidente`)) vistaComunidad(comunidadId);
}

function bloquesAdministrador(comunidad) {
  const viviendas = h("div", { class: "tarjeta" },
    h("h2", {}, "Viviendas"),
    comunidad.viviendas.length
      ? h("table", {},
          h("tr", {}, h("th", {}, "Piso"), h("th", {}, "Coeficiente"), h("th", {}, "Estado")),
          comunidad.viviendas.map((v) => h("tr", {},
            h("td", {}, v.piso), h("td", {}, `${v.coeficiente} %`),
            h("td", {}, h("span", { class: "etiqueta " + (v.vecinos.length ? "abierta" : "") }, v.vecinos.length ? "Con vecino" : "Libre")))))
      : h("p", { class: "ayuda" }, "Añade las viviendas con su coeficiente de participación."),
    h("form", {
      onsubmit: async (e) => {
        const d = datosFormulario(e);
        if (await intentar(() => api("comunidades", `/comunidades/${comunidad.id}/viviendas`, {
          metodo: "POST", cuerpo: { piso: d.piso, coeficiente: Number(d.coeficiente) },
        }), "Vivienda añadida")) vistaComunidad(comunidad.id);
      },
    },
      h("div", { class: "fila" },
        h("label", {}, "Piso", h("input", { name: "piso", required: true, placeholder: "2ºB" })),
        h("label", {}, "Coeficiente (%)", h("input", { name: "coeficiente", type: "number", step: "0.01", min: "0.01", max: "100", required: true })),
        h("button", { type: "submit" }, "Añadir vivienda"),
      ),
    ),
  );

  const zonaEnlace = h("div");
  const invitacion = h("div", { class: "tarjeta" },
    h("h2", {}, "Invitar vecinos"),
    h("p", { class: "ayuda" }, "Genera un enlace y compártelo con los vecinos. Si generas otro, el anterior deja de valer."),
    h("button", {
      class: "ambar",
      onclick: async () => {
        let inv;
        if (await intentar(async () => { inv = await api("comunidades", `/comunidades/${comunidad.id}/invitacion`, { metodo: "POST" }); })) {
          const campo = h("input", { value: inv.enlace, readonly: true });
          zonaEnlace.replaceChildren(
            h("p", { class: "ayuda" }, `Código: ${inv.codigo}`),
            h("div", { class: "enlace-copia" }, campo,
              h("button", { class: "secundario", onclick: () => { campo.select(); navigator.clipboard?.writeText(inv.enlace); avisar("Enlace copiado"); } }, "Copiar")),
          );
        }
      },
    }, "Generar enlace de invitación"),
    zonaEnlace,
  );
  return [h("div", { class: "rejilla" }, viviendas, invitacion)];
}

function formularioConvocar(comunidadId) {
  const puntos = h("div");
  const añadirPunto = () => puntos.append(h("div", { class: "fila" },
    h("label", {}, `Punto ${puntos.children.length + 1}`, h("input", { name: "titulo", required: true, minlength: 2, placeholder: "Título del punto" })),
    h("label", {}, "Descripción (opcional)", h("input", { name: "descripcion" })),
  ));
  añadirPunto();

  return h("form", {
    onsubmit: async (e) => {
      e.preventDefault();
      const formulario = new FormData(e.target);
      const titulos = formulario.getAll("titulo");
      const descripciones = formulario.getAll("descripcion");
      const cuerpo = {
        comunidad_id: comunidadId,
        fecha: formulario.get("fecha"),
        tipo: formulario.get("tipo"),
        lugar: formulario.get("lugar"),
        puntos: titulos.map((t, i) => ({ titulo: t, descripcion: descripciones[i] || "" })),
      };
      let junta;
      if (await intentar(async () => { junta = await api("juntas", "/juntas", { metodo: "POST", cuerpo }); },
        "Junta convocada: se ha avisado a los vecinos")) vistaJunta(junta.id);
    },
  },
    h("h3", { style: "margin-top:18px" }, "Convocar una junta"),
    h("div", { class: "fila" },
      h("label", {}, "Fecha y hora", h("input", { name: "fecha", type: "datetime-local", required: true })),
      h("label", {}, "Tipo", h("select", { name: "tipo" },
        h("option", { value: "ordinaria" }, "Ordinaria"), h("option", { value: "extraordinaria" }, "Extraordinaria"))),
      h("label", {}, "Lugar", h("input", { name: "lugar", placeholder: "Portal del edificio" })),
    ),
    h("p", { class: "ayuda" }, "Orden del día"),
    puntos,
    h("div", { class: "botones" },
      h("button", { type: "button", class: "secundario", onclick: añadirPunto }, "+ Añadir punto"),
      h("button", { type: "submit", class: "ambar" }, "Convocar junta"),
    ),
  );
}

// ----------------------------------------------------------------------------
// Una junta: asistencia, delegación, votos y acta
// ----------------------------------------------------------------------------

/**
 * Vista de una junta. Mientras está abierta se vuelve a pedir cada pocos
 * segundos (en silencio) para que los resultados y la asistencia vayan al día
 * en todas las pantallas sin pulsar nada.
 */
async function vistaJunta(id, silencioso = false) {
  detenerRefresco();
  const generacion = refresco.generacion;

  let junta;
  let vecinos = [];
  if (silencioso) {
    try {
      junta = await api("juntas", `/juntas/${id}`);
      vecinos = await api("comunidades", `/comunidades/${junta.comunidad_id}/vecinos`);
    } catch (e) {
      // Fallo puntual de red: se reintenta en el siguiente ciclo sin molestar.
      if (generacion === refresco.generacion) programarRefresco(id);
      return;
    }
  } else {
    if (!(await intentar(async () => { junta = await api("juntas", `/juntas/${id}`); }))) return;
    await intentar(async () => { vecinos = await api("comunidades", `/comunidades/${junta.comunidad_id}/vecinos`); });
  }
  // Si mientras tanto el usuario se ha ido a otra pantalla, no se pinta nada.
  if (generacion !== refresco.generacion) return;

  const yo = sesion.id;
  const presentes = new Set(junta.asistentes.map((a) => a.id));
  const representados = junta.representados;
  const soyPresidente = sesion.rol === "presidente" && vecinos.some((v) => v.id === yo && v.rol === "presidente");
  const soyVecino = sesion.rol !== "administrador" && vecinos.some((v) => v.id === yo);
  const estoyPresente = presentes.has(yo);
  const heDelegado = representados.some((r) => r.id === yo);
  const meDelegaron = representados.filter((r) => r.delegado_id === yo);
  const nombre = (vid) => (vecinos.find((v) => v.id === vid) || {}).nombre || `#${vid}`;
  const recargar = () => vistaJunta(id);
  const bloques = [];

  // Coeficiente presente y representado (quórum)
  const coefDe = (vid) => (vecinos.find((v) => v.id === vid)?.vivienda?.coeficiente ?? 0);
  const quorum = [...junta.asistentes, ...representados].reduce((s, p) => s + coefDe(p.id), 0);
  const titulares = estoyPresente
    ? [{ id: yo, nombre: "Tu voto" }, ...meDelegaron.map((d) => ({ id: d.id, nombre: `En nombre de ${d.nombre}` }))]
    : [];
  const votosPendientes = junta.abierta
    ? junta.puntos.reduce((n, p) => n + titulares.filter((t) => !p.votantes.includes(t.id)).length, 0)
    : 0;

  let estado = null;
  if (soyVecino && junta.abierta) {
    if (estoyPresente) {
      estado = votosPendientes
        ? ["ok", `Estás presente. Te ${votosPendientes === 1 ? "queda 1 voto" : `quedan ${votosPendientes} votos`} por emitir${meDelegaron.length ? ", incluidos los delegados" : ""}.`]
        : ["ok", "Has votado todos los puntos. Los resultados se actualizan solos."];
    } else if (heDelegado) {
      estado = ["info", "Has delegado tu voto. Puedes seguir los resultados en directo desde aquí."];
    } else {
      estado = ["espera", "Para votar, el presidente tiene que registrar tu asistencia. Si no vas a ir, delega tu voto más abajo."];
    }
  }

  bloques.push(h("div", { class: "tarjeta cabecera-junta" },
    h("div", { class: "cabecera-junta-fila" },
      h("div", {},
        h("h1", {}, `Junta ${junta.tipo}`),
        h("p", { class: "meta-junta" },
          `${formatoFecha(junta.fecha)} · ${junta.lugar || "lugar por confirmar"} · convocada por ${junta.convocada_por || "-"}`),
      ),
      junta.abierta
        ? h("span", { class: "en-directo", title: "Se actualiza sola cada pocos segundos" },
            h("i", {}), "En directo",
            h("small", {}, new Date().toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit", second: "2-digit" })))
        : h("span", { class: "etiqueta cerrada" }, "Junta cerrada"),
    ),
    h("div", { class: "quorum" },
      h("div", { class: "quorum-texto" },
        h("span", {}, "Presente y representado"),
        h("strong", {}, `${quorum.toLocaleString("es-ES", { maximumFractionDigits: 2 })} %`),
      ),
      h("div", { class: "barra-apilada" }, h("span", { class: "seg quorum-seg", style: `width:${Math.min(quorum, 100)}%` })),
    ),
    estado ? h("p", { class: `estado-vecino ${estado[0]}` }, estado[1]) : null,
  ));

  // Asistencia y delegación
  const asistencia = h("div", { class: "tarjeta" },
    h("h2", {}, "Asistentes"),
    junta.asistentes.length
      ? h("ul", { class: "lista-enlaces" }, junta.asistentes.map((a) => h("li", {}, h("span", {}, a.nombre))))
      : h("p", { class: "ayuda" }, "Nadie todavía."),
    representados.length
      ? h("p", { class: "ayuda" }, "Votos delegados: " + representados.map((r) => `${r.nombre} → ${nombre(r.delegado_id)}`).join(", "))
      : null,
  );
  if (soyPresidente && junta.abierta) {
    const pendientes = vecinos.filter((v) => !presentes.has(v.id));
    if (pendientes.length) {
      asistencia.append(h("h3", { style: "margin-top:14px" }, "Pasar lista"),
        h("div", { class: "botones" }, pendientes.map((v) => h("button", {
          class: "secundario pequeno",
          onclick: async () => {
            if (await intentar(() => api("juntas", `/juntas/${id}/asistentes`, { metodo: "POST", cuerpo: { usuario_id: v.id } }),
              `${v.nombre} está presente`)) recargar();
          },
        }, `+ ${v.nombre}`))));
    }
  }
  if (soyVecino && junta.abierta && !estoyPresente && !heDelegado) {
    const candidatos = vecinos.filter((v) => v.id !== yo);
    if (candidatos.length) {
      asistencia.append(h("form", {
        onsubmit: async (e) => {
          const d = datosFormulario(e);
          if (await intentar(() => api("juntas", `/juntas/${id}/delegaciones`, { metodo: "POST", cuerpo: { delegado_id: Number(d.delegado_id) } }),
            "Has delegado tu voto")) recargar();
        },
      },
        h("h3", { style: "margin-top:14px" }, "No puedo ir: delegar mi voto"),
        h("div", { class: "fila" },
          h("label", {}, "Delegar en", h("select", { name: "delegado_id" }, candidatos.map((v) => h("option", { value: v.id }, v.nombre)))),
          h("button", { type: "submit", class: "secundario" }, "Delegar"),
        ),
      ));
    }
  }
  // Orden del día y votaciones (va antes que la asistencia: en el móvil es lo primero que se busca)
  const num = (n) => Number(n).toLocaleString("es-ES", { maximumFractionDigits: 2 });
  const orden = h("div", { class: "tarjeta" },
    h("div", { class: "titulo-seccion" },
      h("h2", {}, "Orden del día y votaciones"),
      junta.abierta && estoyPresente && votosPendientes
        ? h("span", { class: "contador-pendientes" }, `${votosPendientes} pendiente${votosPendientes === 1 ? "" : "s"}`)
        : null,
    ),
  );
  junta.puntos.forEach((p, i) => {
    const r = p.resultado;
    const veredicto = junta.abierta
      ? (r.votos_emitidos ? (r.aprobado ? ["si", "Va aprobado"] : ["no", "No aprobado por ahora"]) : ["neutro", "Sin votos"])
      : (r.aprobado ? ["si", "Aprobado"] : ["no", "No aprobado"]);
    const bloque = h("div", { class: "punto-voto" },
      h("div", { class: "punto-cab" },
        h("span", { class: "punto-num" }, String(i + 1)),
        h("div", { class: "punto-titulo" },
          h("h3", {}, p.titulo),
          p.descripcion ? h("p", { class: "ayuda" }, p.descripcion) : null,
        ),
        h("span", { class: `veredicto ${veredicto[0]}` }, veredicto[1]),
      ),
      h("div", { class: "barra-apilada" },
        SENTIDOS.map((k) => r[k].coeficiente > 0
          ? h("span", { class: `seg ${k}`, style: `width:${Math.min(r[k].coeficiente, 100)}%`, title: `${ETIQUETAS_SENTIDO[k]}: ${num(r[k].coeficiente)} %` })
          : null),
      ),
      h("div", { class: "leyenda-resultado" },
        SENTIDOS.map((k) => h("span", {},
          h("i", { class: `punto-color ${k}` }),
          `${ETIQUETAS_SENTIDO[k]} `, h("strong", {}, `${num(r[k].coeficiente)} %`),
          h("small", {}, ` · ${r[k].votos} voto${r[k].votos === 1 ? "" : "s"}`))),
      ),
    );

    if (junta.abierta) {
      for (const t of titulares) {
        if (p.votantes.includes(t.id)) {
          const sentido = votoRecordado(id, p.id, t.id);
          bloque.append(h("div", { class: "voto-hecho" },
            icono("voto"),
            h("span", {}, h("strong", {}, `${t.nombre}: `), sentido ? ETIQUETAS_SENTIDO[sentido] : "registrado"),
          ));
          continue;
        }
        const opciones = h("div", { class: "opciones-voto" });
        const votar = (sentido) => async () => {
          opciones.querySelectorAll("button").forEach((b) => { b.disabled = true; });
          const cuerpo = { sentido };
          if (t.id !== yo) cuerpo.en_nombre_de = t.id;
          if (await intentar(() => api("juntas", `/juntas/${id}/puntos/${p.id}/votos`, { metodo: "POST", cuerpo }),
            `Voto registrado: ${ETIQUETAS_SENTIDO[sentido]}`)) {
            recordarVoto(id, p.id, t.id, sentido);
          }
          recargar();
        };
        opciones.append(
          h("button", { class: "voto favor", onclick: votar("a_favor") }, icono("si"), "A favor"),
          h("button", { class: "voto contra", onclick: votar("en_contra") }, icono("no"), "En contra"),
          h("button", { class: "voto abstencion", onclick: votar("abstencion") }, icono("neutro"), "Abstención"),
        );
        bloque.append(h("div", { class: "zona-voto" }, h("p", { class: "zona-voto-titular" }, t.nombre), opciones));
      }
    }
    orden.append(bloque);
  });
  bloques.push(orden);
  bloques.push(asistencia);

  // Acta
  if (junta.tiene_acta) {
    let acta;
    if (await intentar(async () => { acta = await api("juntas", `/juntas/${id}/acta`); })) {
      let comunidad = null;
      try { comunidad = await api("comunidades", `/comunidades/${junta.comunidad_id}`); } catch (e) { /* la dirección es opcional */ }
      bloques.push(h("div", { class: "tarjeta tarjeta-acta" },
        h("div", { class: "acta-acciones" },
          h("div", {},
            h("h2", {}, "Acta de la junta"),
            h("p", { class: "ayuda" }, "Generada automáticamente al cerrar la junta, con los resultados ponderados."),
          ),
          h("div", { class: "botones" },
            h("button", { class: "secundario", onclick: () => window.print() }, icono("imprimir"), "Imprimir"),
            h("button", { class: "ambar", onclick: () => descargarPdf(id) }, icono("descarga"), "Descargar PDF"),
          ),
        ),
        documentoActa(junta, acta, vecinos, comunidad, nombre),
        h("details", { class: "acta-texto" },
          h("summary", {}, "Ver el texto plano del acta"),
          h("pre", { class: "acta" }, acta.contenido),
        ),
      ));
    }
  } else if (soyPresidente) {
    bloques.push(h("div", { class: "tarjeta" },
      h("h2", {}, "Cerrar la junta"),
      h("p", { class: "ayuda" }, "Al cerrar ya no se puede votar. Se calculan los resultados ponderados y se genera el acta."),
      h("button", {
        class: "ambar",
        onclick: async () => {
          if (!confirm("¿Cerrar la junta y generar el acta?")) return;
          if (await intentar(() => api("juntas", `/juntas/${id}/acta`, { metodo: "POST" }), "Acta generada")) recargar();
        },
      }, "Cerrar junta y generar acta"),
    ));
  }

  app.replaceChildren(
    migas(["Mis comunidades", () => vistaComunidades()], [junta.comunidad, () => vistaComunidad(junta.comunidad_id)], [`Junta ${junta.tipo}`]),
    ...bloques,
  );
  if (junta.abierta) programarRefresco(id);
}

// ----------------------------------------------------------------------------
// Actualización automática de la junta abierta
// ----------------------------------------------------------------------------

const SEGUNDOS_REFRESCO = 4;
const refresco = { temporizador: null, generacion: 0 };

/** Corta el refresco pendiente. Cada vista lo llama al pintarse. */
function detenerRefresco() {
  clearTimeout(refresco.temporizador);
  refresco.temporizador = null;
  refresco.generacion++;
}

function programarRefresco(juntaId) {
  clearTimeout(refresco.temporizador);
  refresco.temporizador = setTimeout(() => {
    // No se repinta mientras el usuario escribe o elige algo (p. ej. delegar el voto)
    const foco = document.activeElement;
    const escribiendo = foco && app.contains(foco) && ["INPUT", "SELECT", "TEXTAREA"].includes(foco.tagName);
    if (escribiendo || document.hidden) programarRefresco(juntaId);
    else vistaJunta(juntaId, true);
  }, SEGUNDOS_REFRESCO * 1000);
}

// La API dice quién ha votado pero no qué. Lo recordamos en esta pestaña para
// poder enseñar "Tu voto: A favor" después de votar.
function recordarVoto(juntaId, puntoId, titularId, sentido) {
  sessionStorage.setItem(`actafacil_voto_${juntaId}_${puntoId}_${titularId}`, sentido);
}

function votoRecordado(juntaId, puntoId, titularId) {
  return sessionStorage.getItem(`actafacil_voto_${juntaId}_${puntoId}_${titularId}`);
}

// ----------------------------------------------------------------------------
// Acta en formato documento
// ----------------------------------------------------------------------------

const SENTIDOS = ["a_favor", "en_contra", "abstencion"];

/**
 * Saca del texto del acta quién votó qué en cada punto. La API da los totales
 * por punto pero no los nombres, que solo aparecen en el texto: "(Ana, Bruno)".
 */
function nombresPorPunto(contenido) {
  const claves = { "A favor": "a_favor", "En contra": "en_contra", "Abstención": "abstencion" };
  const puntos = [];
  let enOrden = false;
  let actual = null;
  for (const linea of contenido.split("\n")) {
    if (linea.startsWith("ORDEN DEL DÍA")) { enOrden = true; continue; }
    if (!enOrden) continue;
    if (/^\d+\. /.test(linea)) { actual = {}; puntos.push(actual); continue; }
    const m = linea.match(/^\s+(A favor|En contra|Abstención):.*\((.+)\)\s*$/);
    if (actual && m) actual[claves[m[1]]] = m[2].split(", ");
  }
  return puntos;
}

function documentoActa(junta, acta, vecinos, comunidad, nombreDe) {
  const porId = new Map(vecinos.map((v) => [v.id, v]));
  const coef = (vid) => (porId.get(vid)?.vivienda?.coeficiente ?? 0);
  const piso = (vid) => porId.get(vid)?.vivienda?.piso ?? "—";
  const num = (n) => Number(n).toLocaleString("es-ES", { maximumFractionDigits: 2 });
  const nombres = nombresPorPunto(acta.contenido || "");
  const total = comunidad?.coeficiente_total ?? 100;
  const presente = [...junta.asistentes, ...junta.representados].reduce((s, p) => s + coef(p.id), 0);
  const fecha = new Date(junta.fecha);
  const dato = (etiqueta, valor) => h("div", {}, h("dt", {}, etiqueta), h("dd", {}, valor));
  const fila = (persona, asistencia) => h("tr", {},
    h("td", {}, persona.nombre),
    h("td", {}, piso(persona.id)),
    h("td", { class: "num" }, `${num(coef(persona.id))} %`),
    h("td", {}, asistencia),
  );

  return h("article", { class: "acta-doc" },
    h("header", { class: "acta-cab" },
      h("p", { class: "acta-tipo" }, `Acta de la junta ${junta.tipo} de propietarios`),
      h("h3", { class: "acta-titulo" }, junta.comunidad),
      comunidad?.direccion ? h("p", { class: "acta-dir" }, comunidad.direccion) : null,
    ),
    h("dl", { class: "acta-datos" },
      dato("Fecha", fecha.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long", year: "numeric" })),
      dato("Hora", fecha.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" }) + " h"),
      dato("Lugar", junta.lugar || "—"),
      dato("Convocada por", junta.convocada_por ? `${junta.convocada_por} (presidencia)` : "—"),
    ),

    h("section", { class: "acta-seccion" },
      h("h4", {}, "Asistentes y representados"),
      h("table", { class: "acta-tabla" },
        h("thead", {}, h("tr", {},
          h("th", {}, "Propietario"), h("th", {}, "Vivienda"), h("th", { class: "num" }, "Coeficiente"), h("th", {}, "Asistencia"))),
        h("tbody", {},
          junta.asistentes.map((a) => fila(a, "Presente")),
          junta.representados.map((r) => fila(r, `Representado por ${nombreDe(r.delegado_id)}`)),
        ),
        h("tfoot", {}, h("tr", {},
          h("td", { colspan: "2" }, "Total presente y representado"),
          h("td", { class: "num" }, `${num(presente)} %`),
          h("td", {}, `de ${num(total)} %`),
        )),
      ),
    ),

    h("section", { class: "acta-seccion" },
      h("h4", {}, "Orden del día y acuerdos"),
      junta.puntos.map((p, i) => {
        const r = p.resultado;
        const quien = nombres[i] || {};
        return h("div", { class: "acta-punto" },
          h("div", { class: "acta-punto-cab" },
            h("h5", {}, `${i + 1}. ${p.titulo}`),
            h("span", { class: "veredicto " + (r.aprobado ? "si" : "no") }, r.aprobado ? "Aprobado" : "No aprobado"),
          ),
          p.descripcion ? h("p", { class: "acta-desc" }, p.descripcion) : null,
          h("div", { class: "barra-apilada" },
            SENTIDOS.map((k) => r[k].coeficiente > 0
              ? h("span", { class: `seg ${k}`, style: `width:${Math.min(r[k].coeficiente, 100)}%`, title: `${ETIQUETAS_SENTIDO[k]}: ${num(r[k].coeficiente)} %` })
              : null),
          ),
          h("table", { class: "acta-votos" }, h("tbody", {},
            SENTIDOS.map((k) => h("tr", {},
              h("td", {}, h("i", { class: `punto-color ${k}` }), ETIQUETAS_SENTIDO[k]),
              h("td", { class: "num" }, `${r[k].votos} voto${r[k].votos === 1 ? "" : "s"}`),
              h("td", { class: "num fuerte" }, `${num(r[k].coeficiente)} %`),
              h("td", { class: "nombres" }, (quien[k] || []).join(", ") || "—"),
            )),
          )),
        );
      }),
    ),

    h("footer", { class: "acta-pie" },
      h("div", { class: "firmas" },
        h("div", { class: "firma" }, h("span", { class: "linea" }), "El presidente / La presidenta",
          junta.convocada_por ? h("small", {}, junta.convocada_por) : null),
        h("div", { class: "firma" }, h("span", { class: "linea" }), "El secretario / La secretaria"),
      ),
      h("p", { class: "acta-generada" }, `Acta generada por ActaFácil el ${formatoFecha(acta.fecha_generacion)}.`),
    ),
  );
}

async function descargarPdf(juntaId) {
  await intentar(async () => {
    const pdf = await api("juntas", `/juntas/${juntaId}/acta/pdf`, { binario: true });
    const url = URL.createObjectURL(pdf);
    const enlace = h("a", { href: url, download: `acta_junta_${juntaId}.pdf` });
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  });
}

// ----------------------------------------------------------------------------
// Arranque
// ----------------------------------------------------------------------------

function arrancar() {
  pintarCabecera();
  const codigo = new URLSearchParams(location.search).get("invitacion");
  if (!sesion) {
    vistaAcceso(codigo || "");
  } else if (codigo && sesion.rol !== "administrador") {
    history.replaceState(null, "", location.pathname);
    vistaComunidades(codigo);
  } else {
    vistaComunidades();
  }
}

arrancar();
