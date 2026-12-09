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

const ETIQUETAS_SENTIDO = { a_favor: "A favor", en_contra: "En contra", abstencion: "Abstención" };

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
  const login = h("form", {
    onsubmit: async (e) => {
      const d = datosFormulario(e);
      if (await intentar(() => iniciarSesion(d.email, d.password))) arrancar();
    },
  },
    h("h2", {}, "Iniciar sesión"),
    h("div", { class: "fila" }, h("label", {}, "Email", h("input", { name: "email", type: "email", required: true }))),
    h("div", { class: "fila" }, h("label", {}, "Contraseña", h("input", { name: "password", type: "password", required: true }))),
    h("button", { type: "submit" }, "Entrar"),
    h("p", { class: "ayuda" }, "Administrador de prueba: admin@actafacil.es / admin1234"),
  );

  const zonaRegistro = h("div");
  const buscar = h("form", {
    onsubmit: async (e) => {
      const d = datosFormulario(e);
      await mostrarRegistro(zonaRegistro, d.codigo.trim());
    },
  },
    h("h2", {}, "¿Te han invitado?"),
    h("p", { class: "ayuda" }, "Pega el código de invitación que te ha enviado el administrador de tu comunidad."),
    h("div", { class: "fila" },
      h("label", {}, "Código de invitación", h("input", { name: "codigo", required: true, value: codigoInicial })),
      h("button", { type: "submit", class: "secundario" }, "Buscar"),
    ),
    zonaRegistro,
  );

  app.replaceChildren(
    h("div", { class: "acceso" },
      h("div", { class: "presentacion" },
        h("h1", {}, "Juntas y actas de tu comunidad, sin papeles"),
        h("p", { class: "ayuda" }, "Convoca la junta, vota desde tu usuario y descarga el acta en PDF."),
      ),
      h("div", { class: "rejilla" }, h("div", { class: "tarjeta" }, login), h("div", { class: "tarjeta" }, buscar)),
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
  let comunidades = [];
  if (!(await intentar(async () => { comunidades = await api("comunidades", "/comunidades"); }))) return;
  const esAdmin = sesion.rol === "administrador";

  const lista = comunidades.length
    ? h("ul", { class: "lista-enlaces" }, comunidades.map((c) => h("li", {},
        h("a", { onclick: () => vistaComunidad(c.id) }, c.nombre),
        h("span", { class: "ayuda" }, `${c.direccion} · ${c.viviendas.length} viviendas`))))
    : h("p", { class: "ayuda" }, esAdmin ? "Todavía no has creado ninguna comunidad." : "Todavía no perteneces a ninguna comunidad.");

  const bloques = [h("div", { class: "tarjeta" }, h("h2", {}, "Mis comunidades"), lista)];

  if (esAdmin) {
    bloques.push(h("div", { class: "tarjeta" },
      h("h2", {}, "Nueva comunidad"),
      h("form", {
        onsubmit: async (e) => {
          const d = datosFormulario(e);
          let nueva;
          if (await intentar(async () => { nueva = await api("comunidades", "/comunidades", { metodo: "POST", cuerpo: d }); }, "Comunidad creada")) {
            vistaComunidad(nueva.id);
          }
        },
      },
        h("div", { class: "fila" },
          h("label", {}, "Nombre", h("input", { name: "nombre", required: true, minlength: 2 })),
          h("label", {}, "Dirección", h("input", { name: "direccion", required: true, minlength: 2 })),
        ),
        h("button", { type: "submit" }, "Crear comunidad"),
      ),
    ));
  } else {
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
  app.replaceChildren(migas(["Mis comunidades"]), ...bloques);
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

  bloques.push(h("div", { class: "tarjeta" },
    h("h1", {}, comunidad.nombre),
    h("p", { class: "ayuda" }, `${comunidad.direccion} · coeficientes asignados: ${comunidad.coeficiente_total} %`),
    soyPresidente && sesion.rol !== "presidente"
      ? h("p", { class: "etiqueta ambar" }, "Te han nombrado presidente: cierra sesión y vuelve a entrar para activar tu nuevo rol.")
      : null,
  ));

  // Juntas
  const listaJuntas = juntas.length
    ? h("ul", { class: "lista-enlaces" }, juntas.map((j) => h("li", {},
        h("a", { onclick: () => vistaJunta(j.id) }, `Junta ${j.tipo} · ${formatoFecha(j.fecha)}`),
        h("span", {}, h("span", { class: "etiqueta " + (j.abierta ? "abierta" : "cerrada") }, j.abierta ? "abierta" : "cerrada"),
          j.tiene_acta ? h("span", { class: "etiqueta ambar" }, " acta") : null))))
    : h("p", { class: "ayuda" }, "No hay juntas convocadas.");
  const tarjetaJuntas = h("div", { class: "tarjeta" }, h("h2", {}, "Juntas"), listaJuntas);
  if (soyPresidente && sesion.rol === "presidente") tarjetaJuntas.append(formularioConvocar(id));
  bloques.push(tarjetaJuntas);

  // Vecinos
  bloques.push(h("div", { class: "tarjeta" },
    h("h2", {}, "Vecinos"),
    vecinos.length
      ? h("table", {},
          h("tr", {}, h("th", {}, "Nombre"), h("th", {}, "Vivienda"), h("th", {}, "Coeficiente"), h("th", {}, "")),
          vecinos.map((v) => h("tr", {},
            h("td", {}, v.nombre, v.rol === "presidente" ? h("span", { class: "etiqueta ambar" }, " presidente") : null),
            h("td", {}, v.vivienda ? v.vivienda.piso : "-"),
            h("td", {}, v.vivienda ? `${v.vivienda.coeficiente} %` : "-"),
            h("td", {}, esAdmin && v.rol !== "presidente"
              ? h("button", { class: "secundario pequeno", onclick: () => nombrarPresidente(id, v) }, "Nombrar presidente")
              : ""))))
      : h("p", { class: "ayuda" }, "Todavía no se ha registrado ningún vecino."),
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
            h("td", {}, v.vecinos.length ? "ocupada" : "libre"))))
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

async function vistaJunta(id) {
  let junta;
  if (!(await intentar(async () => { junta = await api("juntas", `/juntas/${id}`); }))) return;

  let vecinos = [];
  await intentar(async () => { vecinos = await api("comunidades", `/comunidades/${junta.comunidad_id}/vecinos`); });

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

  bloques.push(h("div", { class: "tarjeta" },
    h("div", { class: "botones", style: "justify-content:space-between" },
      h("h1", {}, `Junta ${junta.tipo}`),
      h("button", { class: "secundario", onclick: recargar }, "Actualizar"),
    ),
    h("p", {}, `${formatoFecha(junta.fecha)} · ${junta.lugar || "lugar por confirmar"} · convocada por ${junta.convocada_por || "-"}`),
    h("span", { class: "etiqueta " + (junta.abierta ? "abierta" : "cerrada") }, junta.abierta ? "Junta abierta" : "Junta cerrada"),
    soyVecino && junta.abierta
      ? h("p", { class: "ayuda" },
          estoyPresente ? "Estás presente: puedes votar los puntos."
            : heDelegado ? "Has delegado tu voto."
            : "Para votar, el presidente tiene que registrar tu asistencia. Si no vas a ir, puedes delegar tu voto.")
      : null,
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
  bloques.push(asistencia);

  // Orden del día y votaciones
  const orden = h("div", { class: "tarjeta" }, h("h2", {}, "Orden del día y votaciones"));
  junta.puntos.forEach((p, i) => {
    const r = p.resultado;
    const fila = (clave, color) => [
      h("span", {}, ETIQUETAS_SENTIDO[clave]),
      h("div", { class: "barra" }, h("span", { style: `width:${Math.min(r[clave].coeficiente, 100)}%;background:${color}` })),
      h("span", { class: "ayuda", style: "margin:0" }, `${r[clave].votos} voto${r[clave].votos === 1 ? "" : "s"} · ${r[clave].coeficiente} %`),
    ];
    const bloque = h("div", { class: "punto" },
      h("h3", {}, `${i + 1}. ${p.titulo} `,
        h("span", { class: "etiqueta " + (r.aprobado ? "abierta" : "cerrada") },
          junta.abierta ? (r.aprobado ? "va aprobado" : "no aprobado por ahora") : (r.aprobado ? "APROBADO" : "NO APROBADO"))),
      p.descripcion ? h("p", { class: "ayuda" }, p.descripcion) : null,
      h("div", { class: "barras" }, fila("a_favor", "var(--verde)"), fila("en_contra", "var(--rojo)"), fila("abstencion", "var(--gris)")),
    );
    if (junta.abierta && estoyPresente) {
      const titulares = [{ id: yo, nombre: "Mi voto" }, ...meDelegaron.map((d) => ({ id: d.id, nombre: `En nombre de ${d.nombre}` }))];
      for (const t of titulares) {
        if (p.votantes.includes(t.id)) {
          bloque.append(h("p", { class: "ayuda" }, `${t.nombre}: ya votado ✓`));
          continue;
        }
        const votar = (sentido) => async () => {
          const cuerpo = { sentido };
          if (t.id !== yo) cuerpo.en_nombre_de = t.id;
          if (await intentar(() => api("juntas", `/juntas/${id}/puntos/${p.id}/votos`, { metodo: "POST", cuerpo }), "Voto registrado")) recargar();
        };
        bloque.append(h("div", { class: "botones" },
          h("span", { class: "ayuda", style: "margin:6px 6px 0 0" }, `${t.nombre}:`),
          h("button", { class: "favor pequeno", onclick: votar("a_favor") }, "A favor"),
          h("button", { class: "contra pequeno", onclick: votar("en_contra") }, "En contra"),
          h("button", { class: "abstencion pequeno", onclick: votar("abstencion") }, "Abstención"),
        ));
      }
    }
    orden.append(bloque);
  });
  bloques.push(orden);

  // Acta
  if (junta.tiene_acta) {
    let acta;
    if (await intentar(async () => { acta = await api("juntas", `/juntas/${id}/acta`); })) {
      bloques.push(h("div", { class: "tarjeta" },
        h("div", { class: "botones", style: "justify-content:space-between" },
          h("h2", {}, "Acta"),
          h("button", { class: "ambar", onclick: () => descargarPdf(id) }, "Descargar PDF"),
        ),
        h("pre", { class: "acta" }, acta.contenido),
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
