"""Lo que ve la persona de cada parte: lo del contexto más lo que dejó fuera la validadora (plan
18.3, D10)."""

from __future__ import annotations

from compartido import partes_portables
from contextos.portabilidad.dominio import motivos
from contextos.portabilidad.dominio.descartes import Descartes
from contextos.portabilidad.dominio.resultados import (
    Resultado,
    ResultadoDeParte,
    ResultadoDeTransacciones,
)
from contextos.portabilidad.dominio.resultados_visibles import (
    ParteVisible,
    TransaccionesVisibles,
    combinar_con_descartes,
)

PARTES = ("transacciones", "plantillas", "presupuestos", "recurrentes")


def test_se_suman_los_descartes_y_los_motivos_van_primero_sin_repetir() -> None:
    resultados: dict[str, Resultado] = {
        "plantillas": ResultadoDeParte(1, 0, 0),
        "presupuestos": ResultadoDeParte(0, 0, 0, ("parte-no-encontrada",)),
        "transacciones": ResultadoDeTransacciones(3, 0),
    }
    descartes = {
        "plantillas": Descartes(2, ("repetido",)),
        "presupuestos": Descartes(1, ("datos-no-validos",)),
        "transacciones": Descartes(1, ("datos-no-validos",)),
    }

    visibles = combinar_con_descartes(resultados, descartes, PARTES)

    assert visibles["plantillas"] == ParteVisible(1, 0, 2, ("repetido",))
    assert visibles["presupuestos"] == ParteVisible(
        0, 0, 1, ("datos-no-validos", "parte-no-encontrada")
    )
    assert visibles["transacciones"] == TransaccionesVisibles(3, 0, 1, ("datos-no-validos",))
    assert visibles["recurrentes"] is None  # aún no ha terminado


def test_un_motivo_que_ya_viene_de_la_validadora_no_se_repite() -> None:
    resultados = {"plantillas": ResultadoDeParte(0, 0, 1, ("datos-no-validos",))}
    descartes = {"plantillas": Descartes(1, ("datos-no-validos",))}

    visible = combinar_con_descartes(resultados, descartes, PARTES)["plantillas"]

    assert visible == ParteVisible(0, 0, 2, ("datos-no-validos",))


def test_sin_descartes_cuenta_solo_lo_del_contexto() -> None:
    visible = combinar_con_descartes({"plantillas": ResultadoDeParte(2, 1, 0)}, {}, PARTES)

    assert visible["plantillas"] == ParteVisible(2, 1, 0, ())


def test_descartes_cuenta_cada_motivo_una_vez_en_orden() -> None:
    d = Descartes().con("repetido").con("datos-no-validos").con("repetido")

    assert d == Descartes(3, ("repetido", "datos-no-validos"))


def test_los_motivos_compartidos_tienen_el_mismo_texto_que_los_de_los_contextos() -> None:
    assert motivos.DATOS_NO_VALIDOS == partes_portables.DATOS_NO_VALIDOS
    assert motivos.LIMITE_ALCANZADO == partes_portables.LIMITE_ALCANZADO
    assert motivos.PARTE_NO_ENCONTRADA == partes_portables.PARTE_NO_ENCONTRADA
