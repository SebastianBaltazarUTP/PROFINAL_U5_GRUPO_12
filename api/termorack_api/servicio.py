# -*- coding: utf-8 -*-
"""
Lógica central de TermoRack: recibe lecturas, evalúa el estado de cada rack,
abre/cierra incidentes y arma las respuestas que consumen la web, el asistente
de IA y la escena VR de Unity.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from datetime import datetime
from typing import Callable
from zoneinfo import ZoneInfo

from . import reglas
from .almacen import Almacen

ZONA = ZoneInfo(os.getenv("TZ_APP", "America/Lima"))
RETENCION_HORAS = 24

MODOS = {
    "normal": "Operación normal: el aire acondicionado mantiene la sala entre 21 y 25 °C",
    "falla_aire": "Falla del aire acondicionado de precisión: toda la sala se calienta",
    "sobrecarga_rack02": "Sobrecarga de CPU en el rack de base de datos: solo el rack-02 se calienta",
}


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, ZONA).isoformat(timespec="seconds")


class LecturaInvalida(ValueError):
    pass


def notificador_webhook(url: str) -> Callable[[dict], None]:
    """Envía los eventos de incidentes a un webhook (por ejemplo, un flujo de n8n). Opcional."""
    def enviar(evento: dict) -> None:
        def _post():
            try:
                req = urllib.request.Request(
                    url, data=json.dumps(evento).encode("utf-8"),
                    headers={"Content-Type": "application/json"}, method="POST")
                urllib.request.urlopen(req, timeout=5).close()
            except Exception as error:  # el webhook nunca debe tumbar la ingesta
                print(f"[WEBHOOK] No se pudo notificar: {error}", flush=True)
        threading.Thread(target=_post, daemon=True).start()
    return enviar


class ServicioSala:
    def __init__(self, almacen: Almacen, sala_id: str = "sala1",
                 notificar: Callable[[dict], None] | None = None,
                 reloj: Callable[[], float] = time.time):
        self.almacen = almacen
        self.sala_id = sala_id
        self.notificar = notificar
        self.reloj = reloj
        self._ultima_purga = 0.0

    # ------------------------------------------------------------------ ingesta
    def procesar_lectura(self, datos: dict, ts: float | None = None) -> dict:
        """Guarda una lectura, actualiza incidentes y devuelve el estado del rack."""
        try:
            rack_id = str(datos["rack_id"]).strip()
            temperatura = float(datos["temperatura"])
        except (KeyError, TypeError, ValueError) as error:
            raise LecturaInvalida(f"Lectura inválida, faltan rack_id o temperatura: {error}") from error
        if not rack_id or not -40 <= temperatura <= 90:
            raise LecturaInvalida("rack_id vacío o temperatura fuera del rango del sensor (-40 a 90 °C)")

        humedad = datos.get("humedad")
        humedad = float(humedad) if humedad is not None else None
        nombre = str(datos.get("nombre") or rack_id)
        ts = self.reloj() if ts is None else ts

        self.almacen.guardar_lectura(rack_id, nombre, ts, temperatura, humedad, datos.get("modo"))
        self._gestionar_incidente(rack_id, nombre, temperatura, ts)
        self._purgar_si_corresponde(ts)
        return self.estado_rack(rack_id)

    def _gestionar_incidente(self, rack_id: str, nombre: str, temperatura: float, ts: float) -> None:
        nivel = reglas.clasificar(temperatura)
        abierto = self.almacen.incidente_abierto(rack_id)

        if nivel in ("alerta", "critico"):
            if abierto is None:
                incidente_id = self.almacen.abrir_incidente(rack_id, nivel, ts, temperatura)
                self._emitir("incidente_abierto", incidente_id)
                print(f"[INCIDENTE] #{incidente_id} abierto en {rack_id} ({nivel}, {temperatura:.1f} °C)", flush=True)
            else:
                nuevo_nivel = "critico" if "critico" in (nivel, abierto["nivel"]) else abierto["nivel"]
                escalo = nuevo_nivel != abierto["nivel"]
                self.almacen.actualizar_incidente(abierto["id"], nuevo_nivel, max(abierto["temp_max"], temperatura))
                if escalo:
                    self._emitir("incidente_escalado", abierto["id"])
        elif abierto is not None and reglas.RECOMENDADO_MIN <= temperatura <= reglas.RECOMENDADO_MAX - reglas.HISTERESIS_CIERRE:
            self.almacen.cerrar_incidente(abierto["id"], ts)
            self._emitir("incidente_cerrado", abierto["id"])
            print(f"[INCIDENTE] #{abierto['id']} cerrado en {rack_id} ({temperatura:.1f} °C)", flush=True)

    def _emitir(self, tipo: str, incidente_id: int) -> None:
        if self.notificar:
            self.notificar({"evento": tipo, "sala": self.sala_id, "incidente": self.incidente(incidente_id)})

    def _purgar_si_corresponde(self, ts: float) -> None:
        if ts - self._ultima_purga > 3600:
            self._ultima_purga = ts
            self.almacen.purgar_lecturas(ts - RETENCION_HORAS * 3600)

    # ---------------------------------------------------------------- consultas
    def estado_rack(self, rack_id: str) -> dict | None:
        info = next((r for r in self.almacen.racks() if r["rack_id"] == rack_id), None)
        if info is None:
            return None
        recientes = self.almacen.ultimas_lecturas(rack_id, reglas.VENTANA_TENDENCIA)
        ahora = self.reloj()
        evaluacion = reglas.evaluar_rack([(lec["ts"], lec["temperatura"]) for lec in recientes], ahora)
        ultima = recientes[-1] if recientes else {}
        abierto = self.almacen.incidente_abierto(rack_id)
        return {
            "rack_id": rack_id,
            "nombre": info["nombre"],
            **evaluacion,
            "humedad": ultima.get("humedad"),
            "ultima_lectura": iso(ultima.get("ts")),
            "segundos_desde_lectura": round(ahora - ultima["ts"], 1) if ultima else None,
            "incidente_abierto": abierto["id"] if abierto else None,
        }

    def estado_sala(self) -> dict:
        racks = [self.estado_rack(r["rack_id"]) for r in self.almacen.racks()]
        prioridad = {"critico": 4, "alerta": 3, "en_riesgo": 2, "sin_datos": 1, "normal": 0}
        peor = max((r["estado"] for r in racks), key=lambda e: prioridad.get(e, 0), default="sin_datos")
        return {
            "sala": self.sala_id,
            "estado_general": peor,
            "modo_simulacion": self.almacen.ultimo_modo() or "desconocido",
            "actualizado": iso(self.reloj()),
            "umbrales": reglas.umbrales(),
            "racks": racks,
        }

    def historial(self, rack_id: str, minutos: float = 30, max_puntos: int = 120) -> dict | None:
        if self.estado_rack(rack_id) is None:
            return None
        minutos = max(1.0, min(float(minutos), RETENCION_HORAS * 60))
        filas = self.almacen.lecturas_desde(rack_id, self.reloj() - minutos * 60)
        paso = max(1, len(filas) // max(1, max_puntos))
        puntos = [{"hora": iso(f["ts"]), "temperatura": f["temperatura"], "humedad": f["humedad"]}
                  for f in filas[::paso]]
        temps = [f["temperatura"] for f in filas]
        resumen = None
        if temps:
            resumen = {
                "cantidad_lecturas": len(temps),
                "minima": round(min(temps), 2),
                "maxima": round(max(temps), 2),
                "promedio": round(sum(temps) / len(temps), 2),
                "ultima": round(temps[-1], 2),
                "minutos_fuera_de_rango": round(
                    sum(1 for t in temps if reglas.clasificar(t) != "normal") * self._intervalo(filas) / 60, 1),
            }
        return {"rack_id": rack_id, "minutos": minutos, "resumen": resumen, "puntos": puntos}

    @staticmethod
    def _intervalo(filas: list[dict]) -> float:
        if len(filas) < 2:
            return 5.0
        return (filas[-1]["ts"] - filas[0]["ts"]) / (len(filas) - 1)

    def incidente(self, incidente_id: int) -> dict | None:
        fila = self.almacen.obtener_incidente(incidente_id)
        if fila is None:
            return None
        nombres = {r["rack_id"]: r["nombre"] for r in self.almacen.racks()}
        fin = fila["fin_ts"]
        duracion = ((fin or self.reloj()) - fila["inicio_ts"]) / 60
        return {
            "id": fila["id"],
            "rack_id": fila["rack_id"],
            "rack_nombre": nombres.get(fila["rack_id"], fila["rack_id"]),
            "nivel": fila["nivel"],
            "estado": fila["estado"],
            "inicio": iso(fila["inicio_ts"]),
            "fin": iso(fin),
            "duracion_min": round(duracion, 1),
            "temp_inicio": round(fila["temp_inicio"], 2),
            "temp_max": round(fila["temp_max"], 2),
            "ticket_id": fila["ticket_id"],
        }

    def incidentes(self, estado: str = "todos", limite: int = 20) -> list[dict]:
        limite = max(1, min(int(limite), 100))
        return [self.incidente(f["id"]) for f in self.almacen.listar_incidentes(estado, limite)]

    def vincular_ticket(self, incidente_id: int, ticket_id: str) -> dict | None:
        if not ticket_id or not self.almacen.vincular_ticket(incidente_id, ticket_id.strip()):
            return None
        return self.incidente(incidente_id)
