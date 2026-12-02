# -*- coding: utf-8 -*-
"""Punto de entrada: python -m termorack_api"""

import os

from .almacen import Almacen
from .ingesta_mqtt import IngestaMQTT
from .servicio import ServicioSala, notificador_webhook
from .web import crear_app


def main():
    almacen = Almacen(os.getenv("DB_PATH", "datos/termorack.db"))
    webhook = os.getenv("WEBHOOK_URL", "").strip()
    servicio = ServicioSala(almacen, sala_id=os.getenv("SALA_ID", "sala1"),
                            notificar=notificador_webhook(webhook) if webhook else None)

    ingesta = IngestaMQTT(servicio)
    ingesta.iniciar()

    app = crear_app(servicio, publicar_modo=ingesta.publicar_modo, estado_mqtt=ingesta.conectado.is_set)
    puerto = int(os.getenv("PORT", "8000"))
    print(f"[API] TermoRack API escuchando en http://0.0.0.0:{puerto}", flush=True)

    from waitress import serve  # servidor WSGI de producción, un solo proceso (un solo suscriptor MQTT)
    serve(app, host="0.0.0.0", port=puerto, threads=8)


if __name__ == "__main__":
    main()
