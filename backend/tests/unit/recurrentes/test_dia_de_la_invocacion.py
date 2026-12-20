"""El handler del ejecutor no decide el día: delega en el dominio (auditoría H-06).

La regla (`programadoPara`, `hoy`, sin campos) se prueba sin mocks en
`dominio/test_dia_de_la_invocacion.py`. Aquí solo se comprueba que el handler usa esa misma
función, y no una copia propia.
"""

import os

os.environ.setdefault("POWERTOOLS_TRACE_DISABLED", "true")
os.environ.setdefault("POWERTOOLS_METRICS_NAMESPACE", "finanzas-test")

from contextos.recurrentes.dominio import calendario  # noqa: E402
from contextos.recurrentes.entrada import ejecutor  # noqa: E402


def test_el_handler_usa_la_funcion_del_dominio() -> None:
    assert ejecutor.dia_de_la_invocacion is calendario.dia_de_la_invocacion


def test_el_handler_ya_no_define_la_regla_del_dia() -> None:
    propios = {
        nombre
        for nombre in ("Dia", "InvocacionNoValida", "dia_de_la_invocacion")
        if getattr(ejecutor, nombre, None) is not None
        and getattr(ejecutor, nombre).__module__ == ejecutor.__name__
    }

    assert propios == set()
