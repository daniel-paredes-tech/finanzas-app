"""Tests de GenerarRecurrentesDelDia: los criterios de "terminado" de la etapa 7.

- invocar el ejecutor dos veces el mismo día crea el recurrente una sola vez;
- cambiar `diaDelMes` después de generado el mes no lo duplica;
- un recurrente con día 31 se crea el 30 de noviembre.
"""

from datetime import UTC, date, datetime

from compartido.mes import Mes
from contextos.recurrentes.aplicacion.crear_recurrente import CrearRecurrente
from contextos.recurrentes.aplicacion.editar_recurrente import EditarRecurrente
from contextos.recurrentes.aplicacion.generar_recurrentes_del_dia import (
    GenerarRecurrentesDelDia,
    ResultadoDelDia,
)
from contextos.recurrentes.dominio.recurrente import Recurrente
from tests.unit.recurrentes.dobles import RecurrentesEnMemoria
from tests.unit.recurrentes.fabricas import (
    ID,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
)

NOVIEMBRE = Mes(2026, 11)


def preparar(*recurrentes: tuple[str, str, int]) -> RecurrentesEnMemoria:
    """(usuario, id, diaDelMes) de cada recurrente, todos activos."""
    repositorio, reloj = RecurrentesEnMemoria(), RelojFalso()
    for usuario, id_, dia in recurrentes:
        CrearRecurrente(repositorio, reloj).ejecutar(usuario, id_, datos(dia_del_mes=dia))
    return repositorio


# Para los casos en que la fecha de alta no importa: cualquier recurrente se creó antes.
SIEMPRE = datetime(2099, 1, 1, tzinfo=UTC)


def generar(
    repositorio: RecurrentesEnMemoria, hoy: date, creado_hasta: datetime = SIEMPRE
) -> ResultadoDelDia:
    return GenerarRecurrentesDelDia(repositorio).ejecutar(hoy, "c-1", creado_hasta)


def marca(repositorio: RecurrentesEnMemoria, usuario: str = USUARIO, id_: str = ID) -> Recurrente:
    return repositorio.items[(usuario, id_)]


def test_genera_los_del_dia_de_todas_las_personas() -> None:
    repositorio = preparar((USUARIO, ID, 15), (OTRO_USUARIO, ID, 15), (USUARIO, OTRO_ID, 16))

    assert generar(repositorio, date(2026, 12, 15)) == ResultadoDelDia(2, 2)
    assert marca(repositorio).ultimo_mes_generado == Mes(2026, 12)
    assert marca(repositorio).ultima_fecha_generada == date(2026, 12, 15)
    assert marca(repositorio, OTRO_USUARIO).ultimo_mes_generado == Mes(2026, 12)
    assert marca(repositorio, USUARIO, OTRO_ID).ultimo_mes_generado is None
    assert repositorio.correlaciones[(USUARIO, ID)] == "c-1"


def test_dos_veces_el_mismo_dia_genera_una_sola_vez() -> None:
    repositorio = preparar((USUARIO, ID, 15))

    generar(repositorio, date(2026, 12, 15))
    version = marca(repositorio).version

    assert generar(repositorio, date(2026, 12, 15)) == ResultadoDelDia(1, 0)
    assert marca(repositorio).version == version


def test_cambiar_el_dia_despues_de_generado_no_lo_duplica() -> None:
    repositorio = preparar((USUARIO, ID, 5))
    generar(repositorio, date(2026, 12, 5))
    actual = marca(repositorio)
    EditarRecurrente(repositorio, RelojFalso()).ejecutar(
        USUARIO, ID, actual.version, datos(dia_del_mes=20)
    )

    assert generar(repositorio, date(2026, 12, 20)) == ResultadoDelDia(1, 0)
    assert marca(repositorio).ultima_fecha_generada == date(2026, 12, 5)
    # El mes siguiente sí, en su día nuevo.
    assert generar(repositorio, date(2027, 1, 20)) == ResultadoDelDia(1, 1)
    assert marca(repositorio).ultima_fecha_generada == date(2027, 1, 20)


def test_el_31_se_crea_el_30_de_noviembre() -> None:
    repositorio = preparar((USUARIO, ID, 31), (USUARIO, OTRO_ID, 30))

    assert generar(repositorio, date(2026, 11, 30)) == ResultadoDelDia(2, 2)
    assert marca(repositorio).ultima_fecha_generada == date(2026, 11, 30)
    assert marca(repositorio).ultimo_mes_generado == NOVIEMBRE
    assert marca(repositorio, USUARIO, OTRO_ID).ultima_fecha_generada == date(2026, 11, 30)


def test_el_29_30_y_31_se_crean_el_28_de_febrero() -> None:
    repositorio = preparar((USUARIO, ID, 29), (USUARIO, OTRO_ID, 31))

    assert generar(repositorio, date(2027, 2, 28)) == ResultadoDelDia(2, 2)
    assert marca(repositorio).ultima_fecha_generada == date(2027, 2, 28)


def test_en_bisiesto_el_29_se_crea_su_dia() -> None:
    repositorio = preparar((USUARIO, ID, 29))

    assert generar(repositorio, date(2028, 2, 28)) == ResultadoDelDia(0, 0)
    assert generar(repositorio, date(2028, 2, 29)) == ResultadoDelDia(1, 1)


def test_uno_pausado_no_se_genera() -> None:
    repositorio = preparar()
    CrearRecurrente(repositorio, RelojFalso()).ejecutar(
        USUARIO, ID, datos(dia_del_mes=15, activo=False)
    )

    assert generar(repositorio, date(2026, 12, 15)) == ResultadoDelDia(1, 0)
    assert marca(repositorio).ultimo_mes_generado is None


def test_un_mes_anterior_no_rebaja_la_marca() -> None:
    """Con "hoy" en un mes ya pasado (invocación manual), no se marca hacia atrás."""
    repositorio = preparar((USUARIO, ID, 15))
    generar(repositorio, date(2026, 12, 15))

    assert generar(repositorio, date(2026, 11, 15)) == ResultadoDelDia(1, 0)
    assert marca(repositorio).ultimo_mes_generado == Mes(2026, 12)


def test_uno_creado_despues_del_dia_que_se_procesa_no_se_genera() -> None:
    """Revisión de seguridad de la etapa 7, R1: recuperar el 30/11 el 3/12 no genera noviembre
    a un recurrente creado el 1/12 (los de prueba se crean el 09/12 a las 10:00)."""
    repositorio = preparar((USUARIO, ID, 30))

    resultado = generar(repositorio, date(2026, 11, 30), datetime(2026, 11, 30, 5, tzinfo=UTC))

    assert resultado == ResultadoDelDia(1, 0)
    assert marca(repositorio).ultimo_mes_generado is None
