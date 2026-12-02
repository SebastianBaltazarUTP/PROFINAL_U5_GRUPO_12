"""
Núcleo de TermoRack Assistant: Threads, Runs y el ciclo requires_action.

Reutiliza la arquitectura de la TA2 (que replicaba la API de Assistants de
OpenAI): cada conversación es un Thread, cada mensaje dispara un Run, y si el
modelo pide herramientas el Run pasa a `requires_action`, se ejecutan las
funciones y sus resultados vuelven al modelo hasta obtener la respuesta final.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum

from backends import Backend
from herramientas.funciones import Herramientas

_PATRON_CLAVE = re.compile(r"sk-[A-Za-z0-9_\-*]{6,}")


def ocultar_claves(texto: str) -> str:
    """Nunca mostrar una API key en pantalla o en logs, aunque venga dentro de un mensaje de error."""
    return _PATRON_CLAVE.sub("sk-****", texto)


MAX_CICLOS_HERRAMIENTAS = 5   # evita bucles infinitos si el modelo sigue pidiendo funciones
MAX_THREADS = 200


class RunStatus(str, Enum):
    QUEUED = "queued"
    IN_PROGRESS = "in_progress"
    REQUIRES_ACTION = "requires_action"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Thread:
    id: str = field(default_factory=lambda: f"thread_{uuid.uuid4().hex[:10]}")
    historiales: dict[str, list] = field(default_factory=dict)   # uno por backend (formatos distintos)
    creado: float = field(default_factory=time.time)


class Asistente:
    def __init__(self, backend: Backend, herramientas: Herramientas, respaldo: Backend | None = None):
        self.backend = backend
        self.respaldo = respaldo          # modo simulado si OpenAI falla (sin saldo, sin internet)
        self.herramientas = herramientas
        self._threads: dict[str, Thread] = {}
        self._lock = threading.Lock()

    def obtener_thread(self, thread_id: str | None) -> Thread:
        with self._lock:
            if thread_id and thread_id in self._threads:
                return self._threads[thread_id]
            if len(self._threads) >= MAX_THREADS:   # descarta el más antiguo
                del self._threads[min(self._threads, key=lambda k: self._threads[k].creado)]
            thread = Thread()
            self._threads[thread.id] = thread
            return thread

    def enviar(self, texto: str, thread_id: str | None = None) -> dict:
        thread = self.obtener_thread(thread_id)
        try:
            resultado = self._ejecutar_run(self.backend, thread, texto)
        except Exception as error:
            if self.respaldo is None:
                return {"thread_id": thread.id, "respuesta": f"No pude procesar la consulta: {error}",
                        "acciones": [], "estados": [RunStatus.FAILED.value], "backend": self.backend.nombre}
            motivo = ocultar_claves(str(error))[:220]
            print(f"[ASISTENTE] {self.backend.nombre} falló ({motivo}); uso el modo simulado.", flush=True)
            resultado = self._ejecutar_run(self.respaldo, thread, texto)
            resultado["aviso"] = (f"Respuesta en modo simulado: no se pudo usar {self.backend.nombre} "
                                  f"({type(error).__name__}: {motivo})")
        resultado["thread_id"] = thread.id
        return resultado

    def _ejecutar_run(self, backend: Backend, thread: Thread, texto: str) -> dict:
        historial = thread.historiales.setdefault(backend.nombre, [])
        punto_restauracion = len(historial)
        estados = [RunStatus.QUEUED.value, RunStatus.IN_PROGRESS.value]
        acciones = []
        try:
            respuesta = backend.enviar_mensaje(thread, texto)
            ciclos = 0
            while respuesta.requiere_accion and ciclos < MAX_CICLOS_HERRAMIENTAS:
                ciclos += 1
                estados.append(RunStatus.REQUIRES_ACTION.value)
                resultados = []
                for llamada in respuesta.llamadas:
                    salida = self.herramientas.ejecutar(llamada.nombre, llamada.args)
                    resultados.append((llamada, salida))
                    acciones.append({"herramienta": llamada.nombre, "argumentos": llamada.args,
                                     "ok": bool(salida.get("ok")),
                                     "detalle": salida.get("error") or salida.get("ticket_id") or salida.get("evento_id")})
                estados.append(RunStatus.IN_PROGRESS.value)
                respuesta = backend.enviar_resultados(thread, resultados)
        except Exception:
            del historial[punto_restauracion:]   # no dejar tool_calls sin respuesta en el Thread
            raise
        estados.append(RunStatus.COMPLETED.value)
        texto_final = respuesta.texto.strip() or "No obtuve una respuesta del modelo."
        return {"respuesta": texto_final, "acciones": acciones, "estados": estados,
                "backend": backend.nombre, "modelo": backend.modelo}
