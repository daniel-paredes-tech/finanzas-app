"""`finanzas-proyector-resumen` de punta a punta en moto (ADR 0017).

La cadena completa, con el código real de cada pieza:
  repositorio de transacciones → stream → publicador → bus → proyector → SUMMARY
  → stream → publicador → ResumenMensualRecalculado

Lo que pide la etapa 5 para darla por terminada (docs/etapas.md), en local: registrar, editar y
borrar actualizan el resumen; mover de mes actualiza los dos; reenviar el mismo evento no
cambia nada.
"""

import io
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_events.client import EventBridgeClient

from compartido.mes import Mes
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.entrada import proyector_resumen
from contextos.informes.entrada.eventos_de_transaccion import EventoNoValido
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from plataforma.publicador.entrada.dependencias import publicar_cambios_con_cliente
from plataforma.publicador.entrada.registros_stream import a_cambios_hasta_el_primer_ilegible
from tests.integracion.conftest import BUS, LeerPublicados, LeerStream
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, USUARIO, datos

TABLA = "finanzas-datos-test"
DICIEMBRE, NOVIEMBRE = Mes(2026, 12), Mes(2026, 11)
DIA = date(2026, 12, 3)
Errores = Callable[[str, Any], list[str]]


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-proyector-resumen"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-proyector-resumen"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@dataclass
class Cadena:
    """Mueve los cambios de la tabla por el publicador y entrega lo publicado al proyector."""

    leer_stream: LeerStream
    leer_publicados: LeerPublicados
    cliente_eventos: EventBridgeClient

    def publicar(self) -> list[dict[str, Any]]:
        """Publica lo nuevo del stream y devuelve los eventos que han llegado al bus."""
        procesado = publicar_cambios_con_cliente(self.cliente_eventos, BUS).ejecutar
        cambios, ilegible = a_cambios_hasta_el_primer_ilegible(self.leer_stream()["Records"])
        assert ilegible is None
        resultado = procesado(cambios)
        assert resultado.fallo is None
        return self.leer_publicados()

    def proyectar(self, eventos: list[dict[str, Any]]) -> None:
        for evento in eventos:
            if evento["source"] == "finanzas.transacciones":
                proyector_resumen.handler(evento, ContextoFalso())


@pytest.fixture
def cadena(
    leer_stream: LeerStream,
    leer_publicados: LeerPublicados,
    cliente_eventos: EventBridgeClient,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Cadena]:
    monkeypatch.setenv("TABLA_DATOS", TABLA)
    proyector_resumen._caso_de_uso.cache_clear()
    yield Cadena(leer_stream, leer_publicados, cliente_eventos)
    proyector_resumen._caso_de_uso.cache_clear()


@pytest.fixture
def transacciones(cliente_dynamodb: DynamoDBClient) -> RepositorioDeTransaccionesDynamoDB:
    peticiones = iter(f"peticion-{n}" for n in range(1, 100))
    return RepositorioDeTransaccionesDynamoDB(
        cliente_dynamodb, TABLA, correlacion=lambda: next(peticiones)
    )


def resumen(cliente: DynamoDBClient, mes: Mes = DICIEMBRE) -> ResumenMensual | None:
    guardado = RepositorioDeResumenesDynamoDB(cliente, TABLA).obtener(USUARIO, mes)
    return None if guardado is None else guardado.resumen


