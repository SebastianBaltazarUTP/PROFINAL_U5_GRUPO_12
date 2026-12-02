"""
Pruebas del asistente con la API real de TermoRack corriendo en memoria
(sin Docker, sin MQTT y sin API key de OpenAI).
"""
import io
import json
from contextlib import redirect_stdout
from types import SimpleNamespace

import pytest

from asistente import Asistente, RunStatus
from backends import SimuladoBackend
from backends.openai_backend import OpenAIBackend, recortar_historial
from cliente_api import ErrorAPI
from herramientas.esquemas import HERRAMIENTAS
from herramientas.funciones import Herramientas, validar_argumentos
from system_prompt import construir_prompt
from termorack_api.almacen import Almacen
from termorack_api.servicio import ServicioSala
from termorack_api.web import crear_app as crear_api
import app as web


class ClienteEnMemoria:
    """Mismo contrato que ClienteTermoRack, pero llama a la API Flask en memoria."""

    def __init__(self, api):
        self.api = api.test_client()

    def _r(self, resp):
        datos = resp.get_json()
        if resp.status_code >= 400:
            raise ErrorAPI(f"La API respondió {resp.status_code}: {datos.get('error')}")
        return datos

    def get(self, ruta):
        return self._r(self.api.get(ruta))

    def post(self, ruta, cuerpo):
        return self._r(self.api.post(ruta, json=cuerpo))


@pytest.fixture
def sala():
    reloj = SimpleNamespace(t=1_764_000_000.0)
    servicio = ServicioSala(Almacen(":memory:"), reloj=lambda: reloj.t)
    cliente = ClienteEnMemoria(crear_api(servicio, publicar_modo=lambda m: True))

    fondo = {"rack-01": ("Servidores web", 22.0), "rack-03": ("Almacenamiento", 22.4)}

    def cargar(rack_id, nombre, temps):
        """Carga lecturas de un rack; los demás siguen reportando en paralelo (como el nodo real)."""
        for t in temps:
            reloj.t += 5
            servicio.procesar_lectura({"rack_id": rack_id, "nombre": nombre, "temperatura": t, "humedad": 44})
            for otro, (nom, temp) in fondo.items():
                if otro != rack_id:
                    servicio.procesar_lectura({"rack_id": otro, "nombre": nom, "temperatura": temp, "humedad": 45})

    cargar("rack-01", "Servidores web", [22.0] * 12)
    return servicio, cliente, cargar


def preguntar(asistente, texto, thread_id=None):
    with redirect_stdout(io.StringIO()):
        return asistente.enviar(texto, thread_id)


def test_estado_normal(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23.0] * 12)
    a = Asistente(SimuladoBackend(), Herramientas(cliente))
    r = preguntar(a, "¿Cómo está la sala?")
    assert r["respuesta"].startswith("La sala está NORMAL")
    assert [x["herramienta"] for x in r["acciones"]] == ["obtener_estado_sala"]
    assert r["estados"] == ["queued", "in_progress", "requires_action", "in_progress", "completed"]


def test_detecta_rack_en_alerta_y_crea_ticket_sin_duplicar(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23, 24, 25.5, 27, 28.5, 30, 33])
    a = Asistente(SimuladoBackend(), Herramientas(cliente))

    r = preguntar(a, "¿Qué rack está en riesgo?")
    assert "CRÍTICO" in r["respuesta"] and "rack-02" in r["respuesta"]

    r = preguntar(a, "Crea un ticket para el incidente", r["thread_id"])
    assert [x["herramienta"] for x in r["acciones"]] == ["listar_incidentes", "crear_ticket_en_jira"]
    assert "INFRA-140" in r["respuesta"]
    assert cliente.get("/api/incidentes/1")["ticket_id"] == "INFRA-140"

    r = preguntar(a, "Crea un ticket para el incidente")
    assert "ya tienen ticket" in r["respuesta"]


