"""
Interfaz común para los motores de IA (reutilizada de la TA2).

Permite que la lógica del asistente (Threads, Runs, requires_action) sea la
misma con OpenAI real o con el modo simulado sin API key.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LlamadaFuncion:
    """Una llamada a herramienta pedida por el modelo (equivale a un tool_call de OpenAI)."""
    nombre: str
    args: dict[str, Any]
    id: str | None = None


@dataclass
class RespuestaModelo:
    """Respuesta normalizada de un turno del modelo."""
    texto: str = ""
    llamadas: list[LlamadaFuncion] = field(default_factory=list)

    @property
    def requiere_accion(self) -> bool:
        return bool(self.llamadas)


class Backend(ABC):
    nombre: str = "base"
    modelo: str = "-"

    @abstractmethod
    def enviar_mensaje(self, thread, texto_usuario: str) -> RespuestaModelo:
        """Agrega el mensaje del usuario al historial del thread y ejecuta el modelo."""

    @abstractmethod
    def enviar_resultados(self, thread, resultados: list[tuple[LlamadaFuncion, dict]]) -> RespuestaModelo:
        """Envía los tool outputs al modelo y obtiene su siguiente turno."""
