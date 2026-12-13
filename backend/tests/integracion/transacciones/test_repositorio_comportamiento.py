"""Comportamiento del puerto RepositorioDeTransacciones.

La misma batería se ejecuta contra las dos implementaciones: el repositorio en memoria (el
que usan los tests de los casos de uso) y el adaptador de DynamoDB (con moto). Si el falso
se desviara del real, los tests de los casos de uso probarían algo que no es verdad.
"""

from datetime import date, timedelta

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient

from compartido.mes import Mes
from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.errores import (
    TransaccionNoEncontrada,
    TransaccionYaExiste,
    VersionDistinta,
)
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from tests.unit.transacciones.aplicacion.fabricas import (
    ID,
    INICIO,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    datos,
)
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria

DIA = date(2026, 12, 3)
OTRO_DIA = date(2026, 11, 28)


@pytest.fixture(params=["memoria", "dynamodb"])
def repositorio(request: pytest.FixtureRequest) -> RepositorioDeTransacciones:
    if request.param == "memoria":
        return RepositorioEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    # Con un correlationId, como en la Lambda (ADR 0015): los reintentos de la misma escritura
    # deben seguir reconociéndose como propios.
    return RepositorioDeTransaccionesDynamoDB(
        cliente, "finanzas-datos-test", correlacion=lambda: "peticion-1"
    )


def nueva(id_: str = ID, **cambios: object) -> Transaccion:
    return Transaccion.registrar(id_, datos(**cambios), INICIO)


def editada(original: Transaccion, **cambios: object) -> Transaccion:
    return original.editar(datos(**cambios), INICIO + timedelta(minutes=1))


# --- Crear y obtener -------------------------------------------------------------------


def test_crear_y_obtener_devuelve_lo_mismo(repositorio: RepositorioDeTransacciones) -> None:
    transaccion = nueva(nota="Cena", etiquetas=["viaje", "café"])
    repositorio.crear(USUARIO, transaccion)

    assert repositorio.obtener(USUARIO, DIA, ID) == transaccion


def test_un_ingreso_sin_naturaleza_ni_nota_ni_etiquetas(
    repositorio: RepositorioDeTransacciones,
) -> None:
    ingreso = nueva(
        tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None, etiquetas=[], nota=None
    )
    repositorio.crear(USUARIO, ingreso)

    assert repositorio.obtener(USUARIO, DIA, ID) == ingreso


