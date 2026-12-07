"""Tests de AvisarPresupuestosSuperados: un solo aviso por categoría y mes (ADR 0022, D7)."""

import pytest

from compartido.mes import Mes
from contextos.presupuestos.aplicacion.avisar_presupuestos_superados import (
    AvisarPresupuestosSuperados,
    ResumenRecibido,
)
from contextos.presupuestos.aplicacion.crear_presupuesto import CrearPresupuesto
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from tests.unit.presupuestos.dobles import (
    DICIEMBRE,
    OTRO_USUARIO,
    USUARIO,
    MarcasEnMemoria,
    NotificadorFalso,
    RelojFalso,
    RepositorioEnMemoria,
)

OCIO, ROPA = CategoriaGasto.OCIO, CategoriaGasto.ROPA


def preparar(
    notificador: NotificadorFalso | None = None,
) -> tuple[AvisarPresupuestosSuperados, MarcasEnMemoria, NotificadorFalso]:
    repositorio, reloj = RepositorioEnMemoria(), RelojFalso()
    CrearPresupuesto(repositorio, reloj).ejecutar(USUARIO, OCIO, 20000)
    CrearPresupuesto(repositorio, reloj).ejecutar(USUARIO, ROPA, 5000)
    marcas = MarcasEnMemoria()
    notificador = notificador or NotificadorFalso()
    caso = AvisarPresupuestosSuperados(repositorio, marcas, notificador, lambda: DICIEMBRE)
    return caso, marcas, notificador


def resumen(mes: Mes = DICIEMBRE, **gastos: int) -> ResumenRecibido:
    return ResumenRecibido(mes, gastos)


def test_avisa_al_superar() -> None:
    caso, marcas, notificador = preparar()

    enviados = caso.ejecutar(USUARIO, resumen(OCIO=20001))

    assert enviados == 1
    assert [(u, a.categoria, a.gastado_centimos) for u, a in notificador.enviados] == [
        (USUARIO, OCIO, 20001)
    ]
    assert marcas.marcas == {(USUARIO, OCIO, DICIEMBRE)}


def test_un_solo_aviso_por_categoria_y_mes() -> None:
    """El mismo resumen repetido, o uno nuevo con más gasto, no vuelve a avisar."""
    caso, _, notificador = preparar()

    caso.ejecutar(USUARIO, resumen(OCIO=20001))
    caso.ejecutar(USUARIO, resumen(OCIO=20001))
    assert caso.ejecutar(USUARIO, resumen(OCIO=90000)) == 0

    assert len(notificador.enviados) == 1


def test_el_mes_siguiente_vuelve_a_avisar() -> None:
    caso, _, notificador = preparar()
    enero = Mes(2027, 1)

    caso.ejecutar(USUARIO, resumen(OCIO=20001))
    caso.ejecutar(USUARIO, resumen(enero, OCIO=20001))

    assert [a.mes for _, a in notificador.enviados] == [DICIEMBRE, enero]


def test_sin_superar_no_avisa_ni_marca() -> None:
    caso, marcas, notificador = preparar()

    assert caso.ejecutar(USUARIO, resumen(OCIO=20000, ROPA=10)) == 0
    assert notificador.enviados == [] and marcas.marcas == set()


def test_un_mes_pasado_no_avisa() -> None:
    caso, _, notificador = preparar()

    caso.ejecutar(USUARIO, resumen(Mes(2026, 11), OCIO=99999))

    assert notificador.enviados == []


def test_sin_presupuestos_no_hace_nada() -> None:
    caso, _, notificador = preparar()

    assert caso.ejecutar(OTRO_USUARIO, resumen(OCIO=99999)) == 0
    assert notificador.enviados == []


def test_si_el_envio_falla_deshace_la_marca_y_el_reintento_avisa() -> None:
    """D7: marcar, enviar y, si falla, desmarcar y lanzar. Las ya enviadas no se repiten."""
    notificador = NotificadorFalso(fallar_en=ROPA)
    caso, marcas, _ = preparar(notificador)

    with pytest.raises(ConnectionError):
        caso.ejecutar(USUARIO, resumen(OCIO=30000, ROPA=6000))
    assert marcas.marcas == {(USUARIO, OCIO, DICIEMBRE)}
    assert [a.categoria for _, a in notificador.enviados] == [OCIO]

    notificador.fallar_en = None
    assert caso.ejecutar(USUARIO, resumen(OCIO=30000, ROPA=6000)) == 1
    assert [a.categoria for _, a in notificador.enviados] == [OCIO, ROPA]
