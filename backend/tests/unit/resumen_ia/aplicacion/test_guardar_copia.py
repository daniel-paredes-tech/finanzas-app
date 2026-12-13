"""GuardarCopiaDelResumen: la copia propia de resumen-ia, escrita desde el evento (ADR 0026, D1).

Los eventos pueden llegar repetidos o desordenados: solo una versión mayor que la guardada
cambia la copia (`versionResumen < :v`).
"""

from contextos.resumen_ia.aplicacion.guardar_copia_del_resumen import GuardarCopiaDelResumen
from tests.unit.resumen_ia.dobles import (
    DICIEMBRE,
    NOVIEMBRE,
    OTRO_USUARIO,
    USUARIO,
    CopiasEnMemoria,
    cifras,
)


def test_guarda_la_primera_version() -> None:
    copias = CopiasEnMemoria()

    assert GuardarCopiaDelResumen(copias).ejecutar(USUARIO, cifras(), 1) is True
    assert copias.obtener(USUARIO, NOVIEMBRE) == cifras()


def test_una_version_repetida_o_atrasada_no_cambia_nada() -> None:
    copias = CopiasEnMemoria()
    caso = GuardarCopiaDelResumen(copias)
    caso.ejecutar(USUARIO, cifras(gastos=150000), 5)

    assert caso.ejecutar(USUARIO, cifras(gastos=150000), 5) is False
    assert caso.ejecutar(USUARIO, cifras(gastos=1), 4) is False
    assert copias.obtener(USUARIO, NOVIEMBRE) == cifras(gastos=150000)


def test_una_version_mayor_sustituye_la_copia() -> None:
    copias = CopiasEnMemoria()
    caso = GuardarCopiaDelResumen(copias)
    caso.ejecutar(USUARIO, cifras(gastos=150000), 5)

    assert caso.ejecutar(USUARIO, cifras(gastos=160000, variables=70000), 6) is True
    assert copias.obtener(USUARIO, NOVIEMBRE) == cifras(gastos=160000, variables=70000)


def test_cada_persona_y_cada_mes_tienen_su_copia() -> None:
    copias = CopiasEnMemoria()
    caso = GuardarCopiaDelResumen(copias)

    caso.ejecutar(USUARIO, cifras(), 1)
    caso.ejecutar(USUARIO, cifras(DICIEMBRE), 1)
    caso.ejecutar(OTRO_USUARIO, cifras(), 1)

    assert list(copias.usuarios_del_mes(NOVIEMBRE)) == sorted([USUARIO, OTRO_USUARIO])
    assert list(copias.usuarios_del_mes(DICIEMBRE)) == [USUARIO]
