"""Pruebas de los callbacks MQTT de la API con un cliente falso (sin broker)."""
import json
from types import SimpleNamespace

from termorack_api.almacen import Almacen
from termorack_api.ingesta_mqtt import TOPIC_CONTROL, TOPIC_TELEMETRIA, IngestaMQTT
from termorack_api.servicio import ServicioSala


class ClienteFalso:
    def __init__(self):
        self.suscripciones, self.publicados = [], []

    def subscribe(self, topic, qos=0):
        self.suscripciones.append(topic)

    def publish(self, topic, payload, qos=0, retain=False):
        self.publicados.append((topic, json.loads(payload), retain))
        return SimpleNamespace(rc=0)


def test_ingesta_procesa_telemetria_y_publica_modo():
    servicio = ServicioSala(Almacen(":memory:"))
    ingesta = IngestaMQTT(servicio)
    cliente = ClienteFalso()

    assert ingesta.publicar_modo("falla_aire") is False         # aún sin conexión
    ingesta._on_connect(cliente, None, {}, 0)
    assert cliente.suscripciones == [TOPIC_TELEMETRIA] and ingesta.conectado.is_set()

    lectura = {"rack_id": "rack-01", "nombre": "Servidores web", "temperatura": 22.5, "humedad": 45, "modo": "normal"}
    ingesta._on_message(cliente, None, SimpleNamespace(topic="termorack/sala1/rack-01/telemetria",
                                                        payload=json.dumps(lectura).encode()))
    ingesta._on_message(cliente, None, SimpleNamespace(topic="x", payload=b"no es json"))   # se descarta sin caer
    assert ingesta.mensajes_recibidos == 1
    assert servicio.estado_rack("rack-01")["temperatura"] == 22.5

    ingesta._cliente = cliente
    assert ingesta.publicar_modo("falla_aire") is True
    assert cliente.publicados == [(TOPIC_CONTROL, {"modo": "falla_aire"}, True)]

    ingesta._on_disconnect(cliente, None, 1)
    assert not ingesta.conectado.is_set()
