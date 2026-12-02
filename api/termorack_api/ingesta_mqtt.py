# -*- coding: utf-8 -*-
"""Suscriptor MQTT: recibe la telemetría de los racks y publica cambios de escenario."""

from __future__ import annotations

import json
import os
import threading

from .servicio import LecturaInvalida, ServicioSala

TOPIC_TELEMETRIA = "termorack/+/+/telemetria"
TOPIC_CONTROL = "termorack/control/modo"


class IngestaMQTT:
    def __init__(self, servicio: ServicioSala):
        self.servicio = servicio
        self.host = os.getenv("MQTT_HOST", "localhost")
        self.port = int(os.getenv("MQTT_PORT", "1883"))
        self.usuario = os.getenv("MQTT_USER", "api_termorack")
        self.clave = os.getenv("MQTT_PASS", "Grupo12_Api2026")
        self.conectado = threading.Event()
        self.mensajes_recibidos = 0
        self._cliente = None

    def iniciar(self) -> None:
        import paho.mqtt.client as mqtt  # import aquí para que las pruebas no requieran paho

        cliente = mqtt.Client(client_id="api-termorack-grupo12", clean_session=True)
        cliente.username_pw_set(self.usuario, self.clave)
        cliente.reconnect_delay_set(min_delay=1, max_delay=30)
        cliente.on_connect = self._on_connect
        cliente.on_disconnect = self._on_disconnect
        cliente.on_message = self._on_message
        self._cliente = cliente
        # connect_async + loop_start: reintenta solo si el broker todavía no está listo
        cliente.connect_async(self.host, self.port, keepalive=60)
        cliente.loop_start()
        print(f"[MQTT] Conectando a {self.host}:{self.port} como '{self.usuario}'...", flush=True)

    def _on_connect(self, cliente, userdata, flags, rc):
        if rc == 0:
            cliente.subscribe(TOPIC_TELEMETRIA, qos=1)
            self.conectado.set()
            print(f"[MQTT] Conectado. Suscrito a {TOPIC_TELEMETRIA}", flush=True)
        else:
            print(f"[MQTT] Conexión rechazada (código {rc}). Revisa usuario/contraseña en EMQX.", flush=True)

    def _on_disconnect(self, cliente, userdata, rc):
        self.conectado.clear()
        if rc != 0:
            print("[MQTT] Conexión perdida, reintentando...", flush=True)

    def _on_message(self, cliente, userdata, msg):
        try:
            datos = json.loads(msg.payload.decode("utf-8"))
            self.servicio.procesar_lectura(datos)
            self.mensajes_recibidos += 1
        except (json.JSONDecodeError, LecturaInvalida) as error:
            print(f"[MQTT] Mensaje descartado en {msg.topic}: {error}", flush=True)
        except Exception as error:  # nunca detener el hilo de red por un mensaje
            print(f"[MQTT] Error procesando {msg.topic}: {error}", flush=True)

    def publicar_modo(self, modo: str) -> bool:
        if self._cliente is None or not self.conectado.is_set():
            return False
        info = self._cliente.publish(TOPIC_CONTROL, json.dumps({"modo": modo}), qos=1, retain=True)
        return info.rc == 0
