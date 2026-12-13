"""El redactor de Bedrock (Stubber de botocore: moto no imita Bedrock) y el notificador SNS
(moto, con una cola SQS por persona filtrada como su email). ADR 0026, D4.
"""

import json
from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError
from botocore.stub import Stubber

from contextos.resumen_ia.aplicacion.notificador import EnvioIncierto
from contextos.resumen_ia.aplicacion.redactor import RedaccionImposible
from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes
from contextos.resumen_ia.infraestructura.datos_para_la_ia import datos_para_la_ia
from contextos.resumen_ia.infraestructura.notificador_sns import NotificadorSNS
from contextos.resumen_ia.infraestructura.redactor_bedrock import (
    HERRAMIENTA,
    MAX_TOKENS,
    TEMPERATURA,
    RedactorBedrock,
    esquema_para_bedrock,
)
from tests.integracion.conftest import REGION
from tests.integracion.resumen_ia.conftest import Tema
from tests.unit.resumen_ia.dobles import OCTUBRE, USUARIO, cifras

MODELO = "eu.amazon.nova-2-lite-v1:0"
RESUMEN = ResumenDelMes.componer(cifras(), cifras(OCTUBRE, gastos=120000))
TEXTO = "Buen mes: has ahorrado la cuarta parte de lo que ganaste."


# --- Redactor de Bedrock ----------------------------------------------------------------


@pytest.fixture
def bedrock() -> Iterator[tuple[RedactorBedrock, Stubber]]:
    cliente = boto3.client("bedrock-runtime", region_name=REGION)
    with Stubber(cliente) as stubber:
        yield RedactorBedrock(cliente, MODELO), stubber
        stubber.assert_no_pending_responses()


def respuesta(entrada: object, parada: str = "tool_use") -> dict[str, Any]:
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {"toolUse": {"toolUseId": "t1", "name": HERRAMIENTA, "input": entrada}}
                ],
            }
        },
        "stopReason": parada,
        "usage": {"inputTokens": 600, "outputTokens": 90, "totalTokens": 690},
        "metrics": {"latencyMs": 900},
    }


def test_envia_solo_los_agregados_y_la_herramienta_forzada(
    bedrock: tuple[RedactorBedrock, Stubber],
) -> None:
    redactor, stubber = bedrock
    capturada: dict[str, Any] = {}
    stubber.add_response("converse", respuesta({"comentario": TEXTO}), None)
    stubber.client.meta.events.register(
        "provide-client-params.bedrock-runtime.Converse",
        lambda params, **_: capturada.update(params),
    )

    comentario = redactor.redactar(RESUMEN)

    assert comentario == Comentario.desde_texto(TEXTO)
    assert capturada["modelId"] == MODELO
    # Un único mensaje con un único bloque de texto: el JSON de los agregados, nada más.
    [mensaje] = capturada["messages"]
    [bloque] = mensaje["content"]
    assert json.loads(bloque["text"]) == datos_para_la_ia(RESUMEN)
    instrucciones = capturada["system"][0]["text"]
    assert USUARIO not in instrucciones and USUARIO not in bloque["text"]
    herramienta = capturada["toolConfig"]["tools"][0]["toolSpec"]
    assert herramienta["name"] == HERRAMIENTA
    assert herramienta["inputSchema"]["json"] == esquema_para_bedrock()
    assert "$schema" not in herramienta["inputSchema"]["json"]
    assert capturada["toolConfig"]["toolChoice"] == {"tool": {"name": HERRAMIENTA}}
    assert capturada["inferenceConfig"] == {"maxTokens": MAX_TOKENS, "temperature": TEMPERATURA}


@pytest.mark.parametrize(
    "respuesta_de_bedrock",
    [
        respuesta({"comentario": TEXTO}, parada="end_turn"),  # no llamó a la herramienta
        respuesta({}),
        respuesta({"comentario": 3}),
        respuesta({"comentario": "Mira https://ejemplo.com"}),
        respuesta({"comentario": "a" * 1201}),
        respuesta("no es un objeto"),
    ],
)
def test_una_respuesta_que_no_cumple_es_redaccion_imposible(
    bedrock: tuple[RedactorBedrock, Stubber], respuesta_de_bedrock: dict[str, Any]
) -> None:
    redactor, stubber = bedrock
    stubber.add_response("converse", respuesta_de_bedrock, None)

    with pytest.raises(RedaccionImposible):
        redactor.redactar(RESUMEN)


@pytest.mark.parametrize(
    "codigo", ["ThrottlingException", "AccessDeniedException", "ValidationException"]
)
def test_los_errores_de_bedrock_se_propagan(
    bedrock: tuple[RedactorBedrock, Stubber], codigo: str
) -> None:
    """Un error de Bedrock no es "la IA no cumple": el caso de uso no marca y se reintenta."""
    redactor, stubber = bedrock
    stubber.add_client_error("converse", service_error_code=codigo, http_status_code=400)

    with pytest.raises(Exception) as error:
        redactor.redactar(RESUMEN)

    assert not isinstance(error.value, RedaccionImposible)


# --- Notificador SNS --------------------------------------------------------------------


def test_el_resumen_solo_llega_a_su_persona(tema: Tema) -> None:
    notificador = NotificadorSNS(boto3.client("sns", region_name=REGION), tema.arn)

    notificador.enviar(USUARIO, RESUMEN, Comentario.desde_texto(TEXTO))

    [recibido] = tema.cola_usuario()
    assert recibido["Subject"] == "Tu resumen de noviembre de 2026"
    assert "Ingresos: 2.000,00 €" in recibido["Message"]
    assert TEXTO in recibido["Message"]
    assert recibido["MessageAttributes"]["usuarioId"] == {"Type": "String", "Value": USUARIO}
    assert tema.cola_otro() == []


class SNSSinRespuesta:
    """Un cliente de SNS cuyo `publish` falla como se le indique."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def publish(self, **_: Any) -> None:
        raise self._error


def test_sin_respuesta_de_sns_el_envio_es_incierto() -> None:
    """ReadTimeoutError: SNS pudo aceptar el mensaje. El caso de uso no debe quitar la marca
    (revisión de arquitectura de la etapa 9, R1)."""
    notificador = NotificadorSNS(
        SNSSinRespuesta(ReadTimeoutError(endpoint_url="https://sns")),  # type: ignore[arg-type]
        "arn:aws:sns:eu-south-2:123456789012:t",
    )

    with pytest.raises(EnvioIncierto):
        notificador.enviar(USUARIO, RESUMEN, None)


@pytest.mark.parametrize(
    "error",
    [
        ClientError({"Error": {"Code": "Throttling", "Message": "x"}}, "Publish"),
        EndpointConnectionError(endpoint_url="https://sns"),
    ],
)
def test_si_sns_seguro_que_no_lo_acepto_el_error_se_propaga(error: Exception) -> None:
    notificador = NotificadorSNS(SNSSinRespuesta(error), "arn:aws:sns:eu-south-2:1:t")  # type: ignore[arg-type]

    with pytest.raises(type(error)):
        notificador.enviar(USUARIO, RESUMEN, None)
