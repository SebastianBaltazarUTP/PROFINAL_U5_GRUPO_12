# -*- coding: utf-8 -*-
"""
Modelo térmico simplificado de la sala de servidores.

Evolución del nodo IoT de la TA3: en lugar de una temperatura aleatoria entre
20 y 30 °C, cada rack tiene una temperatura que se acerca poco a poco a un
"objetivo" según el escenario (modo) activo. Así las fallas se ven como en la
realidad: la temperatura sube de forma gradual y se puede anticipar.

No depende de MQTT, por eso se puede probar con pytest sin broker.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

# Escenarios que se pueden activar desde el dashboard, la API o Unity
MODOS = {
    "normal": "Operación normal: el aire acondicionado mantiene la sala entre 21 y 25 °C",
    "falla_aire": "Falla del aire acondicionado de precisión: toda la sala se calienta",
    "sobrecarga_rack02": "Sobrecarga de CPU en el rack de base de datos: solo el rack-02 se calienta",
}

TEMP_OBJETIVO_FALLA_AIRE = 38.0     # °C a los que tendería la sala sin enfriamiento
TEMP_OBJETIVO_SOBRECARGA = 35.0     # °C del rack sobrecargado
HUMEDAD_BASE = 45.0                 # % de humedad relativa de la sala


@dataclass
class Rack:
    rack_id: str
    nombre: str
    temp_base: float          # temperatura estable en operación normal
    temperatura: float = 0.0
    humedad: float = HUMEDAD_BASE

    def __post_init__(self):
        if not self.temperatura:
            self.temperatura = self.temp_base


def racks_por_defecto() -> list[Rack]:
    return [
        Rack("rack-01", "Servidores web", 22.5),
        Rack("rack-02", "Base de datos", 23.5),
        Rack("rack-03", "Almacenamiento", 22.0),
    ]


class SimuladorSala:
    """Genera una lectura por rack en cada paso (un paso = un intervalo de publicación)."""

    def __init__(self, racks: list[Rack] | None = None, semilla: int | None = None,
                 velocidad_calentamiento: float = 0.03, velocidad_enfriamiento: float = 0.08,
                 ruido: float = 0.08):
        self.racks = racks or racks_por_defecto()
        self.modo = "normal"
        self.rng = random.Random(semilla)
        # Fracción de la distancia al objetivo que se recorre en cada paso.
        # Con 0.03 y lecturas cada 5 s, una falla del aire pasa de 23 °C a 27 °C
        # en ~1 minuto y a 32 °C en ~2,5 minutos: ideal para la demo.
        self.velocidad_calentamiento = velocidad_calentamiento
        self.velocidad_enfriamiento = velocidad_enfriamiento
        self.ruido = ruido

    def cambiar_modo(self, modo: str) -> None:
        if modo not in MODOS:
            raise ValueError(f"Modo desconocido: '{modo}'. Opciones: {', '.join(MODOS)}")
        self.modo = modo

    def objetivo(self, rack: Rack) -> float:
        if self.modo == "falla_aire":
            return TEMP_OBJETIVO_FALLA_AIRE
        if self.modo == "sobrecarga_rack02" and rack.rack_id == "rack-02":
            return TEMP_OBJETIVO_SOBRECARGA
        return rack.temp_base

    def paso(self) -> list[dict]:
        """Avanza la simulación un intervalo y devuelve una lectura por rack."""
        lecturas = []
        for rack in self.racks:
            objetivo = self.objetivo(rack)
            if objetivo != rack.temp_base:
                k = self.velocidad_calentamiento          # falla: sube de forma gradual
            elif rack.temperatura - rack.temp_base > 1.0:
                k = self.velocidad_enfriamiento           # recuperación tras una falla
            else:
                k = 0.25                                  # operación normal: el aire corrige rápido las variaciones
            rack.temperatura += (objetivo - rack.temperatura) * k + self.rng.gauss(0, self.ruido)

            rack.humedad += (HUMEDAD_BASE - rack.humedad) * 0.1 + self.rng.gauss(0, 0.4)
            rack.humedad = min(70.0, max(30.0, rack.humedad))

            lecturas.append({
                "rack_id": rack.rack_id,
                "nombre": rack.nombre,
                "temperatura": round(rack.temperatura, 2),
                "humedad": round(rack.humedad, 1),
                "modo": self.modo,
            })
        return lecturas
