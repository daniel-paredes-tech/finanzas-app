"""Handler de `finanzas-tras-confirmar` (trigger *Post confirmation* de Cognito, ADR 0030).

Solo tras confirmar el registro (`PostConfirmation_ConfirmSignUp`), no tras recuperar la
contraseña. Suscribe a la persona a sus avisos.

Si la suscripción falla, el error **se propaga**: así cuenta en `AWS/Lambda Errors` y salta la
alarma `finanzas-lambda-errores` (no hay sitio para otra: 10 alarmas gratuitas). Cognito llama a
este trigger con la cuenta ya confirmada, así que la persona no se queda sin cuenta: la web toma
ese error ("PostConfirmation failed") como un alta hecha. Se arregla con
`scripts/invitar-persona.sh`, que si la cuenta ya existe solo crea la suscripción.

Privacidad: nunca se registran el email ni el `sub`.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from plataforma.alta.aplicacion.suscribir_a_los_avisos import SuscribirALosAvisos
from plataforma.alta.entrada import eventos_cognito as ev
from plataforma.alta.entrada.dependencias import suscribir_desde_entorno, variable

logger = Logger(service="alta-tras-confirmar")
metrics = Metrics(service="alta")


class SuscripcionFallida(RuntimeError):
    """La suscripción a los avisos no se pudo crear. Solo lleva el tipo del error original."""


@cache
def _caso_de_uso() -> SuscribirALosAvisos:
    return suscribir_desde_entorno()


def procesar(
    evento: dict[str, Any], caso_de_uso: SuscribirALosAvisos, id_pool: str
) -> dict[str, Any]:
    ev.del_pool(evento, id_pool)
    if ev.origen(evento) != ev.CONFIRMACION_DEL_REGISTRO:
        return evento
    try:
        confirmacion = ev.confirmacion(evento)
        caso_de_uso.ejecutar(confirmacion.usuario_id, confirmacion.email)
    except Exception as error:
        metrics.add_metric(name="SuscripcionesFallidas", unit=MetricUnit.Count, value=1)
        # Como error: lo cuenta la alarma de errores de los logs (y la métrica, arriba).
        logger.error("No se pudo suscribir a los avisos", error=type(error).__name__)
        # Sin el mensaje original (podría llevar el email): solo el tipo.
        raise SuscripcionFallida(type(error).__name__) from None
    metrics.add_metric(name="SuscripcionesCreadas", unit=MetricUnit.Count, value=1)
    logger.info("Suscrita a los avisos")
    return evento


@logger.inject_lambda_context(log_event=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return procesar(event, _caso_de_uso(), variable("ID_USER_POOL"))
