"""El cupo diario por persona en las APIs HTTP (ADR 0019): un middleware de Powertools.

Se escribe una vez y lo instalan las cuatro APIs (transacciones, plantillas, informes e
importacion) en su
`crear_app`, con `instalar_cupo(app, cupo)`. El `Cupo` real lo construye `cupo_dynamodb` en las
dependencias de cada Lambda (tabla `TABLA_IDEMPOTENCIA`):
- antes de cada ruta, consume una unidad del cupo de hoy del usuario del token;
- si está agotado, responde **429** `problem+json` (`cupo-agotado`) con `Retry-After`, sin
  ejecutar la ruta: ni el caso de uso ni la idempotencia gastan nada;
- sin identidad, `usuario_de_claims` lanza `NoAutenticado` y responde el manejador de cada API
  (401), sin gastar cupo.

Powertools ejecuta los middlewares globales también cuando no encuentra la ruta (404), así que
eso gasta una unidad. Es inocuo: API Gateway solo envía a la Lambda sus rutas declaradas.

Solo traduce: la decisión es de `compartido.cupo.comprobar_cupo`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from aws_lambda_powertools.event_handler import APIGatewayHttpResolver, Response
from aws_lambda_powertools.event_handler.middlewares import NextMiddleware

from compartido.cupo import ContadorDeCupo, CupoAgotado, LimitesDeCupo, comprobar_cupo
from compartido.identidad import usuario_de_claims
from compartido.problemas import CONTENT_TYPE, Problema, TipoDeProblema
from plataforma.cupo.infraestructura.contador_dynamodb import ContadorDeCupoDynamoDB

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient


def _ahora_utc() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class Cupo:
    contador: ContadorDeCupo
    limites: LimitesDeCupo = field(default_factory=LimitesDeCupo)
    reloj: Callable[[], datetime] = _ahora_utc


def limites_desde_entorno() -> LimitesDeCupo:
    """`CUPO_ESCRITURAS_DIA` y `CUPO_LECTURAS_DIA`, opcionales (CLAUDE.md 3.3): sin ellas, los
    límites del ADR 0019. Un valor que no es un entero positivo falla en el arranque en frío."""
    por_defecto = LimitesDeCupo()
    return LimitesDeCupo(
        escrituras=_entero_de_entorno("CUPO_ESCRITURAS_DIA", por_defecto.escrituras),
        lecturas=_entero_de_entorno("CUPO_LECTURAS_DIA", por_defecto.lecturas),
    )


def _entero_de_entorno(nombre: str, por_defecto: int) -> int:
    texto = os.environ.get(nombre)
    if texto is None:
        return por_defecto
    if not texto.isascii() or not texto.isdigit():
        raise ValueError(f"{nombre} debe ser un entero positivo.")
    return int(texto)  # LimitesDeCupo rechaza el 0


def cupo_dynamodb(cliente: DynamoDBClient, tabla_idempotencia: str) -> Cupo:
    """El cupo de producción: contador en `finanzas-idempotencia` y límites del entorno."""
    return Cupo(ContadorDeCupoDynamoDB(cliente, tabla_idempotencia), limites_desde_entorno())


def instalar_cupo(app: APIGatewayHttpResolver, cupo: Cupo) -> None:
    def comprobar(app: APIGatewayHttpResolver, siguiente: NextMiddleware) -> Response[Any]:
        contexto = app.current_event.request_context
        usuario = usuario_de_claims(contexto.authorizer.jwt_claim)
        comprobar_cupo(cupo.contador, cupo.limites, usuario, contexto.http.method, cupo.reloj())
        return siguiente(app)

    def cupo_agotado(error: CupoAgotado) -> Response[Any]:
        problema = Problema(TipoDeProblema.CUPO_AGOTADO, detalle=str(error))
        return Response(
            status_code=problema.tipo.status,
            content_type=CONTENT_TYPE,
            body=json.dumps(problema.cuerpo(), ensure_ascii=False, separators=(",", ":")),
            headers={"Retry-After": str(error.reintentar_en_segundos)},
        )

    app.use([comprobar])
    # Sin @: el decorador de Powertools no declara tipos (igual que en cada api.py).
    app.exception_handler(CupoAgotado)(cupo_agotado)
