# -*- coding: utf-8 -*-
"""
TermoRack completo SIN Docker ni MQTT (plan B para la demo o para desarrollar Unity).

Levanta en un solo proceso:
  - el simulador de los 3 racks (mismo modelo térmico que el nodo IoT),
  - la API en http://localhost:8000 (la que consume Unity),
  - el panel web + asistente en http://localhost:5050.

Uso (con Python 3.10+):
    pip install -r api/requirements.txt -r asistente/requirements.txt
    python demo_sin_docker.py
Para usar OpenAI: definir OPENAI_API_KEY antes de ejecutar (o crear el archivo .env).
"""

import os
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
for carpeta in ("api", "sensores", "asistente"):
    sys.path.insert(0, str(RAIZ / carpeta))


def cargar_env():
    """Lee el archivo .env de la raíz (si existe) sin depender de python-dotenv."""
    ruta = RAIZ / ".env"
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.strip().startswith("#"):
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip())


def main():
    cargar_env()
    from werkzeug.serving import make_server

    from simulacion import SimuladorSala
    from termorack_api.almacen import Almacen
    from termorack_api.servicio import ServicioSala
    from termorack_api.web import crear_app as crear_api

    import app as panel
    from cliente_api import ClienteTermoRack

    intervalo = float(os.getenv("INTERVALO_SEGUNDOS", "5"))
    servicio = ServicioSala(Almacen(str(RAIZ / "datos_demo" / "termorack.db")))
    simulador = SimuladorSala()

    def publicar_modo(modo):
        simulador.cambiar_modo(modo)
        print(f"[SIM] Escenario: {modo}", flush=True)
        return True

    def bucle_sensores():
        while True:
            for lectura in simulador.paso():
                servicio.procesar_lectura(lectura)
            time.sleep(intervalo)

    threading.Thread(target=bucle_sensores, daemon=True).start()

    api = crear_api(servicio, publicar_modo=publicar_modo, estado_mqtt=lambda: False)
    servidor_api = make_server("0.0.0.0", 8000, api, threaded=True)
    threading.Thread(target=servidor_api.serve_forever, daemon=True).start()

    cliente = ClienteTermoRack("http://localhost:8000")
    asistente = panel.construir_asistente(cliente)
    web = panel.crear_app(asistente, cliente)
    print("=" * 70)
    print(" TermoRack sin Docker")
    print(" API (Unity):    http://localhost:8000/api/racks")
    print(f" Panel + IA:     http://localhost:5050   (IA: {asistente.backend.nombre})")
    print(" Detener con Ctrl + C")
    print("=" * 70, flush=True)
    make_server("0.0.0.0", 5050, web, threaded=True).serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDetenido.")