def test_informe_e_historial(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23, 26, 28, 29.5])
    a = Asistente(SimuladoBackend(), Herramientas(cliente))
    r = preguntar(a, "Genera el informe del incidente #1")
    assert "Informe del incidente #1" in r["respuesta"] and "7) Ticket asociado" in r["respuesta"]
    r = preguntar(a, "Historial de la base de datos en los últimos 15 minutos")
    assert "rack-02" in r["respuesta"] and "Máxima: 29,5 °C" in r["respuesta"]
    r = preguntar(a, "dame el historial de los últimos 5 minutos")   # sin rack: elige el más afectado
    assert [x["herramienta"] for x in r["acciones"]] == ["obtener_estado_sala", "obtener_historial_rack"]


def test_validacion_de_argumentos_en_codigo(sala):
    _, cliente, _ = sala
    h = Herramientas(cliente)
    assert "Argumentos inválidos" in h.ejecutar("obtener_historial_rack", {"rack_id": "rack-09"})["error"]
    assert "Argumentos inválidos" in h.ejecutar("crear_ticket_en_jira", {"titulo": "x"})["error"]
    assert h.ejecutar("borrar_todo", {})["ok"] is False
    assert h.ejecutar("agendar_mantenimiento", {"titulo": "x", "fecha_sugerida": "2020-01-01"})["ok"] is False
    assert validar_argumentos("listar_incidentes", {"limite": 5.0}) == []


def test_api_caida_no_rompe_el_asistente():
    class ClienteCaido:
        def get(self, ruta):
            raise ErrorAPI("No se pudo conectar con la API de TermoRack")
    r = preguntar(Asistente(SimuladoBackend(), Herramientas(ClienteCaido())), "estado de la sala")
    assert "No pude completar la consulta" in r["respuesta"]


# ----------------------------------------------------------------- OpenAI
def _tool_call(id_, nombre, args):
    return SimpleNamespace(id=id_, function=SimpleNamespace(name=nombre, arguments=json.dumps(args)))


class OpenAIFalso:
    """Imita client.chat.completions.create: primero pide una herramienta y luego responde."""

    def __init__(self, guion):
        self.guion = list(guion)
        self.llamadas = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.llamadas.append(kwargs)
        paso = self.guion.pop(0)
        if isinstance(paso, Exception):
            raise paso
        mensaje = SimpleNamespace(content=paso.get("texto"), tool_calls=paso.get("tools"))
        return SimpleNamespace(choices=[SimpleNamespace(message=mensaje)])


def test_backend_openai_ciclo_requires_action(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23.0] * 12)
    falso = OpenAIFalso([
        {"tools": [_tool_call("call_1", "obtener_estado_sala", {})]},
        {"texto": "La sala está NORMAL."},
    ])
    backend = OpenAIBackend("sk-test", "gpt-4o-mini", HERRAMIENTAS, construir_prompt, cliente=falso)
    r = preguntar(Asistente(backend, Herramientas(cliente)), "¿cómo está la sala?")
    assert r["respuesta"] == "La sala está NORMAL." and r["backend"] == "openai"

    segunda = falso.llamadas[1]["messages"]
    assert segunda[0]["role"] == "system" and "ASHRAE" in segunda[0]["content"]
    assert segunda[2]["tool_calls"][0]["id"] == "call_1"
    assert segunda[3]["role"] == "tool" and segunda[3]["tool_call_id"] == "call_1"
    assert json.loads(segunda[3]["content"])["racks"][1]["rack_id"] == "rack-02"
    assert falso.llamadas[0]["temperature"] == 0.2 and falso.llamadas[0]["tools"] == HERRAMIENTAS


def test_si_openai_falla_responde_el_modo_simulado(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23.0] * 12)
    falso = OpenAIFalso([
        {"tools": [_tool_call("call_1", "obtener_estado_sala", {})]},
        RuntimeError("insufficient_quota"),
    ])
    backend = OpenAIBackend("sk-test", "gpt-5-nano", HERRAMIENTAS, construir_prompt, cliente=falso)
    a = Asistente(backend, Herramientas(cliente), respaldo=SimuladoBackend())
    r = preguntar(a, "¿Cómo está la sala?")
    assert r["backend"] == "simulado" and "modo simulado" in r["aviso"]
    assert "temperature" not in falso.llamadas[0]                 # modelos de razonamiento: sin temperature
    thread = a.obtener_thread(r["thread_id"])
    assert thread.historiales["openai"] == []                    # se revirtió el Run fallido


