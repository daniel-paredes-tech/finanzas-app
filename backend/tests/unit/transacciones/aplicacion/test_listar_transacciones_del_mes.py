"""Tests de ListarTransaccionesDelMes: filtro y orden."""

import pytest

from compartido.mes import Mes
from contextos.transacciones.aplicacion.listar_transacciones_del_mes import (
    LIMITE_DEL_LISTADO,
    ListadoDelMes,
    ListarTransaccionesDelMes,
)
from contextos.transacciones.aplicacion.registrar_transaccion import RegistrarTransaccion
from contextos.transacciones.dominio.errores import TransaccionInvalida
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from tests.unit.transacciones.aplicacion.fabricas import OTRO_USUARIO, USUARIO, RelojFalso, datos
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria

DICIEMBRE = Mes(2026, 12)

# ID_2 e ID_3 son del mismo día. ID_2 se registra antes y es el menor alfabéticamente, así
# que el repositorio (orden por SK, es decir, por id dentro del día) lo devuelve primero: el
# test solo pasa si el caso de uso ordena de verdad por creado_en, y no por casualidad.
ID_1 = "f0000000-0000-4000-8000-000000000001"
ID_2 = "10000000-0000-4000-8000-000000000002"
ID_3 = "d0000000-0000-4000-8000-000000000003"
ID_4 = "c0000000-0000-4000-8000-000000000004"
ID_NOV = "b0000000-0000-4000-8000-000000000005"
ID_OTRO = "a0000000-0000-4000-8000-000000000006"


def preparar(limite: int = LIMITE_DEL_LISTADO) -> ListarTransaccionesDelMes:
    repositorio = RepositorioEnMemoria()
    registrar = RegistrarTransaccion(repositorio, RelojFalso())
    registrar.ejecutar(USUARIO, ID_1, datos(fecha="2026-12-01", etiquetas=["viaje"]))
    registrar.ejecutar(
        USUARIO, ID_2, datos(fecha="2026-12-15", metodo_pago="EFECTIVO", etiquetas=[])
    )
    registrar.ejecutar(USUARIO, ID_3, datos(fecha="2026-12-15", etiquetas=["viaje", "cena"]))
    registrar.ejecutar(USUARIO, ID_4, datos(fecha="2026-12-31", etiquetas=[]))
    registrar.ejecutar(USUARIO, ID_NOV, datos(fecha="2026-11-30"))
    registrar.ejecutar(OTRO_USUARIO, ID_OTRO, datos(fecha="2026-12-10"))
    return ListarTransaccionesDelMes(repositorio, limite=limite)


def ids(listado: ListadoDelMes) -> list[str]:
    return [t.id for t in listado.transacciones]


def test_lista_el_mes_del_usuario_de_la_mas_reciente_a_la_mas_antigua() -> None:
    # Mismo día: primero la registrada más tarde (ID_3 se registró después que ID_2).
    assert ids(preparar().ejecutar(USUARIO, DICIEMBRE)) == [ID_4, ID_3, ID_2, ID_1]


def test_mes_sin_transacciones() -> None:
    assert preparar().ejecutar(USUARIO, Mes(2027, 1)) == ListadoDelMes([], truncado=False)


def test_filtra_por_etiqueta_normalizandola_como_al_guardar() -> None:
    listar = preparar()

    assert ids(listar.ejecutar(USUARIO, DICIEMBRE, etiqueta="viaje")) == [ID_3, ID_1]
    assert ids(listar.ejecutar(USUARIO, DICIEMBRE, etiqueta=" #VIAJE ")) == [ID_3, ID_1]


def test_filtra_por_metodo_de_pago() -> None:
    resultado = preparar().ejecutar(USUARIO, DICIEMBRE, metodo_pago=MetodoPago.EFECTIVO)

    assert ids(resultado) == [ID_2]


def test_los_filtros_se_combinan() -> None:
    resultado = preparar().ejecutar(
        USUARIO, DICIEMBRE, etiqueta="viaje", metodo_pago=MetodoPago.TARJETA
    )

    assert ids(resultado) == [ID_3, ID_1]


def test_una_etiqueta_de_filtro_invalida_es_un_error_de_validacion() -> None:
    with pytest.raises(TransaccionInvalida) as error:
        preparar().ejecutar(USUARIO, DICIEMBRE, etiqueta="mal_formada")

    assert [e.campo for e in error.value.errores] == ["etiqueta"]


# --- Tope (ADR 0008) ----------------------------------------------------------------------


def test_el_tope_es_de_500() -> None:
    assert LIMITE_DEL_LISTADO == 500


def test_sin_pasar_del_tope_no_esta_truncado() -> None:
    listado = preparar(limite=4).ejecutar(USUARIO, DICIEMBRE)

    assert ids(listado) == [ID_4, ID_3, ID_2, ID_1]
    assert listado.truncado is False


def test_al_pasar_del_tope_devuelve_las_de_fecha_mas_reciente_y_avisa() -> None:
    # 4 en diciembre y tope 3: falta la del día 1, la más antigua.
    listado = preparar(limite=3).ejecutar(USUARIO, DICIEMBRE)

    assert ids(listado) == [ID_4, ID_3, ID_2]
    assert listado.truncado is True


def test_los_filtros_se_aplican_despues_del_tope() -> None:
    # ID_1 tiene la etiqueta, pero queda fuera del tope: el listado lo avisa con truncado.
    listado = preparar(limite=3).ejecutar(USUARIO, DICIEMBRE, etiqueta="viaje")

    assert ids(listado) == [ID_3]
    assert listado.truncado is True
