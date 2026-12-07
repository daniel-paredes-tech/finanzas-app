#!/usr/bin/env bash
# Deshace scripts/apagar-app.sh (ADR 0019 y 0020): vuelve a activar el endpoint de la API, la
# notificación de S3 de la importación (desde infra/s3/importaciones/notificacion.json) y el
# mapeo de la cola de solicitudes.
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
NOTIFICACION="$(cd "$(dirname "$0")/.." && pwd)/infra/s3/importaciones/notificacion.json"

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

echo "Se va a ENCENDER la app en la cuenta $cuenta:"
echo "  - activar el endpoint de la API $API_ID"
echo "  - restaurar la notificación de S3 de $BUCKET_IMPORTACIONES y la cola de solicitudes"
printf "¿Seguir? [s/N] "
read -r respuesta
[ "$respuesta" = "s" ] || { echo "Cancelado: no se ha cambiado nada."; exit 1; }

aws apigatewayv2 update-api --api-id "$API_ID" --no-disable-execute-api-endpoint --profile finanzas >/dev/null
aws s3api put-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --notification-configuration "file://$NOTIFICACION" --profile finanzas
aws lambda update-event-source-mapping --uuid "$mapeo" --enabled --profile finanzas >/dev/null

estado="$(aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query DisableExecuteApiEndpoint --output text)"
[ "$estado" = "False" ] || { echo "FALLO: el endpoint sigue desactivado ($estado). Revísalo a mano." >&2; exit 1; }
notificaciones="$(aws s3api get-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --profile finanzas --query 'length(LambdaFunctionConfigurations || `[]`)' --output text)"
[ "$notificaciones" = "1" ] || { echo "FALLO: no se ha restaurado la notificación de S3. Revísalo a mano." >&2; exit 1; }
estado_mapeo="$(aws lambda get-event-source-mapping --uuid "$mapeo" --profile finanzas --query State --output text)"
{ [ "$estado_mapeo" = "Enabling" ] || [ "$estado_mapeo" = "Enabled" ]; } \
  || { echo "FALLO: el mapeo de la cola de solicitudes no se está activando ($estado_mapeo). Revísalo a mano." >&2; exit 1; }
echo "Endpoint, notificación de S3 y cola de solicitudes activados (tarda unos segundos)."
