// Panel TermoRack: refresca el estado cada 3 s, dibuja la tendencia y maneja el chat.
const ETIQUETAS = { normal: "Normal", en_riesgo: "En riesgo", alerta: "Alerta", critico: "Crítico", sin_datos: "Sin datos" };
const $ = (sel) => document.querySelector(sel);
let threadId = null;
let historiales = {};

const num = (v, d = 1) => (v === null || v === undefined ? "–" : Number(v).toFixed(d).replace(".", ","));
const escapar = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const hora = (iso) => (iso ? iso.slice(11, 19) : "–");

async function pedir(url, opciones) {
  const r = await fetch(url, opciones);
  const datos = await r.json();
  if (!r.ok) throw new Error(datos.error || `HTTP ${r.status}`);
  return datos;
}

// ---------------------------------------------------------------- estado de la sala
async function refrescarEstado() {
  try {
    const sala = await pedir("/panel/estado");
    const general = $("#estado-general");
    general.dataset.estado = sala.estado_general;
    $("#estado-general-texto").textContent = `Sala: ${ETIQUETAS[sala.estado_general] || sala.estado_general}`;
    $("#actualizado").textContent = `Actualizado ${hora(sala.actualizado)}`;
    $("#modo-actual").textContent = `Actual: ${sala.modo_simulacion}`;
    document.querySelectorAll(".botones button").forEach((b) => b.classList.toggle("activo", b.dataset.modo === sala.modo_simulacion));
    pintarRacks(sala.racks);
  } catch (e) {
    $("#estado-general").dataset.estado = "sin_datos";
    $("#estado-general-texto").textContent = "API no disponible";
  }
}

const enMin = (m) => (m < 0.5 ? "en menos de 1 min" : `en ~${num(m)} min`);

function prediccion(r) {
  if (r.estado === "sin_datos") return "El sensor no reporta hace más de 30 s";
  if (r.minutos_para_alerta !== null && (r.estado === "normal" || r.estado === "en_riesgo"))
    return `Llegaría a 27 °C ${enMin(r.minutos_para_alerta)}`;
  if (r.minutos_para_critico !== null && r.estado === "alerta") return `Llegaría a 32 °C ${enMin(r.minutos_para_critico)}`;
  if (r.estado === "critico") return "Fuera del rango permitido por ASHRAE";
  if (r.estado === "alerta")
    return r.tendencia === "bajando" ? "Bajando: volviendo al rango recomendado" : "Fuera del rango recomendado (más de 27 °C)";
  if (r.tendencia === "bajando") return "Dentro del rango recomendado y bajando";
  return "Estable dentro del rango recomendado";
}

