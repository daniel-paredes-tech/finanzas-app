"""Handler de `finanzas-pre-registro` (trigger *Pre sign-up* de Cognito, ADR 0030).

- Registro desde la web (`PreSignUp_SignUp`): exige el código de invitación y que quede plaza.
  Si no, lanza `RegistroRechazado`: Cognito rechaza el alta y la web muestra el mensaje.
- Alta por el administrador (`PreSignUp_AdminCreateUser`, `invitar-persona.sh`): pasa sin más.
- Cualquier otro origen se rechaza (no hay proveedores externos).

Privacidad: nunca se registran el email ni el código; solo el resultado.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from plataforma.alta.aplicacion.admitir_registro import AdmitirRegistro
from plataforma.alta.dominio.errores import RegistroRechazado
from plataforma.alta.entrada import eventos_cognito as ev
from plataforma.alta.entrada.dependencias import admitir_registro_desde_entorno, variable

logger = Logger(service="alta-pre-registro")
metrics = Metrics(service="alta")


@cache
def _caso_de_uso() -> AdmitirRegistro:
    return admitir_registro_desde_entorno()


def procesar(evento: dict[str, Any], caso_de_uso: AdmitirRegistro, id_pool: str) -> dict[str, Any]:
    ev.del_pool(evento, id_pool)
    origen = ev.origen_del_registro(evento)
    try:
        caso_de_uso.ejecutar(origen, ev.codigo_de_invitacion(evento))
    except RegistroRechazado as rechazo:
        metrics.add_metric(name="RegistrosRechazados", unit=MetricUnit.Count, value=1)
        logger.info("Registro rechazado", motivo=rechazo.motivo.name, origen=origen.value)
        raise
    metrics.add_metric(name="RegistrosAdmitidos", unit=MetricUnit.Count, value=1)
    logger.info("Registro admitido", origen=origen.value)
    return evento


@logger.inject_lambda_context(log_event=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return procesar(event, _caso_de_uso(), variable("ID_USER_POOL"))
