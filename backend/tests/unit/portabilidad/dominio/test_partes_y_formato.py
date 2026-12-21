"""`partes_completas` y el formato del archivo con su upcaster (plan 12.1; ADR 0036).

Interfaz que fijan estos tests:
- `dominio.partes`: `PARTES` (las 4, en este orden) y `partes_completas(esperadas, presentes)`:
  True si todas las esperadas están en las presentes. Lo que sobra y se desconoce se ignora.
- `dominio.formato`: `FORMAT_VERSION_ACTUAL` (1) y `convertir_a_actual(datos)`: lleva un archivo de
  la versión anterior a la actual. Hoy es la identidad (solo existe la v1) y no modifica su entrada.
"""

import copy

from tests.unit.portabilidad.bateria import archivo_completo
from tests.unit.portabilidad.fabricas import PARTES, dominio


def test_las_partes_son_las_cuatro_de_siempre() -> None:
    assert tuple(dominio("partes").PARTES) == PARTES


def test_con_todas_las_partes_esta_completa() -> None:
    assert dominio("partes").partes_completas(PARTES, set(PARTES))


def test_si_falta_una_no_esta_completa() -> None:
    assert not dominio("partes").partes_completas(PARTES, set(PARTES[:3]))


def test_una_parte_desconocida_que_sobra_se_ignora() -> None:
    assert dominio("partes").partes_completas(PARTES, {*PARTES, "tickets"})


def test_una_parte_desconocida_no_sustituye_a_la_que_falta() -> None:
    assert not dominio("partes").partes_completas(PARTES, {*PARTES[:3], "tickets"})


def test_sin_partes_esperadas_no_falta_ninguna() -> None:
    assert dominio("partes").partes_completas((), set())


def test_con_las_esperadas_y_ninguna_presente_no_esta_completa() -> None:
    assert not dominio("partes").partes_completas(PARTES, set())


def test_la_version_actual_del_formato_es_la_1() -> None:
    assert dominio("formato").FORMAT_VERSION_ACTUAL == 1


def test_el_upcaster_del_formato_es_hoy_la_identidad() -> None:
    original = archivo_completo()
    copia = copy.deepcopy(original)

    convertido = dominio("formato").convertir_a_actual(original)

    assert convertido == copia
    assert original == copia  # sin modificar la entrada
