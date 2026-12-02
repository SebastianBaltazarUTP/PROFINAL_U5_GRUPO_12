"""Pruebas de las reglas ASHRAE y de la alerta predictiva."""
import pytest

from termorack_api import reglas


@pytest.mark.parametrize("temp, nivel", [
    (22.0, "normal"), (18.0, "normal"), (27.0, "normal"),
    (27.1, "alerta"), (32.0, "alerta"), (17.5, "alerta"),
    (32.1, "critico"), (14.0, "critico"),
])
def test_clasificar_segun_ashrae_a1(temp, nivel):
    assert reglas.clasificar(temp) == nivel


def serie(inicio, pendiente_por_min, n=12, cada_s=5):
    return [(i * cada_s, inicio + pendiente_por_min * i * cada_s / 60) for i in range(n)]


def test_pendiente_por_minimos_cuadrados():
    assert reglas.pendiente_c_por_min(serie(23, 2.0)) == pytest.approx(2.0)
    assert reglas.pendiente_c_por_min(serie(23, 0.0)) == pytest.approx(0.0)
    assert reglas.pendiente_c_por_min([(0, 20)]) == 0.0


def test_estado_estable_es_normal():
    lecturas = serie(23, 0.0)
    r = reglas.evaluar_rack(lecturas, ahora=lecturas[-1][0] + 1)
    assert r["estado"] == "normal"
    assert r["tendencia"] == "estable"
    assert r["minutos_para_alerta"] is None


def test_alerta_predictiva_marca_en_riesgo_antes_de_salir_de_rango():
    lecturas = serie(23, 1.5)          # sube 1,5 °C/min y aún está bajo 27 °C
    r = reglas.evaluar_rack(lecturas, ahora=lecturas[-1][0] + 1)
    assert r["nivel"] == "normal"
    assert r["estado"] == "en_riesgo"
    assert r["tendencia"] == "subiendo"
    assert 0 < r["minutos_para_alerta"] <= reglas.HORIZONTE_RIESGO_MIN


def test_subida_lenta_no_genera_falsa_alarma():
    lecturas = serie(22, 0.1)
    r = reglas.evaluar_rack(lecturas, ahora=lecturas[-1][0] + 1)
    assert r["estado"] == "normal"


def test_sin_lecturas_recientes_es_sin_datos():
    lecturas = serie(23, 0.0)
    r = reglas.evaluar_rack(lecturas, ahora=lecturas[-1][0] + reglas.SEGUNDOS_SIN_DATOS + 5)
    assert r["estado"] == "sin_datos"
    assert reglas.evaluar_rack([], ahora=0)["estado"] == "sin_datos"
