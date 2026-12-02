"""
Panel web de TermoRack: dashboard en tiempo real + chat con el asistente de IA.

Evolución de la interfaz Flask de la TA2. El navegador solo habla con este
servicio; este servicio consulta la API de TermoRack (red interna de Docker).
"""

from __future__ import annotations

import os
import re

from flask import Flask, jsonify, render_template, request

from asistente import Asistente
from backends import SimuladoBackend
from cliente_api import ClienteTermoRack, ErrorAPI
from herramientas.esquemas import HERRAMIENTAS
from herramientas.funciones import Herramientas
from system_prompt import construir_prompt


def construir_asistente(cliente: ClienteTermoRack) -> Asistente:
    """MODO_IA: auto (OpenAI si hay key, con respaldo simulado), openai o simulado."""
    herramientas = Herramientas(cliente)
    modo = os.getenv("MODO_IA", "auto").strip().lower()
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if modo != "simulado" and api_key:
        from backends.openai_backend import OpenAIBackend
        base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
        os.environ.pop("OPENAI_BASE_URL", None)   # una variable vacía haría fallar al SDK
        backend = OpenAIBackend(api_key, os.getenv("OPENAI_MODEL", "gpt-4o-mini"), HERRAMIENTAS,
                                construir_prompt, base_url=base_url)
        respaldo = SimuladoBackend() if modo == "auto" else None
        return Asistente(backend, herramientas, respaldo=respaldo)
    if modo == "openai":
        print("[ASISTENTE] MODO_IA=openai pero falta OPENAI_API_KEY: se usa el modo simulado.", flush=True)
    return Asistente(SimuladoBackend(), herramientas)


def crear_app(asistente: Asistente, cliente: ClienteTermoRack) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    def proxy(funcion):
        try:
            return jsonify(funcion())
        except ErrorAPI as error:
            return jsonify({"error": str(error)}), 502

    @app.get("/")
    def inicio():
        return render_template("index.html", backend=asistente.backend.nombre, modelo=asistente.backend.modelo)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "backend": asistente.backend.nombre, "modelo": asistente.backend.modelo,
                        "respaldo": asistente.respaldo.nombre if asistente.respaldo else None})

    @app.get("/panel/estado")
    def estado():
        return proxy(lambda: cliente.get("/api/racks"))

    @app.get("/panel/historial/<rack_id>")
    def historial(rack_id):
        if not re.fullmatch(r"[\w-]{1,40}", rack_id):
            return jsonify({"error": "rack_id inválido"}), 400
        minutos = request.args.get("minutos", default=10, type=int)
        return proxy(lambda: cliente.get(f"/api/racks/{rack_id}/historial?minutos={minutos}&max_puntos=60"))

    @app.get("/panel/incidentes")
    def incidentes():
        return proxy(lambda: cliente.get("/api/incidentes?estado=todos&limite=8"))

    @app.post("/panel/simulacion")
    def simulacion():
        modo = (request.get_json(silent=True) or {}).get("modo", "")
        return proxy(lambda: cliente.post("/api/simulacion", {"modo": modo}))

    @app.post("/chat")
    def chat():
        datos = request.get_json(silent=True) or {}
        mensaje = str(datos.get("mensaje", "")).strip()
        if not mensaje:
            return jsonify({"error": "El mensaje no puede estar vacío"}), 400
        if len(mensaje) > 2000:
            return jsonify({"error": "El mensaje es muy largo (máximo 2000 caracteres)"}), 400
        return jsonify(asistente.enviar(mensaje, datos.get("thread_id")))

    return app


def main():
    cliente = ClienteTermoRack(os.getenv("API_URL", "http://localhost:8000"))
    asistente = construir_asistente(cliente)
    app = crear_app(asistente, cliente)
    puerto = int(os.getenv("PORT", "5000"))
    print(f"[WEB] Panel TermoRack en http://localhost:{puerto} | IA: {asistente.backend.nombre} "
          f"({asistente.backend.modelo})", flush=True)
    from waitress import serve
    serve(app, host="0.0.0.0", port=puerto, threads=8)


if __name__ == "__main__":
    main()
