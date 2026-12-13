"""Adaptador Bedrock del redactor del resumen (ADR 0026, D4).

- **API Converse** con una herramienta forzada (`toolChoice`), como en tickets (ADR 0025): el
  modelo tiene que responder llamando a `redactar_resumen`. Cambiar de modelo es cambiar
  `ID_MODELO` (y su política IAM).
- Al modelo le llegan unas instrucciones fijas (`system`) y un único mensaje: el JSON de
  `datos_para_la_ia`. Ni usuario, ni nombre, ni email, ni movimientos.
- La respuesta se **vuelve a validar** con `Comentario`: si no vale (o el modelo no llamó a la
  herramienta), `RedaccionImposible` y el email sale sin comentario. Los errores del servicio
  (límite de peticiones, permisos, una petición rechazada) se propagan: el caso de uso no marca
  y el Scheduler reintenta.
- `temperature` baja: un texto sobrio y estable, pero no idéntico cada mes.
- Nada de la respuesta se registra en logs.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from contextos.resumen_ia.aplicacion.redactor import RedaccionImposible
from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.errores import ComentarioNoValido
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes
from contextos.resumen_ia.infraestructura.datos_para_la_ia import datos_para_la_ia
from contextos.resumen_ia.infraestructura.esquema_de_redaccion import ESQUEMA

if TYPE_CHECKING:
    from mypy_boto3_bedrock_runtime.client import BedrockRuntimeClient

HERRAMIENTA = "redactar_resumen"
INSTRUCCIONES = (
    "Eres el asistente de una app de finanzas personales. Recibes en JSON las cifras agregadas "
    "de un mes de una persona. Llama a redactar_resumen con un comentario breve en español, "
    "tuteando: dos o tres frases sobre lo más llamativo (el ahorro, el cambio frente al mes "
    "anterior o la categoría con más gasto) y, como mucho, un consejo práctico y prudente. No "
    "repitas todas las cifras: ya van en una tabla. No inventes datos que no estén en el JSON. "
    "Sin enlaces, sin direcciones de email y sin HTML."
)
MAX_TOKENS = 400
TEMPERATURA = 0.3


def esquema_para_bedrock() -> dict[str, Any]:
    return {k: v for k, v in ESQUEMA.items() if k not in ("$schema", "$id", "title")}


class RedactorBedrock:
    def __init__(self, cliente: BedrockRuntimeClient, id_modelo: str) -> None:
        self._cliente = cliente
        self._id_modelo = id_modelo

    def redactar(self, resumen: ResumenDelMes) -> Comentario:
        respuesta = self._cliente.converse(
            modelId=self._id_modelo,
            system=[{"text": INSTRUCCIONES}],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"text": json.dumps(datos_para_la_ia(resumen), ensure_ascii=False)}
                    ],
                }
            ],
            toolConfig={
                "tools": [
                    {
                        "toolSpec": {
                            "name": HERRAMIENTA,
                            "description": "Registra el comentario del resumen del mes.",
                            "inputSchema": {"json": esquema_para_bedrock()},
                        }
                    }
                ],
                "toolChoice": {"tool": {"name": HERRAMIENTA}},
            },
            inferenceConfig={"maxTokens": MAX_TOKENS, "temperature": TEMPERATURA},
        )
        entrada = _entrada_de_la_herramienta(respuesta)
        if not isinstance(entrada, Mapping) or set(entrada) != {"comentario"}:
            raise RedaccionImposible("La respuesta no cumple el esquema.")
        try:
            return Comentario.desde_texto(entrada["comentario"])
        except ComentarioNoValido:
            raise RedaccionImposible("El comentario no se puede enviar.") from None


def _entrada_de_la_herramienta(respuesta: Any) -> object:
    """Lo que el modelo pasó a la herramienta, o `RedaccionImposible` si no la llamó."""
    if respuesta.get("stopReason") != "tool_use":
        raise RedaccionImposible("El modelo no llamó a la herramienta.")
    for bloque in respuesta.get("output", {}).get("message", {}).get("content", []):
        uso = bloque.get("toolUse")
        if uso is not None and uso.get("name") == HERRAMIENTA:
            return uso.get("input")
    raise RedaccionImposible("El modelo no llamó a la herramienta.")
