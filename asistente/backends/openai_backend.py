"""
Backend con la API de OpenAI (Chat Completions + function calling).

Migración del backend de Gemini de la TA1-TA2: la lógica de Threads, Runs y
requires_action no cambia; solo cambia cómo se habla con el modelo.
"""

from __future__ import annotations

import json
from typing import Callable

from .base import Backend, LlamadaFuncion, RespuestaModelo

MAX_MENSAJES_HISTORIAL = 40   # recorte para no enviar conversaciones infinitas


def recortar_historial(historial: list[dict], maximo: int = MAX_MENSAJES_HISTORIAL) -> list[dict]:
    """Recorta solo en el inicio de un mensaje de usuario para no separar tool_calls de sus respuestas."""
    if len(historial) <= maximo:
        return historial
    for i in range(len(historial) - maximo, len(historial)):
        if historial[i].get("role") == "user":
            return historial[i:]
    return historial[-1:]


class OpenAIBackend(Backend):
    nombre = "openai"

    def __init__(self, api_key: str, modelo: str, herramientas: list[dict],
                 construir_prompt: Callable[[], str], cliente=None, base_url: str | None = None):
        if cliente is None:
            from openai import OpenAI
            # base_url solo si se usa un proveedor compatible con la API de OpenAI (por defecto, OpenAI)
            cliente = OpenAI(api_key=api_key, base_url=base_url or None, timeout=40, max_retries=1)
        self.cliente = cliente
        self.modelo = modelo
        self.herramientas = herramientas
        self.construir_prompt = construir_prompt

    def _historial(self, thread) -> list[dict]:
        return thread.historiales.setdefault(self.nombre, [])

    def _llamar(self, historial: list[dict]) -> RespuestaModelo:
        mensajes = [{"role": "system", "content": self.construir_prompt()}] + recortar_historial(historial)
        parametros = {"model": self.modelo, "messages": mensajes,
                      "tools": self.herramientas, "tool_choice": "auto"}
        # Los modelos de razonamiento no aceptan temperature; los gpt-4.x sí (0.2 = respuestas consistentes)
        if self.modelo.startswith(("gpt-4", "gpt-3.5")):
            parametros["temperature"] = 0.2

        respuesta = self.cliente.chat.completions.create(**parametros)
        mensaje = respuesta.choices[0].message

        entrada = self._mensaje_para_historial(mensaje)
        llamadas = []
        if mensaje.tool_calls:
            for tc in mensaje.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {"__error__": "argumentos con JSON inválido"}
                llamadas.append(LlamadaFuncion(tc.function.name, args, tc.id))
        historial.append(entrada)
        return RespuestaModelo(texto=mensaje.content or "", llamadas=llamadas)

    @staticmethod
    def _mensaje_para_historial(mensaje) -> dict:
        """Guarda el mensaje del modelo tal como llegó, con sus campos extra.

        Algunos proveedores compatibles (Gemini 3) agregan a cada tool_call una firma de
        razonamiento (thought_signature) que debe reenviarse intacta en la siguiente llamada.
        """
        if hasattr(mensaje, "model_dump"):
            entrada = {k: v for k, v in mensaje.model_dump(exclude_none=True).items() if v is not None}
            for campo in ("refusal", "annotations", "audio", "function_call"):
                entrada.pop(campo, None)          # campos solo de salida
            entrada["role"] = "assistant"
            entrada["content"] = mensaje.content or ""
            return entrada
        entrada = {"role": "assistant", "content": mensaje.content or ""}
        if mensaje.tool_calls:
            entrada["tool_calls"] = [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in mensaje.tool_calls
            ]
        return entrada

    def enviar_mensaje(self, thread, texto_usuario: str) -> RespuestaModelo:
        historial = self._historial(thread)
        historial.append({"role": "user", "content": texto_usuario})
        return self._llamar(historial)

    def enviar_resultados(self, thread, resultados) -> RespuestaModelo:
        historial = self._historial(thread)
        for llamada, resultado in resultados:
            historial.append({"role": "tool", "tool_call_id": llamada.id,
                              "content": json.dumps(resultado, ensure_ascii=False)})
        return self._llamar(historial)
