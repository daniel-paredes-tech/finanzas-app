"""Los dos handlers de resumen-ia con moto (ADR 0026).

- `finanzas-copia-resumen-ia`: `ResumenMensualRecalculado` → copia propia.
- `finanzas-generador-resumen-ia`: lo invoca el Scheduler el día 1 con `{}`; la prueba E2E le
  pasa `{"mes": "YYYY-MM"}`. **Ejecutarlo dos veces el mismo mes envía un solo email** (el
  "terminado cuando" de la etapa 9), con DynamoDB y SNS de moto y Bedrock con el Stubber.
"""

import copy
from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from botocore.stub import Stubber
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from contextos.resumen_ia.aplicacion.generar_resumenes_del_mes import (
    FallosAlEnviar,
    GenerarResumenesDelMes,
)
from contextos.resumen_ia.entrada import copias, generador
from contextos.resumen_ia.entrada.dependencias import generar_con_clientes
from contextos.resumen_ia.entrada.eventos_de_resumen import EventoNoValido
from contextos.resumen_ia.entrada.peticion_del_generador import PeticionNoValida
from contextos.resumen_ia.infraestructura.copias_dynamodb import CopiasDeResumenDynamoDB
from contextos.resumen_ia.infraestructura.redactor_bedrock import HERRAMIENTA
from tests.integracion.conftest import REGION
from tests.integracion.resumen_ia.conftest import ContextoFalso, Tema
from tests.unit.resumen_ia.dobles import (
    EVENTO,
    NOVIEMBRE,
    OCTUBRE,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    cifras,
)

TABLA = "finanzas-datos-test"
MODELO = "eu.amazon.nova-2-lite-v1:0"


# --- Copia ------------------------------------------------------------------------------


@pytest.fixture
def copiar(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    copias._caso_de_uso.cache_clear()
    yield
    copias._caso_de_uso.cache_clear()


def test_guarda_la_copia_del_evento(copiar: None, cliente_dynamodb: DynamoDBClient) -> None:
    copias.handler(EVENTO, ContextoFalso())
    copias.handler(EVENTO, ContextoFalso())  # repetido: sin efecto

    guardada = CopiasDeResumenDynamoDB(cliente_dynamodb, TABLA, RelojFalso()).obtener(
        USUARIO, NOVIEMBRE
    )
    assert guardada is not None
    assert guardada.gastos == 150000


def test_un_evento_que_no_cumple_el_contrato_falla(copiar: None) -> None:
    evento = copy.deepcopy(EVENTO)
    evento["detail"]["version"] = 99

    with pytest.raises(EventoNoValido):
        copias.handler(evento, ContextoFalso())


# --- Generador --------------------------------------------------------------------------


@pytest.fixture
def stubber_bedrock() -> Iterator[Stubber]:
    cliente = boto3.client("bedrock-runtime", region_name=REGION)
    with Stubber(cliente) as stubber:
        yield stubber


def responder(stubber: Stubber, veces: int) -> None:
    for _ in range(veces):
        stubber.add_response(
            "converse",
            {
                "output": {
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "toolUse": {
                                    "toolUseId": "t1",
                                    "name": HERRAMIENTA,
                                    "input": {"comentario": "Buen mes."},
                                }
                            }
                        ],
                    }
                },
                "stopReason": "tool_use",
                "usage": {"inputTokens": 600, "outputTokens": 20, "totalTokens": 620},
                "metrics": {"latencyMs": 900},
            },
            None,
        )


@pytest.fixture
def generar(
    cliente_dynamodb: DynamoDBClient,
    tema: Tema,
    stubber_bedrock: Stubber,
    monkeypatch: pytest.MonkeyPatch,
) -> GenerarResumenesDelMes:
    caso = generar_con_clientes(
        cliente_dynamodb,
        stubber_bedrock.client,  # type: ignore[arg-type]
        boto3.client("sns", region_name=REGION),
        tabla_datos=TABLA,
        arn_tema=tema.arn,
        id_modelo=MODELO,
        reloj=RelojFalso(),
    )
    generador._caso_de_uso.cache_clear()
    # monkeypatch restaura la función original (ya limpia) al terminar el test.
    monkeypatch.setattr(generador, "_caso_de_uso", lambda: caso)
    return caso


def guardar_copias(cliente: DynamoDBClient) -> None:
    repositorio = CopiasDeResumenDynamoDB(cliente, TABLA, RelojFalso())
    repositorio.guardar(USUARIO, cifras(), 1)
    repositorio.guardar(USUARIO, cifras(OCTUBRE, gastos=120000), 1)
    repositorio.guardar(OTRO_USUARIO, cifras(ingresos=300000), 1)


def test_dos_ejecuciones_el_mismo_mes_envian_un_solo_email(
    generar: GenerarResumenesDelMes,
    cliente_dynamodb: DynamoDBClient,
    tema: Tema,
    stubber_bedrock: Stubber,
) -> None:
    guardar_copias(cliente_dynamodb)
    responder(stubber_bedrock, 2)  # una redacción por persona, solo en la primera ejecución

    primera = generador.handler({}, ContextoFalso())
    segunda = generador.handler({}, ContextoFalso())

    assert primera == {
        "mes": "2026-11",
        "enviados": 2,
        "yaEnviados": 0,
        "sinMovimientos": 0,
        "sinComentario": 0,
        "fallidos": 0,
    }
    assert segunda["enviados"] == 0 and segunda["yaEnviados"] == 2
    [email] = tema.cola_usuario()
    assert "Frente a octubre de 2026: gastaste 300,00 € más (+25,00 %)." in email["Message"]
    assert len(tema.cola_otro()) == 1
    stubber_bedrock.assert_no_pending_responses()


def test_un_mes_explicito(
    generar: GenerarResumenesDelMes,
    cliente_dynamodb: DynamoDBClient,
    tema: Tema,
    stubber_bedrock: Stubber,
) -> None:
    guardar_copias(cliente_dynamodb)
    responder(stubber_bedrock, 1)

    resultado = generador.handler({"mes": "2026-10"}, ContextoFalso())

    assert resultado["mes"] == "2026-10" and resultado["enviados"] == 1
    assert len(tema.cola_usuario()) == 1 and tema.cola_otro() == []


@pytest.mark.parametrize(
    "evento", [{"mes": "2026-13"}, {"mes": 202611}, {"otro": 1}, {"mes": "2026-11", "x": 1}, []]
)
def test_una_peticion_no_valida_falla_sin_enviar(
    generar: GenerarResumenesDelMes, tema: Tema, evento: Any
) -> None:
    with pytest.raises(PeticionNoValida):
        generador.handler(evento, ContextoFalso())

    assert tema.cola_usuario() == []


def test_si_alguien_falla_el_handler_falla_para_que_el_scheduler_reintente(
    generar: GenerarResumenesDelMes,
    cliente_dynamodb: DynamoDBClient,
    tema: Tema,
    stubber_bedrock: Stubber,
) -> None:
    guardar_copias(cliente_dynamodb)
    stubber_bedrock.add_client_error(
        "converse", service_error_code="ThrottlingException", http_status_code=400
    )
    responder(stubber_bedrock, 1)

    with pytest.raises(FallosAlEnviar):
        generador.handler({}, ContextoFalso())

    # Una persona recibió su email; la otra, nada (y sin marca: el reintento lo enviará).
    assert len(tema.cola_usuario()) + len(tema.cola_otro()) == 1
