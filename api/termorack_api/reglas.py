# -*- coding: utf-8 -*-
"""
Reglas de negocio de TermoRack: clasificación de temperatura y alerta predictiva.

Umbrales basados en las guías térmicas de ASHRAE para equipos de TI clase A1
(la mayoría de servidores y almacenamiento empresarial):
  - Rango recomendado: 18 a 27 °C
  - Rango permitido:   15 a 32 °C
Fuera del permitido el riesgo de daño o apagado del equipo es alto.

Este módulo es puro (sin base de datos ni red) para poder probarlo con pytest.
"""

from __future__ import annotations

RECOMENDADO_MIN = 18.0
RECOMENDADO_MAX = 27.0
PERMITIDO_MIN = 15.0
PERMITIDO_MAX = 32.0

HORIZONTE_RIESGO_MIN = 10.0     # minutos: si llegará a 27 °C antes de esto, se marca "en_riesgo"
PENDIENTE_ESTABLE = 0.2         # °C/min: por debajo de esto la tendencia es "estable"
PENDIENTE_RIESGO = 0.3          # °C/min mínimos para anticipar una salida de rango (evita falsas alarmas)
MIN_LECTURAS_TENDENCIA = 6      # lecturas mínimas para confiar en la tendencia
VENTANA_TENDENCIA = 24          # lecturas usadas para la tendencia (~2 minutos a 5 s)
SEGUNDOS_SIN_DATOS = 30         # sin lecturas en este tiempo -> sensor desconectado
HISTERESIS_CIERRE = 0.5         # °C por debajo de 27 para cerrar un incidente (evita parpadeos)

ESTADOS = ("normal", "en_riesgo", "alerta", "critico", "sin_datos")


def clasificar(temperatura: float) -> str:
    """Nivel según ASHRAE A1: normal, alerta (fuera del recomendado) o critico (fuera del permitido)."""
    if temperatura > PERMITIDO_MAX or temperatura < PERMITIDO_MIN:
        return "critico"
    if temperatura > RECOMENDADO_MAX or temperatura < RECOMENDADO_MIN:
        return "alerta"
    return "normal"


def pendiente_c_por_min(lecturas: list[tuple[float, float]]) -> float:
    """Pendiente por mínimos cuadrados de (timestamp en segundos, temperatura), en °C/minuto."""
    if len(lecturas) < 3:
        return 0.0
    n = len(lecturas)
    t0 = lecturas[0][0]
    xs = [(ts - t0) / 60.0 for ts, _ in lecturas]
    ys = [temp for _, temp in lecturas]
    media_x = sum(xs) / n
    media_y = sum(ys) / n
    sxx = sum((x - media_x) ** 2 for x in xs)
    if sxx == 0:
        return 0.0
    sxy = sum((x - media_x) * (y - media_y) for x, y in zip(xs, ys, strict=True))
    return sxy / sxx


def minutos_hasta(temperatura: float, pendiente: float, limite: float) -> float | None:
    """Minutos estimados para alcanzar `limite` si la tendencia se mantiene. None si no aplica."""
    if temperatura >= limite or pendiente < PENDIENTE_RIESGO:
        return None
    return (limite - temperatura) / pendiente


def describir_tendencia(pendiente: float) -> str:
    if pendiente >= PENDIENTE_ESTABLE:
        return "subiendo"
    if pendiente <= -PENDIENTE_ESTABLE:
        return "bajando"
    return "estable"


def evaluar_rack(lecturas: list[tuple[float, float]], ahora: float) -> dict:
    """Estado de un rack a partir de sus lecturas recientes (ts, temperatura) en orden ascendente."""
    if not lecturas:
        return {"estado": "sin_datos", "nivel": "sin_datos", "temperatura": None, "tendencia": "estable",
                "pendiente_c_min": 0.0, "minutos_para_alerta": None, "minutos_para_critico": None}

    ts_ultima, temperatura = lecturas[-1]
    nivel = clasificar(temperatura)
    ventana = lecturas[-VENTANA_TENDENCIA:]
    pendiente = pendiente_c_por_min(ventana) if len(ventana) >= MIN_LECTURAS_TENDENCIA else 0.0
    min_alerta = minutos_hasta(temperatura, pendiente, RECOMENDADO_MAX)
    min_critico = minutos_hasta(temperatura, pendiente, PERMITIDO_MAX)

    estado = nivel
    if nivel == "normal" and min_alerta is not None and min_alerta <= HORIZONTE_RIESGO_MIN:
        estado = "en_riesgo"      # todavía en rango, pero saldrá pronto: alerta predictiva
    if ahora - ts_ultima > SEGUNDOS_SIN_DATOS:
        estado = "sin_datos"

    return {
        "estado": estado,
        "nivel": nivel,
        "temperatura": round(temperatura, 2),
        "tendencia": describir_tendencia(pendiente),
        "pendiente_c_min": round(pendiente, 2),
        "minutos_para_alerta": round(min_alerta, 1) if min_alerta is not None else None,
        "minutos_para_critico": round(min_critico, 1) if min_critico is not None else None,
    }


def umbrales() -> dict:
    return {
        "recomendado_min": RECOMENDADO_MIN,
        "recomendado_max": RECOMENDADO_MAX,
        "permitido_min": PERMITIDO_MIN,
        "permitido_max": PERMITIDO_MAX,
        "horizonte_riesgo_min": HORIZONTE_RIESGO_MIN,
        "fuente": "ASHRAE, guías térmicas para equipos de TI clase A1",
    }
