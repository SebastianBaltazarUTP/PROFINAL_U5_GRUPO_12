# -*- coding: utf-8 -*-
"""
Nodo IoT de la sala de servidores - Proyecto Final TermoRack (Grupo 12)
Herramientas de Desarrollo Profesional TIC (UTP)

Evolución del nodo_iot.py de la TA3:
  - Simula 3 racks (antes 1 sensor) con un modelo térmico gradual.
  - Publica temperatura y humedad en JSON cada 5 s con QoS 1 (igual que la TA3).
  - Mantiene usuario/contraseña, Last Will ("offline") y reconexión automática.
  - NUEVO: escucha el tópico de control para cambiar de escenario
    (normal, falla_aire, sobrecarga_rack02) desde el dashboard, la API o Unity.
  - NUEVO: si el broker aún no está listo (arranque con Docker), reintenta
    en lugar de terminar el programa.

Variables de entorno: MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASS,
INTERVALO_SEGUNDOS, SALA_ID.
"""

import json
import os
import sys
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt

from simulacion import MODOS, SimuladorSala

# -----------------------------------------------------------------------
# 1. Configuración
# -----------------------------------------------------------------------
BROKER_HOST = os.getenv("MQTT_HOST", "localhost")
BROKER_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USUARIO = os.getenv("MQTT_USER", "nodo_iot")
MQTT_CLAVE = os.getenv("MQTT_PASS", "Grupo12_Iot2026")
SALA_ID = os.getenv("SALA_ID", "sala1")
INTERVALO_SEGUNDOS = float(os.getenv("INTERVALO_SEGUNDOS", "5"))

CLIENT_ID = f"nodo-sala-{SALA_ID}-grupo12"
TOPIC_TELEMETRIA = "termorack/" + SALA_ID + "/{rack_id}/telemetria"
TOPIC_ESTADO = f"termorack/{SALA_ID}/estado"        # online / offline (LWT)
TOPIC_CONTROL = "termorack/control/modo"            # cambia el escenario simulado
QOS = 1

CODIGOS_CONEXION = {
    1: "versión de protocolo no aceptada",
    2: "identificador de cliente rechazado",
    3: "servidor no disponible",
    4: "usuario o contraseña incorrectos",
    5: "cliente no autorizado (revisa usuario/contraseña en EMQX)",
}

conectado = threading.Event()
simulador = SimuladorSala()


# -----------------------------------------------------------------------
# 2. Callbacks MQTT
# -----------------------------------------------------------------------
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[OK] Conectado a {BROKER_HOST}:{BROKER_PORT} como '{MQTT_USUARIO}'", flush=True)
        client.publish(TOPIC_ESTADO, "online", qos=QOS, retain=True)
        client.subscribe(TOPIC_CONTROL, qos=QOS)
        conectado.set()
    else:
        motivo = CODIGOS_CONEXION.get(rc, "error desconocido")
        print(f"[ERROR] El broker rechazó la conexión (código {rc}): {motivo}", flush=True)


def on_disconnect(client, userdata, rc):
    conectado.clear()
    if rc != 0:
        print("[AVISO] Conexión perdida con el broker. Reintentando automáticamente...", flush=True)


def on_message(client, userdata, msg):
    """Recibe el escenario a simular, como texto ("falla_aire") o JSON ({"modo": "falla_aire"})."""
    texto = msg.payload.decode("utf-8", errors="replace").strip()
    try:
        datos = json.loads(texto)
        modo = datos.get("modo", "") if isinstance(datos, dict) else str(datos)
    except json.JSONDecodeError:
        modo = texto
    try:
        simulador.cambiar_modo(modo)
        print(f"[CONTROL] Escenario cambiado a '{modo}': {MODOS[modo]}", flush=True)
    except ValueError as error:
        print(f"[CONTROL] Ignorado: {error}", flush=True)


def crear_cliente():
    client = mqtt.Client(client_id=CLIENT_ID, clean_session=True)
    client.username_pw_set(MQTT_USUARIO, MQTT_CLAVE)
    client.will_set(TOPIC_ESTADO, "offline", qos=QOS, retain=True)
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    return client


def conectar_con_reintentos(client):
    """Con Docker, el broker puede tardar unos segundos en aceptar conexiones."""
    intento = 0
    while True:
        intento += 1
        try:
            client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
            return
        except (ConnectionRefusedError, OSError) as error:
            espera = min(30, 2 * intento)
            print(f"[ESPERA] Broker no disponible en {BROKER_HOST}:{BROKER_PORT} ({error}). "
                  f"Reintento en {espera} s...", flush=True)
            time.sleep(espera)


# -----------------------------------------------------------------------
# 3. Programa principal
# -----------------------------------------------------------------------
def main():
    print("=" * 72)
    print(f" TermoRack - Nodo IoT de la {SALA_ID} | Broker {BROKER_HOST}:{BROKER_PORT}")
    print(f" {len(simulador.racks)} racks | QoS {QOS} | cada {INTERVALO_SEGUNDOS:g} s | control: {TOPIC_CONTROL}")
    print("=" * 72, flush=True)

    client = crear_cliente()
    conectar_con_reintentos(client)
    client.loop_start()

    secuencia = 0
    try:
        while True:
            if not conectado.wait(timeout=10):
                print("[ESPERA] Aún sin conexión con el broker...", flush=True)
                continue

            secuencia += 1
            marca = datetime.now().astimezone().isoformat(timespec="seconds")
            partes = []
            for lectura in simulador.paso():
                lectura.update({
                    "sensor_id": f"dht22-sim-{lectura['rack_id']}",
                    "secuencia": secuencia,
                    "unidad": "°C",
                    "timestamp": marca,
                })
                topic = TOPIC_TELEMETRIA.format(rack_id=lectura["rack_id"])
                client.publish(topic, json.dumps(lectura, ensure_ascii=False), qos=QOS)
                partes.append(f"{lectura['rack_id']} {lectura['temperatura']:.2f} °C")

            print(f"[{marca}] #{secuencia:04d} [{simulador.modo}] " + " | ".join(partes), flush=True)
            time.sleep(INTERVALO_SEGUNDOS)
    except KeyboardInterrupt:
        print("\n[INFO] Nodo detenido manualmente (Ctrl+C).")
    finally:
        if conectado.is_set():
            try:
                client.publish(TOPIC_ESTADO, "offline", qos=QOS, retain=True).wait_for_publish(2)
            except (RuntimeError, ValueError):
                pass
        client.disconnect()
        client.loop_stop()
        print(f"[INFO] Conexión cerrada. Ciclos publicados: {secuencia}")
        sys.exit(0)


if __name__ == "__main__":
    main()
