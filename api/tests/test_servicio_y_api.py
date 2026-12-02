"""Pruebas del servicio (incidentes) y de los endpoints REST, sin broker MQTT."""
import pytest

from termorack_api.almacen import Almacen
from termorack_api.servicio import LecturaInvalida, ServicioSala
from termorack_api.web import crear_app


class Reloj:
    def __init__(self):
        self.t = 1_764_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def entorno():
    reloj = Reloj()
    eventos = []
    servicio = ServicioSala(Almacen(":memory:"), notificar=eventos.append, reloj=reloj)
    modos_publicados = []

    def publicar(modo):
        modos_publicados.append(modo)
        return True

    app = crear_app(servicio, publicar_modo=publicar, estado_mqtt=lambda: True)
    return servicio, reloj, eventos, app.test_client(), modos_publicados


def cargar(servicio, reloj, rack_id, temps, nombre="Base de datos"):
    for temp in temps:
        reloj.t += 5
        servicio.procesar_lectura({"rack_id": rack_id, "nombre": nombre, "temperatura": temp,
                                   "humedad": 45, "modo": "normal"})


def test_ciclo_de_vida_de_un_incidente(entorno):
    servicio, reloj, eventos, _, _ = entorno
    cargar(servicio, reloj, "rack-02", [23, 24, 26, 28, 30, 33, 34])
    abiertos = servicio.incidentes("abierto")
    assert len(abiertos) == 1
    inc = abiertos[0]
    assert inc["rack_id"] == "rack-02" and inc["nivel"] == "critico" and inc["temp_max"] == 34
    assert [e["evento"] for e in eventos] == ["incidente_abierto", "incidente_escalado"]

    cargar(servicio, reloj, "rack-02", [27.0])          # aún no baja de 26,5 °C (histéresis)
    assert servicio.incidentes("abierto")
    cargar(servicio, reloj, "rack-02", [25.0])
    cerrado = servicio.incidente(inc["id"])
    assert cerrado["estado"] == "cerrado" and cerrado["fin"] is not None
    assert eventos[-1]["evento"] == "incidente_cerrado"


def test_lectura_invalida(entorno):
    servicio = entorno[0]
    with pytest.raises(LecturaInvalida):
        servicio.procesar_lectura({"rack_id": "rack-01"})
    with pytest.raises(LecturaInvalida):
        servicio.procesar_lectura({"rack_id": "rack-01", "temperatura": 500})


def test_endpoints_principales(entorno):
    servicio, reloj, _, cliente, _ = entorno
    cargar(servicio, reloj, "rack-01", [22, 22.1, 22.2], nombre="Servidores web")
    cargar(servicio, reloj, "rack-02", [23, 25, 27.5, 29])

    sala = cliente.get("/api/racks").get_json()
    assert [r["rack_id"] for r in sala["racks"]] == ["rack-01", "rack-02"]
    assert sala["estado_general"] == "alerta"
    assert sala["umbrales"]["recomendado_max"] == 27.0

    rack = cliente.get("/api/racks/rack-02").get_json()
    assert rack["nombre"] == "Base de datos" and rack["incidente_abierto"] == 1
    assert len(rack["ultimas_lecturas"]) == 4

    hist = cliente.get("/api/racks/rack-02/historial?minutos=10").get_json()
    assert hist["resumen"]["maxima"] == 29 and hist["resumen"]["cantidad_lecturas"] == 4

    assert cliente.get("/api/racks/rack-99").status_code == 404
    assert cliente.get("/health").get_json()["lecturas_guardadas"] == 7


def test_incidentes_y_ticket(entorno):
    servicio, reloj, _, cliente, _ = entorno
    cargar(servicio, reloj, "rack-02", [28, 29])
    lista = cliente.get("/api/incidentes?estado=abierto").get_json()
    assert lista["cantidad"] == 1
    r = cliente.post("/api/incidentes/1/ticket", json={"ticket_id": "INFRA-140"})
    assert r.status_code == 200 and r.get_json()["ticket_id"] == "INFRA-140"
    assert cliente.post("/api/incidentes/99/ticket", json={"ticket_id": "X-1"}).status_code == 404
    assert cliente.get("/api/incidentes?estado=raro").status_code == 400


def test_cambiar_escenario_y_carga_manual(entorno):
    _, _, _, cliente, publicados = entorno
    assert cliente.post("/api/simulacion", json={"modo": "falla_aire"}).status_code == 200
    assert publicados == ["falla_aire"]
    assert cliente.post("/api/simulacion", json={"modo": "incendio"}).status_code == 400

    r = cliente.post("/api/lecturas", json=[{"rack_id": "rack-03", "temperatura": 22.4}])
    assert r.status_code == 201 and r.get_json()["procesadas"] == 1
    assert cliente.post("/api/lecturas", json={"temperatura": 20}).status_code == 400


def test_cors_para_unity_y_web(entorno):
    cliente = entorno[3]
    assert cliente.get("/api/racks").headers["Access-Control-Allow-Origin"] == "*"
