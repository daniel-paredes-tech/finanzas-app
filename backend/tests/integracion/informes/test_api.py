"""El handler de `finanzas-informes-api` contra moto (ADR 0017). Cada respuesta se valida además
contra contratos/api/openapi.yaml."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from compartido.mes import Mes
from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.movimiento import TipoMovimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.entrada import api
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)
from tests.integracion.eventos_http import USUARIO, Respuesta, evento
from tests.unit.informes.falsos import AHORA, OTRO_USUARIO, movimiento

TABLA = "finanzas-datos-test"
Errores = Callable[[str, Any], list[str]]
Llamar = Callable[..., Respuesta]


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-informes-api"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-informes-api"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@pytest.fixture
def llamar(
    cliente_dynamodb: DynamoDBClient, tabla_idempotencia: Table, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Llamar]:
    monkeypatch.setenv("TABLA_DATOS", TABLA)
    monkeypatch.setenv("TABLA_IDEMPOTENCIA", tabla_idempotencia.name)
    api._app.cache_clear()

    def invocar(ruta: str, **opciones: Any) -> Respuesta:
        return Respuesta.de(api.handler(evento("GET", ruta, **opciones), ContextoFalso()))

    yield invocar
    api._app.cache_clear()


def guardar(cliente: DynamoDBClient, mes: Mes, usuario: str = USUARIO) -> None:
    resumen = ResumenMensual.calcular(
        mes,
        [
            movimiento(
                "n",
                tipo=TipoMovimiento.INGRESO,
                importe_centimos=200000,
                categoria="NOMINA",
                fecha=date(mes.anio, mes.numero, 1),
            ),
            movimiento("g", importe_centimos=50000, fecha=date(mes.anio, mes.numero, 2)),
        ],
    )
    RepositorioDeResumenesDynamoDB(cliente, TABLA).guardar(
        usuario, ResumenGuardado(resumen, 1, AHORA, AHORA), None
    )


def es_problema(respuesta: Respuesta, errores: Errores, status: int, codigo: str) -> bool:
    return (
        respuesta.status == status
        and respuesta.cabeceras["content-type"] == "application/problem+json"
        and errores("Problema", respuesta.cuerpo) == []
        and respuesta.cuerpo["type"] == f"urn:finanzas:problema:{codigo}"
    )


def test_resumen_de_un_mes(
    llamar: Llamar, cliente_dynamodb: DynamoDBClient, errores_de_esquema: Errores
) -> None:
    guardar(cliente_dynamodb, Mes(2026, 12))

    respuesta = llamar("/v1/informes/resumen", query={"mes": "2026-12"})

    assert respuesta.status == 200
    assert errores_de_esquema("ResumenDelMes", respuesta.cuerpo) == []
    assert respuesta.cuerpo["ingresos"] == 200000
    assert respuesta.cuerpo["gastos"] == 50000
    assert respuesta.cuerpo["tasaAhorroPuntosBasicos"] == 7500
    assert respuesta.cuerpo["porMetodoPago"] == {"TARJETA": 50000}
    assert respuesta.cuerpo["recalculadoEn"] == "2026-12-03T10:00:00Z"


def test_un_mes_sin_resumen_es_cero(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = llamar("/v1/informes/resumen", query={"mes": "2026-12"})

    assert respuesta.status == 200
    assert errores_de_esquema("ResumenDelMes", respuesta.cuerpo) == []
    assert respuesta.cuerpo["numTransacciones"] == 0
    assert respuesta.cuerpo["tasaAhorroPuntosBasicos"] is None
    assert respuesta.cuerpo["recalculadoEn"] is None


def test_no_se_ve_el_resumen_de_otra_persona(
    llamar: Llamar, cliente_dynamodb: DynamoDBClient
) -> None:
    guardar(cliente_dynamodb, Mes(2026, 12), usuario=OTRO_USUARIO)

    respuesta = llamar("/v1/informes/resumen", query={"mes": "2026-12"})

    assert respuesta.cuerpo["numTransacciones"] == 0


def test_evolucion(
    llamar: Llamar, cliente_dynamodb: DynamoDBClient, errores_de_esquema: Errores
) -> None:
    guardar(cliente_dynamodb, Mes(2026, 11))

    respuesta = llamar("/v1/informes/evolucion", query={"hasta": "2026-12", "meses": "3"})

    assert respuesta.status == 200
    assert errores_de_esquema("Evolucion", respuesta.cuerpo) == []
    assert respuesta.cuerpo["meses"] == [
        {"mes": "2026-10", "ingresos": 0, "gastos": 0, "tasaAhorroPuntosBasicos": None},
        {"mes": "2026-11", "ingresos": 200000, "gastos": 50000, "tasaAhorroPuntosBasicos": 7500},
        {"mes": "2026-12", "ingresos": 0, "gastos": 0, "tasaAhorroPuntosBasicos": None},
    ]


def test_evolucion_de_6_meses_por_defecto(llamar: Llamar) -> None:
    respuesta = llamar("/v1/informes/evolucion", query={"hasta": "2026-03"})

    assert [m["mes"] for m in respuesta.cuerpo["meses"]] == [
        "2025-10",
        "2025-11",
        "2025-12",
        "2026-01",
        "2026-02",
        "2026-03",
    ]


@pytest.mark.parametrize(
    ("ruta", "query", "campo"),
    [
        ("/v1/informes/resumen", {}, "mes"),
        ("/v1/informes/resumen", {"mes": "2026-13"}, "mes"),
        ("/v1/informes/evolucion", {}, "hasta"),
        ("/v1/informes/evolucion", {"hasta": "diciembre"}, "hasta"),
        ("/v1/informes/evolucion", {"hasta": "2026-12", "meses": "25"}, "meses"),
        ("/v1/informes/evolucion", {"hasta": "2026-12", "meses": "x"}, "meses"),
    ],
)
def test_parametros_no_validos(
    llamar: Llamar, errores_de_esquema: Errores, ruta: str, query: dict[str, str], campo: str
) -> None:
    respuesta = llamar(ruta, query=query)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert [e["campo"] for e in respuesta.cuerpo["errores"]] == [campo]


def test_sin_identidad_valida_es_401(llamar: Llamar, errores_de_esquema: Errores) -> None:
    id_token = {"sub": USUARIO, "token_use": "id"}

    for opciones in ({"usuario": None}, {"claims": id_token}):
        respuesta = llamar("/v1/informes/resumen", query={"mes": "2026-12"}, **opciones)
        assert es_problema(respuesta, errores_de_esquema, 401, "no-autenticado")


def test_una_ruta_que_no_existe_es_404(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = llamar("/v1/informes/otra")

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


def test_un_error_no_previsto_es_500_sin_detalles(
    llamar: Llamar, cliente_dynamodb: DynamoDBClient, errores_de_esquema: Errores
) -> None:
    cliente_dynamodb.put_item(
        TableName=TABLA,
        Item={
            "PK": {"S": f"USER#{USUARIO}"},
            "SK": {"S": "SUMMARY#2026-12"},
            "tipoEntidad": {"S": "ResumenMensual"},
            "schemaVersion": {"N": "1"},
        },
    )

    respuesta = llamar("/v1/informes/resumen", query={"mes": "2026-12"})

    assert es_problema(respuesta, errores_de_esquema, 500, "error-interno")


# --- Cupo diario por persona (ADR 0019) ----------------------------------------------------


def test_al_agotar_el_cupo_de_lecturas_responde_429(
    llamar: Llamar, errores_de_esquema: Errores, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CUPO_LECTURAS_DIA", "1")
    assert llamar("/v1/informes/resumen", query={"mes": "2026-12"}).status == 200

    agotado = llamar("/v1/informes/resumen", query={"mes": "2026-12"})

    assert agotado.status == 429
    assert agotado.cabeceras["content-type"] == "application/problem+json"
    assert errores_de_esquema("Problema", agotado.cuerpo) == []
    assert agotado.cuerpo["type"] == "urn:finanzas:problema:cupo-agotado"
    assert "retry-after" in agotado.cabeceras
    otro = llamar("/v1/informes/resumen", query={"mes": "2026-12"}, usuario=OTRO_USUARIO)
    assert otro.status == 200
