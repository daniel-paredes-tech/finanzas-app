#!/usr/bin/env bash
# Deshace scripts/apagar-app.sh (ADR 0019, 0020 y 0023): vuelve a activar el endpoint de la API,
# la notificación de S3 de la importación (desde infra/s3/importaciones/notificacion.json), el
# mapeo de la cola de solicitudes, el de la cola de fotos de tickets, la programación de los recurrentes (desde
# infra/scheduler/ejecutor-recurrentes.json) y la del resumen con IA (infra/scheduler/generador-resumen-ia.json).
#
#   scripts/encender-app.sh      pide confirmación [s/N]
#
# Antes de encender, revisa por qué se apagó (alarmas, logs de acceso, Cost Explorer): si el
# ataque o el bucle sigue, volverá a gastar.
#
# Variables: CUENTA_AWS_ESPERADA, como en scripts/apagar-app.sh.
set -euo pipefail

API_ID="z95mnpns7e"   # finanzas-api (docs/registro-recursos.md)
BUCKET_IMPORTACIONES="finanzas-importaciones-48109cfd"
FUNCION_SOLICITUDES="finanzas-solicitudes-transacciones"
FUNCION_FOTOS="finanzas-procesador-tickets"
NOTIFICACION="$(cd "$(dirname "$0")/.." && pwd)/infra/s3/importaciones/notificacion.json"
PROGRAMACION="$(cd "$(dirname "$0")/.." && pwd)/infra/scheduler/ejecutor-recurrentes.json"
PROGRAMACION_RESUMEN="$(cd "$(dirname "$0")/.." && pwd)/infra/scheduler/generador-resumen-ia.json"
# Registro con código de invitación (ADR 0030): se quita el prefijo que puso apagar-app.sh.
PARAMETRO_CODIGO="/finanzas/alta/hash-codigo"
PREFIJO_APAGADO="apagado:"

esperada="${CUENTA_AWS_ESPERADA:?Define CUENTA_AWS_ESPERADA con el ID de la cuenta del proyecto}"
if ! cuenta="$(aws sts get-caller-identity --profile finanzas --query Account --output text 2>/dev/null)"; then
  echo "La sesión ha caducado o no hay credenciales: ejecuta 'aws login --profile finanzas'." >&2
  exit 1
fi
[ "$cuenta" = "$esperada" ] || { echo "La sesión es de la cuenta $cuenta, no de $esperada: no se hace nada." >&2; exit 1; }

# Exactamente un mapeo (el de la cola de solicitudes): con cero o con varios, [0] no sería fiable.
mapeos="$(aws lambda list-event-source-mappings --function-name "$FUNCION_SOLICITUDES" --profile finanzas --query 'length(EventSourceMappings)' --output text)"
[ "$mapeos" = "1" ] || { echo "Se esperaba 1 mapeo de $FUNCION_SOLICITUDES y hay $mapeos: no se hace nada. Revísalo a mano." >&2; exit 1; }
mapeo="$(aws lambda list-event-source-mappings --function-name "$FUNCION_SOLICITUDES" --profile finanzas --query 'EventSourceMappings[0].UUID' --output text)"
# Y el del procesador de fotos (ADR 0025): las fotos que esperaban se procesan al encender.
mapeos_fotos="$(aws lambda list-event-source-mappings --function-name "$FUNCION_FOTOS" --profile finanzas --query 'length(EventSourceMappings)' --output text)"
[ "$mapeos_fotos" = "1" ] || { echo "Se esperaba 1 mapeo de $FUNCION_FOTOS y hay $mapeos_fotos: no se hace nada. Revísalo a mano." >&2; exit 1; }
mapeo_fotos="$(aws lambda list-event-source-mappings --function-name "$FUNCION_FOTOS" --profile finanzas --query 'EventSourceMappings[0].UUID' --output text)"

echo "Se va a ENCENDER la app en la cuenta $cuenta:"
echo "  - activar el endpoint de la API $API_ID"
echo "  - restaurar la notificación de S3 de $BUCKET_IMPORTACIONES y la cola de solicitudes"
echo "  - reactivar la cola de fotos de tickets"
echo "  - reactivar la programación diaria de los recurrentes y la mensual del resumen con IA"
echo "  - abrir el registro con el código de invitación de antes"
printf "¿Seguir? [s/N] "
read -r respuesta
[ "$respuesta" = "s" ] || { echo "Cancelado: no se ha cambiado nada."; exit 1; }

