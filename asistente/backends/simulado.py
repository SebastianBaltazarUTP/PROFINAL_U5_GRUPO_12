"""
Backend SIMULADO (sin API key ni internet), heredado de la TA2.

Imita al modelo con reglas en Python para demostrar el ciclo completo del Run
(requires_action incluido) si no hay saldo en OpenAI o falla la conexión el
día de la demo. NO es IA real: reconoce intenciones con palabras clave, pero
sí consulta los datos IoT reales a través de las mismas herramientas.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

from .base import Backend, LlamadaFuncion, RespuestaModelo

NOMBRES_RACK = {"rack-01": "Servidores web", "rack-02": "Base de datos", "rack-03": "Almacenamiento"}
PRIORIDAD = {"critico": "Urgente", "alerta": "Alta", "en_riesgo": "Media"}
GRAVEDAD = {"critico": 4, "alerta": 3, "en_riesgo": 2, "sin_datos": 1, "normal": 0}
ETIQUETA = {"normal": "NORMAL", "en_riesgo": "EN RIESGO", "alerta": "ALERTA", "critico": "CRÍTICO",
            "sin_datos": "SIN DATOS"}


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def detectar_rack(texto: str) -> str | None:
    t = _normalizar(texto)
    m = re.search(r"rack[\s\-_#]*0?([123])\b", t)
    if m:
        return f"rack-0{m.group(1)}"
    for rack_id, clave in (("rack-01", "web"), ("rack-02", "base de datos"), ("rack-03", "almacenamiento")):
        if clave in t:
            return rack_id
    return None


def detectar_intencion(texto: str) -> str:
    t = _normalizar(texto)
    if re.search(r"ticket|jira", t):
        return "ticket"
    if re.search(r"mantenimiento|agenda|programa|revision tecnica", t):
        return "mantenimiento"
    if re.search(r"informe|reporte|incidente", t):
        return "incidentes"
    if re.search(r"historial|ultim[oa]s? \d+|minutos|hace|maxim|promedio|pasad", t):
        return "historial"
    if re.search(r"estado|como esta|temperatura|sala|rack|riesgo|alerta|critic|resumen|humedad|calor", t):
        return "estado"
    return "ayuda"


def _f(valor) -> str:
    return "s/d" if valor is None else f"{valor:.1f}".replace(".", ",")


def _en_min(m: float) -> str:
    return "en menos de 1 min" if m < 0.5 else f"en ~{_f(m)} min"


def _linea_rack(r: dict) -> str:
    texto = (f"- {r['rack_id']} ({r['nombre']}): {_f(r['temperatura'])} °C, humedad {_f(r.get('humedad'))} %, "
             f"{ETIQUETA.get(r['estado'], r['estado'])}, tendencia {r['tendencia']}")
    if r.get("minutos_para_alerta") is not None and r["estado"] in ("normal", "en_riesgo"):
        texto += f"; superaría 27 °C {_en_min(r['minutos_para_alerta'])}"
    if r.get("minutos_para_critico") is not None and r["estado"] == "alerta":
        texto += f"; superaría 32 °C {_en_min(r['minutos_para_critico'])}"
    if r.get("incidente_abierto"):
        texto += f" (incidente #{r['incidente_abierto']} abierto)"
    return texto


def _causa_probable(racks_afectados: int) -> str:
    if racks_afectados >= 2:
        return "falla de climatización de la sala (varios racks suben a la vez)"
    return "sobrecarga o falla de ventilación del rack (solo sube un rack)"


class SimuladoBackend(Backend):
    nombre = "simulado"
    modelo = "reglas locales"

    def _historial(self, thread) -> list[dict]:
        return thread.historiales.setdefault(self.nombre, [])

    def enviar_mensaje(self, thread, texto_usuario: str) -> RespuestaModelo:
        ctx = {"texto": texto_usuario, "intencion": detectar_intencion(texto_usuario),
               "rack": detectar_rack(texto_usuario), "paso": 0}
        m = re.search(r"(\d+)\s*(min|minutos|h|hora|horas)\b", _normalizar(texto_usuario))
        ctx["minutos"] = (int(m.group(1)) * (60 if m.group(2).startswith("h") else 1)) if m else 30
        self._historial(thread).append(ctx)

        i = ctx["intencion"]
        if i == "estado":
            return self._pedir("obtener_estado_sala", {})
        if i == "historial":
            if ctx["rack"] is None:
                return self._pedir("obtener_estado_sala", {})   # primero ver qué rack está peor
            return self._pedir("obtener_historial_rack", {"rack_id": ctx["rack"], "minutos": ctx["minutos"]})
        if i == "incidentes":
            m_id = re.search(r"#\s*(\d+)|incidente\s+(\d+)", _normalizar(texto_usuario))
            ctx["incidente_id"] = int(m_id.group(1) or m_id.group(2)) if m_id else None
            pide_todos = ctx["incidente_id"] or re.search(r"todos|cerrad|historial", _normalizar(texto_usuario))
            estado = "todos" if pide_todos else "abierto"
            ctx["filtro"] = estado
            return self._pedir("listar_incidentes", {"estado": estado, "limite": 50 if ctx["incidente_id"] else 5})
        if i == "ticket":
            return self._pedir("listar_incidentes", {"estado": "abierto", "limite": 10})
        if i == "mantenimiento":
            manana = (date.today() + timedelta(days=1)).isoformat()
            return self._pedir("agendar_mantenimiento", {
                "titulo": "Revisión preventiva del aire acondicionado de precisión y flujo de aire de los racks",
                "fecha_sugerida": manana, "duracion_minutos": 90,
                "agenda": "Revisar filtros y refrigerante del aire acondicionado, ventiladores de los racks y "
                          "calibración de los sensores DHT22."})
        return RespuestaModelo(texto=(
            "Soy TermoRack Assistant (modo simulado, sin OpenAI). Puedo ayudarte con:\n"
            "- Estado actual de la sala: \"¿Cómo está la sala?\"\n"
            "- Historial de un rack: \"Historial del rack 2 en los últimos 15 minutos\"\n"
            "- Incidentes e informes: \"Genera el informe del incidente abierto\"\n"
            "- Tickets: \"Crea un ticket para el incidente\"\n"
            "- Mantenimiento: \"Agenda un mantenimiento preventivo\""))

    @staticmethod
    def _pedir(nombre: str, args: dict) -> RespuestaModelo:
        return RespuestaModelo(llamadas=[LlamadaFuncion(nombre, args, id=f"sim-{nombre}")])

    def enviar_resultados(self, thread, resultados) -> RespuestaModelo:
        ctx = self._historial(thread)[-1]
        ctx["paso"] += 1
        llamada, resultado = resultados[-1]
        if not resultado.get("ok", False):
            return RespuestaModelo(texto=f"No pude completar la consulta: {resultado.get('error', 'error desconocido')}.")

        if llamada.nombre == "obtener_estado_sala":
            if ctx["intencion"] == "historial":   # no dijo el rack: usar el más afectado
                peor = max(resultado["racks"], key=lambda r: (GRAVEDAD.get(r["estado"], 0), r["temperatura"] or 0))
                ctx["rack"] = peor["rack_id"]
                return self._pedir("obtener_historial_rack", {"rack_id": peor["rack_id"], "minutos": ctx["minutos"]})
            return RespuestaModelo(texto=self._texto_estado(resultado))
        if llamada.nombre == "obtener_historial_rack":
            return RespuestaModelo(texto=self._texto_historial(resultado))
        if llamada.nombre == "listar_incidentes":
            if ctx["intencion"] == "ticket":
                return self._decidir_ticket(resultado["incidentes"])
            incidentes = resultado["incidentes"]
            if ctx.get("incidente_id"):
                elegido = [i for i in incidentes if i["id"] == ctx["incidente_id"]]
                if not elegido:
                    return RespuestaModelo(texto=f"No encontré el incidente #{ctx['incidente_id']}.")
                incidentes = elegido
            return RespuestaModelo(texto=self._texto_incidentes(incidentes, ctx.get("filtro", "abierto"),
                                                                resultado["incidentes"]))
        if llamada.nombre == "crear_ticket_en_jira":
            return RespuestaModelo(texto=(
                f"Ticket creado para el incidente #{resultado['incidente_vinculado']}.\n\n"
                f"Acciones ya registradas:\n- {resultado['ticket_id']} en Jira (prioridad {resultado['prioridad']}), "
                f"vinculado al incidente #{resultado['incidente_vinculado']}.\n\n"
                "Requiere confirmación humana:\n- Asignar un técnico y validar la causa en sitio."))
        if llamada.nombre == "agendar_mantenimiento":
            return RespuestaModelo(texto=(
                f"Mantenimiento preventivo propuesto para el {resultado['fecha']} ({resultado['duracion_minutos']} min).\n\n"
                f"Acciones ya registradas:\n- Evento TENTATIVO \"{resultado['titulo']}\" en Google Calendar.\n\n"
                "Requiere confirmación humana:\n- Confirmar la fecha y enviar las invitaciones."))
        return RespuestaModelo(texto="Consulta completada.")

    # ------------------------------------------------------------ redacción
    @staticmethod
    def _texto_estado(sala: dict) -> str:
        racks = sala["racks"]
        if not racks:
            return "Todavía no hay lecturas de los sensores. Verifica que el nodo IoT esté publicando."
        general = sala["estado_general"]
        peores = [r for r in racks if r["estado"] != "normal"]
        if not peores:
            cabecera = f"La sala está NORMAL: los {len(racks)} racks están dentro del rango recomendado (18 a 27 °C)."
        else:
            p = max(peores, key=lambda r: (GRAVEDAD.get(r["estado"], 0), r["temperatura"] or 0))
            cabecera = (f"La sala está en {ETIQUETA[general]}: el {p['rack_id']} ({p['nombre']}) "
                        f"está a {_f(p['temperatura'])} °C y {p['tendencia']}.")
        lineas = [cabecera, ""] + [_linea_rack(r) for r in racks]
        calientes = [r for r in peores if r["estado"] != "sin_datos"]
        if calientes:
            subiendo = [r for r in racks if r["tendencia"] == "subiendo" and r["estado"] != "sin_datos"]
            lineas += ["", f"Causa probable: {_causa_probable(len(subiendo) or len(calientes))}."]
        elif peores:
            lineas += ["", "Causa probable: falla del sensor o de la red (hay racks sin lecturas recientes)."]
        if peores:
            if any(r["estado"] == "critico" for r in racks):
                lineas += ["", "Requiere confirmación humana:",
                           "- Revisar el aire acondicionado y, si no se recupera, evaluar migrar cargas."]
        return "\n".join(lineas)

    @staticmethod
    def _texto_historial(datos: dict) -> str:
        r = datos.get("resumen")
        nombre = NOMBRES_RACK.get(datos["rack_id"], datos["rack_id"])
        if not r:
            return f"No hay lecturas del {datos['rack_id']} en los últimos {datos['minutos']:.0f} minutos."
        return (f"Historial del {datos['rack_id']} ({nombre}) en los últimos {datos['minutos']:.0f} minutos:\n\n"
                f"- Mínima: {_f(r['minima'])} °C\n- Máxima: {_f(r['maxima'])} °C\n"
                f"- Promedio: {_f(r['promedio'])} °C\n- Última: {_f(r['ultima'])} °C\n"
                f"- Tiempo fuera del rango recomendado: {_f(r['minutos_fuera_de_rango'])} min "
                f"({r['cantidad_lecturas']} lecturas)")

    @staticmethod
    def _texto_incidentes(incidentes: list[dict], filtro: str, todos: list[dict] | None = None) -> str:
        if not incidentes:
            return "No hay incidentes abiertos. La sala no registra desviaciones en este momento." \
                if filtro == "abierto" else "No hay incidentes registrados."
        # El más grave primero (abiertos, crítico antes que alerta, luego mayor temperatura máxima)
        incidentes = sorted(incidentes, key=lambda i: (i["estado"] == "abierto", GRAVEDAD.get(i["nivel"], 0),
                                                       i["temp_max"]), reverse=True)
        inc = incidentes[0]
        # Racks con incidentes que se cruzan en el tiempo con este (pista de la causa)
        fin = inc["fin"] or "9999"
        simultaneos = len({i["rack_id"] for i in (todos or incidentes)
                           if i["inicio"] <= fin and (i["fin"] or "9999") >= inc["inicio"]})
        ticket = inc["ticket_id"] or 'Sin ticket. Pídeme "crea un ticket" para registrarlo.'
        partes = [
            f"Informe del incidente #{inc['id']} - {inc['rack_id']} ({inc['rack_nombre']})", "",
            "1) Resumen",
            f"- El {inc['rack_id']} superó el rango recomendado y llegó a nivel {ETIQUETA[inc['nivel']]}.", "",
            "2) Línea de tiempo",
            f"- Inicio: {inc['inicio']}",
            f"- Fin: {inc['fin'] or 'en curso'} (duración {_f(inc['duracion_min'])} min)", "",
            "3) Datos",
            f"- Temperatura al abrir el incidente: {_f(inc['temp_inicio'])} °C",
            f"- Temperatura máxima: {_f(inc['temp_max'])} °C", "",
            "4) Causa probable",
            f"- {_causa_probable(simultaneos).capitalize()}.", "",
            "5) Acciones inmediatas",
            "- Verificar el aire acondicionado de precisión y las puertas de la sala.",
            "- Revisar ventiladores y obstrucciones del flujo de aire del rack.", "",
            "6) Acciones preventivas",
            "- Mantenimiento preventivo del aire acondicionado y alarmas de tendencia como la de TermoRack.", "",
            "7) Ticket asociado",
            f"- {ticket}",
        ]
        if len(incidentes) > 1:
            partes += ["", f"Hay {len(incidentes) - 1} incidente(s) más en la lista: "
                       + ", ".join(f"#{i['id']} ({i['rack_id']})" for i in incidentes[1:])]
        return "\n".join(partes)

    def _decidir_ticket(self, incidentes: list[dict]) -> RespuestaModelo:
        sin_ticket = [i for i in incidentes if not i.get("ticket_id")]
        if not incidentes:
            return RespuestaModelo(texto="No hay incidentes abiertos, así que no creé ningún ticket.")
        if not sin_ticket:
            return RespuestaModelo(texto="Todos los incidentes abiertos ya tienen ticket: "
                                   + ", ".join(f"#{i['id']} -> {i['ticket_id']}" for i in incidentes))
        inc = max(sin_ticket, key=lambda i: (GRAVEDAD.get(i["nivel"], 0), i["temp_max"]))
        return self._pedir("crear_ticket_en_jira", {
            "proyecto_key": "INFRA",
            "titulo": f"{inc['rack_id']} ({inc['rack_nombre']}) en {ETIQUETA[inc['nivel']]} - máx. {_f(inc['temp_max'])} °C",
            "descripcion": (f"Incidente #{inc['id']} detectado por TermoRack el {inc['inicio']}. "
                            f"Temperatura inicial {_f(inc['temp_inicio'])} °C, máxima {_f(inc['temp_max'])} °C, "
                            f"duración {_f(inc['duracion_min'])} min. Revisar climatización y ventilación del rack."),
            "prioridad": PRIORIDAD.get(inc["nivel"], "Alta"),
            "rack_id": inc["rack_id"],
            "incidente_id": inc["id"],
        })