def test_crear_dos_veces_no_duplica(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear(USUARIO, nueva())

    with pytest.raises(TransaccionYaExiste):
        repositorio.crear(USUARIO, nueva(nota="otra"))

    guardada = repositorio.obtener(USUARIO, DIA, ID)
    assert guardada is not None
    assert guardada.datos.nota is None  # no se ha sobrescrito


def test_crear_otra_vez_exactamente_la_misma_no_es_error(
    repositorio: RepositorioDeTransacciones,
) -> None:
    # Un reintento interno de boto3 tras una escritura que sí se aplicó (se perdió la
    # respuesta): la condición falla, pero lo guardado es justo lo que se quería guardar.
    transaccion = nueva()
    repositorio.crear(USUARIO, transaccion)

    repositorio.crear(USUARIO, transaccion)

    assert repositorio.obtener(USUARIO, DIA, ID) == transaccion


def desde_ticket(fecha: date = DIA) -> Transaccion:
    """La transacción de un ticket: su id es el del ticket (ADR 0024)."""
    return Transaccion.registrar(ID, datos(fecha=fecha), INICIO, origen=Origen.TICKET, origen_id=ID)


def test_un_ticket_confirmado_otra_vez_con_otra_fecha_no_duplica(
    repositorio: RepositorioDeTransacciones,
) -> None:
    # Revisión de arquitectura de la etapa 8, B1: la fecha está en la SK, así que sin la
    # guarda TXID# dos confirmaciones con fechas distintas crearían dos TX# con el mismo id.
    repositorio.crear(USUARIO, desde_ticket(DIA))

    with pytest.raises(TransaccionYaExiste):
        repositorio.crear(USUARIO, desde_ticket(OTRO_DIA))

    assert repositorio.obtener(USUARIO, OTRO_DIA, ID) is None


def test_un_ticket_borrado_no_se_vuelve_a_crear(repositorio: RepositorioDeTransacciones) -> None:
    # Confirmar desde una pantalla antigua tras borrar el movimiento no lo recrea.
    repositorio.crear(USUARIO, desde_ticket())
    repositorio.eliminar(USUARIO, DIA, ID, 1)

    with pytest.raises(TransaccionYaExiste):
        repositorio.crear(USUARIO, desde_ticket())


def test_un_ticket_movido_no_se_vuelve_a_crear_en_su_fecha_original(
    repositorio: RepositorioDeTransacciones,
) -> None:
    original = desde_ticket(DIA)
    repositorio.crear(USUARIO, original)
    repositorio.guardar_edicion(USUARIO, DIA, editada(original, fecha=OTRO_DIA), 1)

    with pytest.raises(TransaccionYaExiste):
        repositorio.crear(USUARIO, desde_ticket(DIA))


def test_reintento_exacto_de_un_ticket_no_es_error(repositorio: RepositorioDeTransacciones) -> None:
    transaccion = desde_ticket()
    repositorio.crear(USUARIO, transaccion)

    repositorio.crear(USUARIO, transaccion)  # un reintento interno de boto3

    assert repositorio.obtener(USUARIO, DIA, ID) == transaccion


def test_obtener_lo_que_no_existe_o_es_de_otro(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear(USUARIO, nueva())

    assert repositorio.obtener(USUARIO, OTRO_DIA, ID) is None
    assert repositorio.obtener(OTRO_USUARIO, DIA, ID) is None


# --- Editar sin cambiar la fecha ---------------------------------------------------------


def test_editar_con_la_version_esperada(repositorio: RepositorioDeTransacciones) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    cambiada = editada(original, metodo_pago="BIZUM")

    repositorio.guardar_edicion(USUARIO, DIA, cambiada, 1)

    assert repositorio.obtener(USUARIO, DIA, ID) == cambiada


def test_editar_con_una_version_vieja(repositorio: RepositorioDeTransacciones) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    repositorio.guardar_edicion(USUARIO, DIA, editada(original, nota="primera"), 1)

    with pytest.raises(VersionDistinta):
        repositorio.guardar_edicion(USUARIO, DIA, editada(original, nota="segunda"), 1)

    guardada = repositorio.obtener(USUARIO, DIA, ID)
    assert guardada is not None
    assert guardada.datos.nota == "primera"


def test_repetir_exactamente_la_misma_edicion_no_es_error(
    repositorio: RepositorioDeTransacciones,
) -> None:
    # Como al crear: el reintento de una edición ya aplicada no debe dar un 412 falso.
    original = nueva()
    repositorio.crear(USUARIO, original)
    cambiada = editada(original, metodo_pago="BIZUM")
    repositorio.guardar_edicion(USUARIO, DIA, cambiada, 1)

    repositorio.guardar_edicion(USUARIO, DIA, cambiada, 1)

    assert repositorio.obtener(USUARIO, DIA, ID) == cambiada


def test_editar_lo_que_no_existe(repositorio: RepositorioDeTransacciones) -> None:
    with pytest.raises(TransaccionNoEncontrada):
        repositorio.guardar_edicion(USUARIO, DIA, editada(nueva()), 1)

    assert repositorio.obtener(USUARIO, DIA, ID) is None  # no la ha creado


# --- Editar cambiando la fecha (mover, ADR 0002) -----------------------------------------


def test_mover_quita_la_vieja_y_pone_la_nueva(repositorio: RepositorioDeTransacciones) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    movida = editada(original, fecha=OTRO_DIA.isoformat())

    repositorio.guardar_edicion(USUARIO, DIA, movida, 1)

    assert repositorio.obtener(USUARIO, DIA, ID) is None
    assert repositorio.obtener(USUARIO, OTRO_DIA, ID) == movida
    assert repositorio.listar_mes(USUARIO, Mes(2026, 12), limite=100) == []
    assert repositorio.listar_mes(USUARIO, Mes(2026, 11), limite=100) == [movida]


def test_mover_con_una_version_vieja_no_toca_nada(
    repositorio: RepositorioDeTransacciones,
) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    repositorio.guardar_edicion(USUARIO, DIA, editada(original, nota="primera"), 1)

    with pytest.raises(VersionDistinta):
        repositorio.guardar_edicion(USUARIO, DIA, editada(original, fecha="2026-11-28"), 1)

    assert repositorio.obtener(USUARIO, OTRO_DIA, ID) is None
    assert repositorio.obtener(USUARIO, DIA, ID) is not None


def test_mover_lo_que_no_existe(repositorio: RepositorioDeTransacciones) -> None:
    with pytest.raises(TransaccionNoEncontrada):
        repositorio.guardar_edicion(USUARIO, DIA, editada(nueva(), fecha="2026-11-28"), 1)

    assert repositorio.obtener(USUARIO, OTRO_DIA, ID) is None


def test_mover_a_una_ruta_ocupada_no_toca_nada(repositorio: RepositorioDeTransacciones) -> None:
    original = nueva()
    ocupante = nueva(fecha="2026-11-28", nota="ocupante")
    repositorio.crear(USUARIO, original)
    repositorio.crear(USUARIO, ocupante)

    with pytest.raises(TransaccionYaExiste):
        repositorio.guardar_edicion(USUARIO, DIA, editada(original, fecha="2026-11-28"), 1)

    assert repositorio.obtener(USUARIO, DIA, ID) == original
    assert repositorio.obtener(USUARIO, OTRO_DIA, ID) == ocupante


# --- Eliminar ------------------------------------------------------------------------------


def test_eliminar(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear(USUARIO, nueva())

    repositorio.eliminar(USUARIO, DIA, ID, 1)

    assert repositorio.obtener(USUARIO, DIA, ID) is None


def test_eliminar_con_una_version_vieja(repositorio: RepositorioDeTransacciones) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    repositorio.guardar_edicion(USUARIO, DIA, editada(original), 1)

    with pytest.raises(VersionDistinta):
        repositorio.eliminar(USUARIO, DIA, ID, 1)

    assert repositorio.obtener(USUARIO, DIA, ID) is not None


def test_eliminar_lo_que_no_existe(repositorio: RepositorioDeTransacciones) -> None:
    with pytest.raises(TransaccionNoEncontrada):
        repositorio.eliminar(USUARIO, DIA, ID, 1)


# --- Listar el mes -------------------------------------------------------------------------


def test_listar_solo_el_mes_y_el_usuario_pedidos(repositorio: RepositorioDeTransacciones) -> None:
    primer_dia = nueva(ID, fecha="2026-12-01")
    ultimo_dia = nueva(OTRO_ID, fecha="2026-12-31")
    for transaccion in (primer_dia, ultimo_dia):
        repositorio.crear(USUARIO, transaccion)
    repositorio.crear(USUARIO, nueva("1a2b3c4d-0000-4000-8000-000000000001", fecha="2026-11-30"))
    repositorio.crear(USUARIO, nueva("1a2b3c4d-0000-4000-8000-000000000002", fecha="2027-01-01"))
    repositorio.crear(OTRO_USUARIO, nueva(fecha="2026-12-15"))

    resultado = repositorio.listar_mes(USUARIO, Mes(2026, 12), limite=100)

    assert sorted(t.id for t in resultado) == sorted([ID, OTRO_ID])


def test_listar_febrero_de_un_bisiesto(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear(USUARIO, nueva(ID, fecha="2028-02-29"))
    repositorio.crear(USUARIO, nueva(OTRO_ID, fecha="2028-03-01"))

    assert [t.id for t in repositorio.listar_mes(USUARIO, Mes(2028, 2), limite=100)] == [ID]


def test_listar_un_mes_vacio(repositorio: RepositorioDeTransacciones) -> None:
    assert repositorio.listar_mes(USUARIO, Mes(2026, 12), limite=100) == []


def test_listar_con_limite_devuelve_las_de_fecha_mas_reciente(
    repositorio: RepositorioDeTransacciones,
) -> None:
    repositorio.crear(USUARIO, nueva(ID, fecha="2026-12-01"))
    repositorio.crear(USUARIO, nueva(OTRO_ID, fecha="2026-12-31"))
    tercera = "1a2b3c4d-0000-4000-8000-000000000003"
    repositorio.crear(USUARIO, nueva(tercera, fecha="2026-12-15"))

    resultado = repositorio.listar_mes(USUARIO, Mes(2026, 12), limite=2)

    assert sorted(t.id for t in resultado) == sorted([OTRO_ID, tercera])


# --- Origen (ADR 0005) ---------------------------------------------------------------------


def test_una_transaccion_desde_plantilla_conserva_su_origen(
    repositorio: RepositorioDeTransacciones,
) -> None:
    plantilla = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
    transaccion = Transaccion.registrar(
        ID, datos(), INICIO, origen=Origen.PLANTILLA, origen_id=plantilla
    )
    repositorio.crear(USUARIO, transaccion)

    assert repositorio.obtener(USUARIO, DIA, ID) == transaccion
    assert repositorio.listar_mes(USUARIO, Mes(2026, 12), limite=100) == [transaccion]
