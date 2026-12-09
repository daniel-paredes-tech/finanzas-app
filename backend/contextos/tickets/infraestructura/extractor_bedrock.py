"""Adaptador Bedrock del extractor de tickets (ADR 0025).

- **API Converse** con una herramienta forzada (`toolChoice`): el modelo tiene que responder
  llamando a `registrar_ticket` con el esquema del contrato. Converse es igual para todos los
  modelos de Bedrock: cambiar de modelo es cambiar `ID_MODELO` (y su política IAM).
- El esquema se manda tal cual, sin `$schema`, `$id` ni `title` (Bedrock solo quiere la forma),
  y la respuesta se **vuelve a validar** (`lectura_desde_ia`): el modelo puede no respetarlo.
- `temperature = 0`: la misma foto, la misma lectura (en lo posible).
- Al modelo solo le llega la imagen y unas instrucciones fijas: ni usuario, ni clave de S3, ni
  id del ticket (docs/producto.md, "Privacidad"). Nada de la respuesta se registra en logs.
- Errores: una petición que Bedrock rechaza por la imagen (`ValidationException`) o una
  respuesta sin la herramienta → `LecturaImposible` (FALLIDO). El resto (límite de peticiones,
  servicio caído, permisos) se propaga para que la cola lo reintente y, si sigue, acabe en la
  cola de fallidos, donde se ve.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from contextos.tickets.aplicacion.extractor import LecturaImposible
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.infraestructura.esquema_de_extraccion import ESQUEMA
from contextos.tickets.infraestructura.lectura_desde_ia import lectura_desde_ia

if TYPE_CHECKING:
    from mypy_boto3_bedrock_runtime.client import BedrockRuntimeClient

HERRAMIENTA = "registrar_ticket"
INSTRUCCIONES = (
    "Es la foto de un ticket de compra de España. Llama a registrar_ticket. Copia la fecha y el "
    "total tal como están impresos, sin convertirlos. No inventes nada: omite lo que no se lea "
    "con seguridad."
)
MAX_TOKENS = 300  # la respuesta ocupa menos de 100 (prueba del 10/12/2026)
_RECHAZOS_POR_LA_ENTRADA = ("ValidationException",)


def esquema_para_bedrock() -> dict[str, Any]:
    return {k: v for k, v in ESQUEMA.items() if k not in ("$schema", "$id", "title")}


class ExtractorBedrock:
    def __init__(self, cliente: BedrockRuntimeClient, id_modelo: str) -> None:
        self._cliente = cliente
        self._id_modelo = id_modelo

    def leer(self, foto: bytes) -> LecturaDeTicket:
        try:
            respuesta = self._cliente.converse(
                modelId=self._id_modelo,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"image": {"format": "jpeg", "source": {"bytes": foto}}},
                            {"text": INSTRUCCIONES},
                        ],
                    }
                ],
                toolConfig={
                    "tools": [
                        {
                            "toolSpec": {
                                "name": HERRAMIENTA,
                                "description": "Registra los datos leídos de un ticket de compra.",
                                "inputSchema": {"json": esquema_para_bedrock()},
                            }
                        }
                    ],
                    "toolChoice": {"tool": {"name": HERRAMIENTA}},
                },
                inferenceConfig={"maxTokens": MAX_TOKENS, "temperature": 0},
            )
        except ClientError as error:
            if str(error.response.get("Error", {}).get("Code", "")) in _RECHAZOS_POR_LA_ENTRADA:
                raise LecturaImposible("Bedrock rechazó la imagen.") from None
            raise
        return lectura_desde_ia(_entrada_de_la_herramienta(respuesta))


def _entrada_de_la_herramienta(respuesta: Any) -> object:
    """Lo que el modelo pasó a la herramienta, o `LecturaImposible` si no la llamó."""
    if respuesta.get("stopReason") != "tool_use":
        raise LecturaImposible("El modelo no llamó a la herramienta.")
    for bloque in respuesta.get("output", {}).get("message", {}).get("content", []):
        uso = bloque.get("toolUse")
        if uso is not None and uso.get("name") == HERRAMIENTA:
            return uso.get("input")
    raise LecturaImposible("El modelo no llamó a la herramienta.")