aws apigatewayv2 update-api --api-id "$API_ID" --no-disable-execute-api-endpoint --profile finanzas >/dev/null
aws s3api put-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --notification-configuration "file://$NOTIFICACION" --profile finanzas
aws lambda update-event-source-mapping --uuid "$mapeo" --enabled --profile finanzas >/dev/null
aws lambda update-event-source-mapping --uuid "$mapeo_fotos" --enabled --profile finanzas >/dev/null
aws scheduler update-schedule --cli-input-json "file://$PROGRAMACION" --profile finanzas >/dev/null
aws scheduler update-schedule --cli-input-json "file://$PROGRAMACION_RESUMEN" --profile finanzas >/dev/null
hash_codigo="$(aws ssm get-parameter --name "$PARAMETRO_CODIGO" --profile finanzas --query Parameter.Value --output text 2>/dev/null || true)"
if [ "${hash_codigo#"$PREFIJO_APAGADO"}" != "$hash_codigo" ]; then
  aws ssm put-parameter --name "$PARAMETRO_CODIGO" --value "${hash_codigo#"$PREFIJO_APAGADO"}" --type String --overwrite --profile finanzas >/dev/null
fi

estado="$(aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query DisableExecuteApiEndpoint --output text)"
[ "$estado" = "False" ] || { echo "FALLO: el endpoint sigue desactivado ($estado). Revísalo a mano." >&2; exit 1; }
notificaciones="$(aws s3api get-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --profile finanzas --query 'length(LambdaFunctionConfigurations || `[]`)' --output text)"
[ "$notificaciones" = "1" ] || { echo "FALLO: no se ha restaurado la notificación de S3. Revísalo a mano." >&2; exit 1; }
estado_mapeo="$(aws lambda get-event-source-mapping --uuid "$mapeo" --profile finanzas --query State --output text)"
{ [ "$estado_mapeo" = "Enabling" ] || [ "$estado_mapeo" = "Enabled" ]; } \
  || { echo "FALLO: el mapeo de la cola de solicitudes no se está activando ($estado_mapeo). Revísalo a mano." >&2; exit 1; }
estado_fotos="$(aws lambda get-event-source-mapping --uuid "$mapeo_fotos" --profile finanzas --query State --output text)"
{ [ "$estado_fotos" = "Enabling" ] || [ "$estado_fotos" = "Enabled" ]; } \
  || { echo "FALLO: el mapeo de la cola de fotos no se está activando ($estado_fotos). Revísalo a mano." >&2; exit 1; }
estado_programacion="$(aws scheduler get-schedule --name finanzas-ejecutor-recurrentes --group-name finanzas-app --profile finanzas --query State --output text)"
[ "$estado_programacion" = "ENABLED" ] || { echo "FALLO: la programación de recurrentes sigue $estado_programacion. Revísalo a mano." >&2; exit 1; }
estado_resumen="$(aws scheduler get-schedule --name finanzas-generador-resumen-ia --group-name finanzas-app --profile finanzas --query State --output text)"
[ "$estado_resumen" = "ENABLED" ] || { echo "FALLO: la programación del resumen con IA sigue $estado_resumen. Revísalo a mano." >&2; exit 1; }
hash_codigo="$(aws ssm get-parameter --name "$PARAMETRO_CODIGO" --profile finanzas --query Parameter.Value --output text 2>/dev/null || true)"
[ "${hash_codigo#"$PREFIJO_APAGADO"}" = "$hash_codigo" ] \
  || { echo "FALLO: el registro sigue cerrado. Revísalo a mano." >&2; exit 1; }
echo "Endpoint, notificación de S3, colas de solicitudes y de fotos, recurrentes, resumen con IA y registro activados (tarda unos segundos)."
echo "Los días que la app estuvo apagada no se generaron recurrentes: invoca el ejecutor con {\"hoy\": \"YYYY-MM-DD\"} para cada uno."
echo "Si pasó un día 1, el resumen con IA de ese mes no salió: invoca el generador con {\"mes\": \"YYYY-MM\"}."
