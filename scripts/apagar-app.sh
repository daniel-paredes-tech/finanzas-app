#!/usr/bin/env bash
# Corte de emergencia del gasto (ADR 0019, decisión D1): apaga la app al momento y sin coste.
#
#   scripts/apagar-app.sh        pide confirmación [s/N]; lo deshace scripts/encender-app.sh
#
# Qué apaga:
#   - el endpoint de la API (update-api --disable-execute-api-endpoint): la URL deja de
#     responder, también a quien NO tiene token, que es lo único que el throttling por ruta no
#     frena (ADR 0019, "Lo verificado con un experimento");
#   - la importación (ADR 0020, E10): la notificación de S3 al procesador (un CSV subido ya no
#     se procesa) y el mapeo de la cola de solicitudes (no se crean más transacciones; los
#     mensajes esperan en la cola, que los guarda 4 días).
# Qué NO apaga, a propósito:
#   - el mapeo de Streams del publicador: sin API no hay escrituras nuevas, y pararlo podría
#     hacer perder eventos (el stream solo los guarda 24 h);
#   - la web (CloudFront): cuesta casi nada y sin API no sirve para nada.
#
# Variables: CUENTA_AWS_ESPERADA (el ID de la cuenta del proyecto), definida en tu terminal y
# nunca en el repositorio, como en scripts/migrar.sh. Si la sesión es de otra cuenta, no hace nada.
set -euo pipefail

API_ID="z95mnpns7e"   # finanzas-api (docs/registro-recursos.md)
BUCKET_IMPORTACIONES="finanzas-importaciones-48109cfd"
FUNCION_SOLICITUDES="finanzas-solicitudes-transacciones"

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

echo "Se va a APAGAR la app en la cuenta $cuenta:"
echo "  - desactivar el endpoint de la API $API_ID (la web dejará de funcionar)"
echo "  - quitar la notificación de S3 de $BUCKET_IMPORTACIONES y parar la cola de solicitudes"
printf "¿Seguir? [s/N] "
read -r respuesta
[ "$respuesta" = "s" ] || { echo "Cancelado: no se ha cambiado nada."; exit 1; }

aws apigatewayv2 update-api --api-id "$API_ID" --disable-execute-api-endpoint --profile finanzas >/dev/null
# Una configuración vacía quita todas las notificaciones; encender-app.sh la restaura desde infra/.
aws s3api put-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --notification-configuration '{}' --profile finanzas
aws lambda update-event-source-mapping --uuid "$mapeo" --no-enabled --profile finanzas >/dev/null

estado="$(aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query DisableExecuteApiEndpoint --output text)"
[ "$estado" = "True" ] || { echo "FALLO: el endpoint sigue activo ($estado). Revísalo a mano." >&2; exit 1; }
notificaciones="$(aws s3api get-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --profile finanzas --query 'length(LambdaFunctionConfigurations || `[]`)' --output text)"
[ "$notificaciones" = "0" ] || { echo "FALLO: la notificación de S3 sigue puesta. Revísalo a mano." >&2; exit 1; }
estado_mapeo="$(aws lambda get-event-source-mapping --uuid "$mapeo" --profile finanzas --query State --output text)"
{ [ "$estado_mapeo" = "Disabling" ] || [ "$estado_mapeo" = "Disabled" ]; } \
  || { echo "FALLO: el mapeo de la cola de solicitudes no se está parando ($estado_mapeo). Revísalo a mano." >&2; exit 1; }
echo "Endpoint desactivado, notificación de S3 quitada y cola de solicitudes parada (tarda unos segundos)."
echo "Para volver a encender: scripts/encender-app.sh"