def test_recorte_de_historial_no_separa_tool_calls():
    h = []
    for i in range(30):
        h += [{"role": "user", "content": str(i)}, {"role": "assistant", "tool_calls": []},
              {"role": "tool", "content": "{}"}]
    recortado = recortar_historial(h, 40)
    assert recortado[0]["role"] == "user" and len(recortado) <= 40


def test_panel_web_y_chat(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23.0] * 12)
    flask_app = web.crear_app(Asistente(SimuladoBackend(), Herramientas(cliente)), cliente)
    c = flask_app.test_client()
    assert "TermoRack" in c.get("/").get_data(as_text=True)
    assert c.get("/health").get_json()["backend"] == "simulado"
    assert len(c.get("/panel/estado").get_json()["racks"]) == 3
    assert c.get("/panel/historial/rack-02?minutos=10").status_code == 200
    assert c.get("/panel/historial/../../x").status_code in (400, 404)
    assert c.post("/panel/simulacion", json={"modo": "falla_aire"}).get_json()["ok"] is True
    assert c.post("/chat", json={"mensaje": ""}).status_code == 400
    r = c.post("/chat", json={"mensaje": "¿Cómo está la sala?"}).get_json()
    assert r["estados"][-1] == RunStatus.COMPLETED.value and r["thread_id"]


def test_construir_asistente_sin_key_usa_simulado(monkeypatch, sala):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("MODO_IA", "auto")
    assert web.construir_asistente(sala[1]).backend.nombre == "simulado"


def test_el_aviso_nunca_muestra_la_api_key(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23.0] * 12)
    falso = OpenAIFalso([RuntimeError("Incorrect API key provided: sk-abcd1234efgh5678ijkl")])
    backend = OpenAIBackend("sk-test", "gpt-4o-mini", HERRAMIENTAS, construir_prompt, cliente=falso)
    r = preguntar(Asistente(backend, Herramientas(cliente), respaldo=SimuladoBackend()), "estado de la sala")
    assert "Incorrect API key" in r["aviso"] and "abcd1234" not in r["aviso"] and "sk-****" in r["aviso"]


class MensajeConExtras(SimpleNamespace):
    """Imita un mensaje del SDK (pydantic) con campos extra, como la firma de Gemini 3."""

    def model_dump(self, exclude_none=True):
        return {"role": "assistant", "content": None, "refusal": None, "annotations": [],
                "tool_calls": [{"id": "call_g", "type": "function",
                                "function": {"name": "obtener_estado_sala", "arguments": "{}"},
                                "extra_content": {"google": {"thought_signature": "firma-123"}}}]}


def test_se_reenvia_la_firma_de_razonamiento_de_gemini(sala):
    _, cliente, cargar = sala
    cargar("rack-02", "Base de datos", [23.0] * 12)
    llamadas = []

    def create(**kwargs):
        llamadas.append(kwargs)
        if len(llamadas) == 1:
            m = MensajeConExtras(content=None, tool_calls=[_tool_call("call_g", "obtener_estado_sala", {})])
        else:
            m = SimpleNamespace(content="Todo normal.", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=m)])

    falso = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    backend = OpenAIBackend("k", "gemini-3.1-flash-lite", HERRAMIENTAS, construir_prompt, cliente=falso)
    r = preguntar(Asistente(backend, Herramientas(cliente)), "¿cómo está la sala?")
    assert r["respuesta"] == "Todo normal."
    enviado = llamadas[1]["messages"][2]
    assert enviado["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "firma-123"
    assert "annotations" not in enviado and "refusal" not in enviado and enviado["content"] == ""