function pintarRacks(racks) {
  const cont = $("#racks");
  if (!racks.length) {
    cont.innerHTML = '<p class="vacio">Esperando lecturas de los sensores IoT...</p>';
    return;
  }
  cont.innerHTML = racks.map((r) => `
    <article class="rack" data-estado="${r.estado}">
      <div class="rack-cab">
        <div><h3>${escapar(r.rack_id)}</h3><span class="nombre">${escapar(r.nombre)}</span></div>
        <span class="chip">${ETIQUETAS[r.estado] || r.estado}</span>
      </div>
      <div class="temp">${num(r.temperatura)}<small> °C</small></div>
      <div class="datos">
        <span>Humedad ${num(r.humedad)} %</span>
        <span>Tendencia ${r.tendencia} (${r.pendiente_c_min > 0 ? "+" : ""}${num(r.pendiente_c_min, 2)} °C/min)</span>
      </div>
      <div class="pred">${prediccion(r)}</div>
      ${sparkline(historiales[r.rack_id] || [])}
      ${r.incidente_abierto ? `<div class="inc">Incidente #${r.incidente_abierto} abierto</div>` : ""}
    </article>`).join("");
}

// Mini gráfico de los últimos 10 minutos con las bandas de 27 y 32 °C
function sparkline(puntos) {
  const W = 260, H = 64;
  if (puntos.length < 2) return `<svg class="spark" viewBox="0 0 ${W} ${H}"></svg>`;
  const temps = puntos.map((p) => p.temperatura);
  const min = Math.min(18, ...temps) - 1, max = Math.max(34, ...temps) + 1;
  const y = (t) => H - ((t - min) / (max - min)) * H;
  const x = (i) => (i / (puntos.length - 1)) * W;
  const linea = temps.map((t, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(t).toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-label="Temperatura últimos 10 minutos">
    <line x1="0" x2="${W}" y1="${y(27)}" y2="${y(27)}" class="umbral-alerta"/>
    <line x1="0" x2="${W}" y1="${y(32)}" y2="${y(32)}" class="umbral-critico"/>
    <path d="${linea}" class="serie"/>
  </svg>`;
}

async function refrescarHistoriales() {
  for (const id of ["rack-01", "rack-02", "rack-03"]) {
    try { historiales[id] = (await pedir(`/panel/historial/${id}?minutos=10`)).puntos; } catch (e) { /* rack sin datos */ }
  }
}

async function refrescarIncidentes() {
  try {
    const { incidentes } = await pedir("/panel/incidentes");
    $("#incidentes").innerHTML = incidentes.length ? incidentes.map((i) => `
      <tr data-estado="${i.nivel}">
        <td>${i.id}</td><td>${escapar(i.rack_id)}</td>
        <td><span class="chip">${ETIQUETAS[i.nivel]}</span></td>
        <td>${hora(i.inicio)}</td><td>${num(i.duracion_min)} min${i.estado === "abierto" ? " (en curso)" : ""}</td>
        <td>${num(i.temp_max)} °C</td><td>${escapar(i.ticket_id || "–")}</td>
        <td><button class="mini" data-informe="${i.id}">Informe IA</button></td>
      </tr>`).join("") : '<tr><td colspan="8" class="vacio">Sin incidentes</td></tr>';
  } catch (e) { /* se reintenta en el siguiente ciclo */ }
}

// ---------------------------------------------------------------- escenarios
document.querySelectorAll(".botones button").forEach((b) =>
  b.addEventListener("click", async () => {
    try {
      await pedir("/panel/simulacion", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ modo: b.dataset.modo }) });
      $("#modo-actual").textContent = `Cambiando a: ${b.dataset.modo}...`;
    } catch (e) { alertaChat(`No se pudo cambiar el escenario: ${e.message}`); }
  }));

// ---------------------------------------------------------------- chat
function formatear(texto) {
  return escapar(texto)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .split("\n")
    .map((l) => (/^\s*[-*]\s+/.test(l) ? `<li>${l.replace(/^\s*[-*]\s+/, "")}</li>` : l ? `<p>${l}</p>` : ""))
    .join("")
    .replace(/(<li>.*?<\/li>)+/g, (m) => `<ul>${m}</ul>`);
}

function agregar(clase, html) {
  const div = document.createElement("div");
  div.className = `msg ${clase}`;
  div.innerHTML = html;
  $("#mensajes").appendChild(div);
  $("#mensajes").scrollTop = $("#mensajes").scrollHeight;
  return div;
}
const alertaChat = (t) => agregar("error", escapar(t));

async function enviar(texto) {
  if (!texto.trim()) return;
  agregar("usuario", escapar(texto));
  const espera = agregar("bot pensando", "Consultando sensores y pensando...");
  $("#enviar").disabled = true;
  try {
    const r = await pedir("/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mensaje: texto, thread_id: threadId }) });
    threadId = r.thread_id;
    const herramientas = r.acciones.map((a) => `<span class="tool ${a.ok ? "" : "fallo"}">${escapar(a.herramienta)}</span>`).join("");
    espera.className = "msg bot";
    espera.innerHTML = (herramientas ? `<div class="tools">${herramientas}</div>` : "") + formatear(r.respuesta) +
      (r.aviso ? `<div class="aviso-ia">${escapar(r.aviso)}</div>` : "");
    refrescarIncidentes();
  } catch (e) {
    espera.remove();
    alertaChat(`Error: ${e.message}`);
  } finally {
    $("#enviar").disabled = false;
  }
}

$("#form-chat").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const t = $("#texto").value;
  $("#texto").value = "";
  enviar(t);
});
document.querySelectorAll("#sugerencias button").forEach((b) => b.addEventListener("click", () => enviar(b.textContent)));
document.addEventListener("click", (ev) => {
  const id = ev.target.dataset && ev.target.dataset.informe;
  if (id) enviar(`Genera el informe del incidente #${id}`);
});

// ---------------------------------------------------------------- ciclo
refrescarHistoriales().then(refrescarEstado);
refrescarIncidentes();
setInterval(refrescarEstado, 3000);
setInterval(refrescarHistoriales, 5000);
setInterval(refrescarIncidentes, 6000);
