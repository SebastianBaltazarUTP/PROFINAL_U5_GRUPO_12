# -*- coding: utf-8 -*-
"""API REST de TermoRack (Flask). La consumen el panel web, el asistente de IA y Unity."""

from __future__ import annotations

from typing import Callable

from flask import Flask, jsonify, request

from .servicio import MODOS, LecturaInvalida, ServicioSala


def crear_app(servicio: ServicioSala,
              publicar_modo: Callable[[str], bool] | None = None,
              estado_mqtt: Callable[[], bool] | None = None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    def error(mensaje: str, codigo: int):
        return jsonify({"error": mensaje}), codigo

    @app.after_request
    def cors(respuesta):
        # Permite que el panel web y Unity consulten la API desde otro origen/puerto
        respuesta.headers["Access-Control-Allow-Origin"] = "*"
        respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type"
        respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return respuesta

    @app.get("/")
    def inicio():
        return jsonify({
            "servicio": "TermoRack API - Grupo 12",
            "endpoints": [
                "GET  /health",
                "GET  /api/racks",
                "GET  /api/racks/<rack_id>",
                "GET  /api/racks/<rack_id>/historial?minutos=30",
                "GET  /api/incidentes?estado=abierto|cerrado|todos",
                "GET  /api/incidentes/<id>",
                "POST /api/incidentes/<id>/ticket",
                "GET  /api/simulacion",
                "POST /api/simulacion",
                "POST /api/lecturas",
            ],
        })

    @app.get("/health")
    def health():
        return jsonify({
            "status": "ok",
            "mqtt_conectado": bool(estado_mqtt()) if estado_mqtt else False,
            "lecturas_guardadas": servicio.almacen.contar_lecturas(),
        })

    @app.get("/api/racks")
    def racks():
        return jsonify(servicio.estado_sala())

    @app.get("/api/racks/<rack_id>")
    def rack(rack_id):
        estado = servicio.estado_rack(rack_id)
        if estado is None:
            return error(f"No hay datos del rack '{rack_id}'", 404)
        estado["ultimas_lecturas"] = servicio.historial(rack_id, minutos=5, max_puntos=60)["puntos"]
        return jsonify(estado)

    @app.get("/api/racks/<rack_id>/historial")
    def historial(rack_id):
        try:
            minutos = float(request.args.get("minutos", 30))
            max_puntos = int(request.args.get("max_puntos", 120))
        except ValueError:
            return error("minutos y max_puntos deben ser números", 400)
        datos = servicio.historial(rack_id, minutos, max_puntos)
        if datos is None:
            return error(f"No hay datos del rack '{rack_id}'", 404)
        return jsonify(datos)

    @app.get("/api/incidentes")
    def incidentes():
        estado = request.args.get("estado", "todos")
        if estado not in ("abierto", "cerrado", "todos"):
            return error("estado debe ser abierto, cerrado o todos", 400)
        try:
            limite = int(request.args.get("limite", 20))
        except ValueError:
            return error("limite debe ser un número", 400)
        lista = servicio.incidentes(estado, limite)
        return jsonify({"estado": estado, "cantidad": len(lista), "incidentes": lista})

    @app.get("/api/incidentes/<int:incidente_id>")
    def incidente(incidente_id):
        datos = servicio.incidente(incidente_id)
        return jsonify(datos) if datos else error(f"No existe el incidente #{incidente_id}", 404)

    @app.post("/api/incidentes/<int:incidente_id>/ticket")
    def vincular_ticket(incidente_id):
        cuerpo = request.get_json(silent=True) or {}
        datos = servicio.vincular_ticket(incidente_id, str(cuerpo.get("ticket_id", "")))
        return jsonify(datos) if datos else error("Incidente inexistente o ticket_id vacío", 404)

    @app.get("/api/simulacion")
    def ver_simulacion():
        return jsonify({"modo_actual": servicio.almacen.ultimo_modo(), "modos": MODOS})

    @app.post("/api/simulacion")
    def cambiar_simulacion():
        cuerpo = request.get_json(silent=True) or {}
        modo = str(cuerpo.get("modo", ""))
        if modo not in MODOS:
            return error(f"Modo inválido. Opciones: {', '.join(MODOS)}", 400)
        if publicar_modo is None or not publicar_modo(modo):
            return error("No hay conexión con el broker MQTT para cambiar el escenario", 503)
        return jsonify({"ok": True, "modo": modo, "descripcion": MODOS[modo]})

    @app.post("/api/lecturas")
    def cargar_lecturas():
        """Ingreso manual de lecturas (pruebas o sensores sin MQTT). Acepta un objeto o una lista."""
        cuerpo = request.get_json(silent=True)
        lote = cuerpo if isinstance(cuerpo, list) else [cuerpo]
        try:
            resultados = [servicio.procesar_lectura(datos or {}) for datos in lote]
        except LecturaInvalida as e:
            return error(str(e), 400)
        return jsonify({"ok": True, "procesadas": len(resultados), "estados": resultados}), 201

    return app
