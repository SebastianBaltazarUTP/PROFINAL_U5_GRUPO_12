"""Pruebas del modelo térmico (no necesitan broker MQTT)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simulacion import MODOS, SimuladorSala  # noqa: E402


def avanzar(sim, pasos):
    lecturas = []
    for _ in range(pasos):
        lecturas = sim.paso()
    return {lectura["rack_id"]: lectura for lectura in lecturas}


def test_normal_se_mantiene_en_rango_recomendado():
    sim = SimuladorSala(semilla=1)
    for _ in range(200):
        for lectura in sim.paso():
            assert 18.0 <= lectura["temperatura"] <= 27.0


def test_lectura_tiene_campos_esperados():
    lectura = SimuladorSala(semilla=2).paso()[0]
    assert set(lectura) == {"rack_id", "nombre", "temperatura", "humedad", "modo"}


def test_falla_aire_calienta_toda_la_sala_de_forma_gradual():
    sim = SimuladorSala(semilla=3)
    sim.cambiar_modo("falla_aire")
    primera = avanzar(sim, 1)
    assert all(lectura["temperatura"] < 25 for lectura in primera.values())   # no salta de golpe
    despues = avanzar(sim, 40)                                                  # ~3 min con lecturas cada 5 s
    assert all(lectura["temperatura"] > 32 for lectura in despues.values())


def test_sobrecarga_solo_afecta_al_rack_02():
    sim = SimuladorSala(semilla=4)
    sim.cambiar_modo("sobrecarga_rack02")
    lecturas = avanzar(sim, 80)
    assert lecturas["rack-02"]["temperatura"] > 32
    assert lecturas["rack-01"]["temperatura"] < 27
    assert lecturas["rack-03"]["temperatura"] < 27


def test_volver_a_normal_enfria_la_sala():
    sim = SimuladorSala(semilla=5)
    sim.cambiar_modo("falla_aire")
    avanzar(sim, 40)
    sim.cambiar_modo("normal")
    lecturas = avanzar(sim, 60)
    assert all(lectura["temperatura"] < 27 for lectura in lecturas.values())


def test_modo_invalido_lanza_error():
    with pytest.raises(ValueError):
        SimuladorSala().cambiar_modo("incendio")
    assert "normal" in MODOS
