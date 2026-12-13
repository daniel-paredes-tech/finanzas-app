"""El almacén S3 (moto) y el extractor de Bedrock (con el Stubber de botocore: moto no imita
Converse). Lo que se comprueba del extractor es lo que **enviamos** a Bedrock y cómo tratamos
cada respuesta, no la calidad de la lectura (eso lo vio la prueba real del 10/12/2026)."""

import base64
import json
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import boto3
import pytest
from botocore.stub import Stubber
from mypy_boto3_s3.client import S3Client

from contextos.tickets.aplicacion.almacen_de_fotos import FotoDemasiadoGrande
from contextos.tickets.aplicacion.extractor import LecturaImposible
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.infraestructura.almacen_s3 import SEGUNDOS_DE_VALIDEZ, AlmacenS3
from contextos.tickets.infraestructura.extractor_bedrock import (
    HERRAMIENTA,
    ExtractorBedrock,
    esquema_para_bedrock,
)
from tests.integracion.tickets.conftest import BUCKET
from tests.unit.tickets.fabricas import ID, INICIO, USUARIO

CLAVE = f"{USUARIO}/{ID}.jpg"
FOTO = b"\xff\xd8 una foto inventada"
MODELO = "eu.amazon.nova-2-lite-v1:0"

# --- Almacén S3 ------------------------------------------------------------------------


def test_la_subida_solo_vale_para_esa_clave_ese_tamano_y_jpeg(cliente_s3: S3Client) -> None:
    url = AlmacenS3(cliente_s3, BUCKET).url_de_subida(CLAVE, 2048, INICIO)

    assert url.url.startswith("https://") and BUCKET in url.url
    assert (url.campos["key"], url.campos["Content-Type"]) == (CLAVE, "image/jpeg")
    assert url.caduca_en == INICIO + timedelta(seconds=SEGUNDOS_DE_VALIDEZ)
    condiciones = json.loads(base64.b64decode(url.campos["policy"]))["conditions"]
    assert ["content-length-range", 1, 2048] in condiciones
    assert {"key": CLAVE} in condiciones
    assert {"Content-Type": "image/jpeg"} in condiciones


def test_leer_y_borrar(cliente_s3: S3Client) -> None:
    almacen = AlmacenS3(cliente_s3, BUCKET)
    cliente_s3.put_object(Bucket=BUCKET, Key=CLAVE, Body=FOTO)

    assert almacen.leer(CLAVE, 1024) == FOTO
    almacen.borrar(CLAVE)
    assert almacen.leer(CLAVE, 1024) is None
    almacen.borrar(CLAVE)  # borrar lo que no existe no es un error


def test_una_foto_mayor_que_el_maximo(cliente_s3: S3Client) -> None:
    cliente_s3.put_object(Bucket=BUCKET, Key=CLAVE, Body=b"x" * 11)

    with pytest.raises(FotoDemasiadoGrande):
        AlmacenS3(cliente_s3, BUCKET).leer(CLAVE, 10)


# --- Extractor de Bedrock --------------------------------------------------------------


@pytest.fixture
def bedrock() -> Iterator[tuple[ExtractorBedrock, Stubber]]:
    cliente = boto3.client("bedrock-runtime", region_name="eu-south-2")
    with Stubber(cliente) as stubber:
        yield ExtractorBedrock(cliente, MODELO), stubber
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
        "usage": {"inputTokens": 1300, "outputTokens": 90, "totalTokens": 1390},
        "metrics": {"latencyMs": 1300},
    }


def test_envia_solo_la_imagen_y_la_herramienta_forzada(
    bedrock: tuple[ExtractorBedrock, Stubber],
) -> None:
    extractor, stubber = bedrock
    capturada: dict[str, Any] = {}
    stubber.add_response("converse", respuesta({"legible": True, "totalImpreso": "15,79"}), None)
    stubber.client.meta.events.register(
        "provide-client-params.bedrock-runtime.Converse",
        lambda params, **_: capturada.update(params),
    )

    lectura = extractor.leer(FOTO)

    assert lectura == LecturaDeTicket(legible=True, total_impreso="15,79")
    assert capturada["modelId"] == MODELO
    [mensaje] = capturada["messages"]
    imagen, texto = mensaje["content"]
    assert imagen == {"image": {"format": "jpeg", "source": {"bytes": FOTO}}}
    assert USUARIO not in texto["text"] and ID not in texto["text"]  # nada de la persona
    herramienta = capturada["toolConfig"]["tools"][0]["toolSpec"]
    assert herramienta["inputSchema"]["json"] == esquema_para_bedrock()
    assert "$schema" not in herramienta["inputSchema"]["json"]
    assert capturada["toolConfig"]["toolChoice"] == {"tool": {"name": HERRAMIENTA}}
    assert capturada["inferenceConfig"]["temperature"] == 0


def test_una_lectura_completa(bedrock: tuple[ExtractorBedrock, Stubber]) -> None:
    extractor, stubber = bedrock
    entrada = {
        "legible": True,
        "fechaImpresa": "05/12/2026",
        "totalImpreso": "15,79",
        "comercio": "SUPERMERCADO EJEMPLO S.L.",
        "categoria": "ALIMENTACION",
        "metodoPago": "TARJETA",
    }
    stubber.add_response("converse", respuesta(entrada))

    assert extractor.leer(FOTO) == LecturaDeTicket(
        legible=True,
        fecha_impresa="05/12/2026",
        total_impreso="15,79",
        comercio="SUPERMERCADO EJEMPLO S.L.",
        categoria="ALIMENTACION",
        metodo_pago="TARJETA",
    )


@pytest.mark.parametrize(
    "respuesta_de_bedrock",
    [
        respuesta({"legible": True, "nif": "B00000000"}),  # campo fuera del esquema
        respuesta({"totalImpreso": "15,79"}),  # sin legible
        respuesta({"legible": "sí"}),
        respuesta({"legible": True, "categoria": "SUPERMERCADO"}),
        respuesta(["no es un objeto"]),
        respuesta({"legible": True}, parada="end_turn"),  # no llamó a la herramienta
        respuesta({"legible": True}, parada="max_tokens"),
    ],
)
def test_una_respuesta_que_no_cumple_es_lectura_imposible(
    bedrock: tuple[ExtractorBedrock, Stubber], respuesta_de_bedrock: dict[str, Any]
) -> None:
    extractor, stubber = bedrock
    stubber.add_response("converse", respuesta_de_bedrock)

    with pytest.raises(LecturaImposible) as error:
        extractor.leer(FOTO)
    assert "B00000000" not in str(error.value)  # nada de la respuesta en el mensaje


def test_una_imagen_rechazada_es_lectura_imposible(
    bedrock: tuple[ExtractorBedrock, Stubber],
) -> None:
    extractor, stubber = bedrock
    stubber.add_client_error("converse", "ValidationException", "Bad image", 400)

    with pytest.raises(LecturaImposible):
        extractor.leer(FOTO)


@pytest.mark.parametrize(
    ("codigo", "status"),
    [
        ("ThrottlingException", 429),
        ("ServiceUnavailableException", 503),
        ("AccessDeniedException", 403),
    ],
)
def test_un_fallo_pasajero_o_de_permisos_se_propaga(
    bedrock: tuple[ExtractorBedrock, Stubber], codigo: str, status: int
) -> None:
    extractor, stubber = bedrock
    stubber.add_client_error("converse", codigo, "fallo", status)

    with pytest.raises(Exception) as error:
        extractor.leer(FOTO)
    assert not isinstance(error.value, LecturaImposible)