def test_registrar_editar_mover_y_borrar(
    cadena: Cadena,
    transacciones: RepositorioDeTransaccionesDynamoDB,
    cliente_dynamodb: DynamoDBClient,
    errores_de_evento: Errores,
) -> None:
    original = Transaccion.registrar(ID, datos(importe_centimos=1250), INICIO)
    transacciones.crear(USUARIO, original)  # peticion-1
    cadena.proyectar(cadena.publicar())
    assert resumen(cliente_dynamodb) is not None
    assert resumen(cliente_dynamodb).gastos == 1250  # type: ignore[union-attr]

    # Cada cambio del resumen sale como ResumenMensualRecalculado, con la correlación del
    # gasto que lo provocó (CLAUDE.md 3.6).
    (recalculado,) = cadena.publicar()
    assert errores_de_evento("ResumenMensualRecalculado.v1", recalculado) == []
    assert recalculado["detail"]["resumen"]["gastos"] == 1250
    assert recalculado["detail"]["correlationId"] == "peticion-1"

    editada = original.editar(datos(importe_centimos=999), INICIO + timedelta(minutes=1))
    transacciones.guardar_edicion(USUARIO, DIA, editada, 1)
    cadena.proyectar(cadena.publicar())
    assert resumen(cliente_dynamodb).gastos == 999  # type: ignore[union-attr]
    cadena.publicar()

    movida = editada.editar(datos(importe_centimos=999, fecha="2026-11-30"), INICIO)
    transacciones.guardar_edicion(USUARIO, DIA, movida, 2)
    cadena.proyectar(cadena.publicar())
    assert resumen(cliente_dynamodb) == ResumenMensual(DICIEMBRE)
    assert resumen(cliente_dynamodb, NOVIEMBRE).gastos == 999  # type: ignore[union-attr]
    noticias = cadena.publicar()
    assert sorted(e["detail"]["resumen"]["mes"] for e in noticias) == ["2026-11", "2026-12"]

    transacciones.eliminar(USUARIO, date(2026, 11, 30), ID, 3)
    cadena.proyectar(cadena.publicar())
    assert resumen(cliente_dynamodb, NOVIEMBRE) == ResumenMensual(NOVIEMBRE)


def test_reenviar_el_mismo_evento_no_cambia_nada_ni_publica(
    cadena: Cadena,
    transacciones: RepositorioDeTransaccionesDynamoDB,
    cliente_dynamodb: DynamoDBClient,
) -> None:
    transacciones.crear(USUARIO, Transaccion.registrar(ID, datos(), INICIO))
    eventos = cadena.publicar()
    cadena.proyectar(eventos)
    antes = resumen(cliente_dynamodb)
    cadena.publicar()  # el primer ResumenMensualRecalculado

    cadena.proyectar(eventos)  # el mismo evento, otra vez (lo que hará el E2E con put-events)
    cadena.proyectar(eventos)

    assert resumen(cliente_dynamodb) == antes
    assert cadena.publicar() == []  # el resumen no se reescribió: ningún evento repetido


def test_los_eventos_desordenados_acaban_igual(
    cadena: Cadena,
    transacciones: RepositorioDeTransaccionesDynamoDB,
    cliente_dynamodb: DynamoDBClient,
) -> None:
    original = Transaccion.registrar(ID, datos(importe_centimos=1250), INICIO)
    transacciones.crear(USUARIO, original)
    editada = original.editar(datos(importe_centimos=999), INICIO + timedelta(minutes=1))
    transacciones.guardar_edicion(USUARIO, DIA, editada, 1)
    transacciones.eliminar(USUARIO, DIA, ID, 2)
    eventos = cadena.publicar()
    assert [e["detail-type"] for e in eventos].count("TransaccionEliminada") == 1

    cadena.proyectar(list(reversed(eventos)))  # el borrado llega el primero

    assert resumen(cliente_dynamodb) == ResumenMensual(DICIEMBRE)


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(proyector_resumen.logger.registered_formatter)
    proyector_resumen.logger.addHandler(manejador)
    yield salida
    logging.getLogger(proyector_resumen.logger.name).removeHandler(manejador)


def test_logs_con_la_correlacion_y_sin_datos(
    cadena: Cadena, transacciones: RepositorioDeTransaccionesDynamoDB, logs: io.StringIO
) -> None:
    transacciones.crear(
        USUARIO, Transaccion.registrar(ID, datos(importe_centimos=987654, nota="Ana"), INICIO)
    )

    cadena.proyectar(cadena.publicar())

    salida = logs.getvalue()
    assert "Evento proyectado" in salida
    assert '"correlation_id":"peticion-1"' in salida
    for dato in ("987654", "Ana", "RESTAURANTES", USUARIO):
        assert dato not in salida


def test_un_evento_que_no_cumple_el_contrato_falla_sin_datos(
    cadena: Cadena, logs: io.StringIO
) -> None:
    evento = {
        "source": "finanzas.transacciones",
        "detail-type": "TransaccionRegistrada",
        "detail": {"version": 1, "idEvento": "e-9", "usuarioId": USUARIO, "transaccion": {}},
    }

    with pytest.raises(EventoNoValido):
        proyector_resumen.handler(evento, ContextoFalso())

    salida = logs.getvalue()
    assert "Evento no válido" in salida and "e-9" in salida
    assert USUARIO not in salida
