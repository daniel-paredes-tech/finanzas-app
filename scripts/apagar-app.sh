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
#     mensajes esperan en la cola, que los guarda 4 días);
#   - los tickets (ADR 0025): el mapeo de la cola de fotos subidas (ninguna foto llega a
#     Bedrock, que es lo que cuesta; las fotos esperan en la cola, que las guarda 4 días). La
#     notificación del bucket se queda: sin API nadie puede pedir una URL de subida nueva;
#   - los recurrentes (ADR 0023): la programación diaria del ejecutor queda DISABLED (los días
#     que pase apagada no se generan; se pueden recuperar invocándolo con {"hoy": "YYYY-MM-DD"});
#   - el resumen con IA (ADR 0026): la programación mensual del generador queda DISABLED (sin
#     ella no se llama a Bedrock; un mes perdido se envía invocándolo con {"mes": "YYYY-MM"}).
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
FUNCION_FOTOS="finanzas-procesador-tickets"
PROGRAMACION="$(cd "$(dirname "$0")/.." && pwd)/infra/scheduler/ejecutor-recurrentes.json"
PROGRAMACION_RESUMEN="$(cd "$(dirname "$0")/.." && pwd)/infra/scheduler/generador-resumen-ia.json"
# Registro con código de invitación (ADR 0030): con el prefijo, el valor deja de ser un hash y
# finanzas-pre-registro rechaza todo. encender-app.sh lo quita (el mismo código vuelve a valer).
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
# Y el del procesador de fotos (ADR 0025): parado, ninguna foto llega a Bedrock.
mapeos_fotos="$(aws lambda list-event-source-mappings --function-name "$FUNCION_FOTOS" --profile finanzas --query 'length(EventSourceMappings)' --output text)"
[ "$mapeos_fotos" = "1" ] || { echo "Se esperaba 1 mapeo de $FUNCION_FOTOS y hay $mapeos_fotos: no se hace nada. Revísalo a mano." >&2; exit 1; }
mapeo_fotos="$(aws lambda list-event-source-mappings --function-name "$FUNCION_FOTOS" --profile finanzas --query 'EventSourceMappings[0].UUID' --output text)"

echo "Se va a APAGAR la app en la cuenta $cuenta:"
echo "  - desactivar el endpoint de la API $API_ID (la web dejará de funcionar)"
echo "  - quitar la notificación de S3 de $BUCKET_IMPORTACIONES y parar la cola de solicitudes"
echo "  - parar la cola de fotos de tickets (nada llega a Bedrock)"
echo "  - pausar la programación diaria de los recurrentes y la mensual del resumen con IA"
echo "  - cerrar el registro con código de invitación"
printf "¿Seguir? [s/N] "
read -r respuesta
[ "$respuesta" = "s" ] || { echo "Cancelado: no se ha cambiado nada."; exit 1; }

aws apigatewayv2 update-api --api-id "$API_ID" --disable-execute-api-endpoint --profile finanzas >/dev/null
# Una configuración vacía quita todas las notificaciones; encender-app.sh la restaura desde infra/.
aws s3api put-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --notification-configuration '{}' --profile finanzas
aws lambda update-event-source-mapping --uuid "$mapeo" --no-enabled --profile finanzas >/dev/null
aws lambda update-event-source-mapping --uuid "$mapeo_fotos" --no-enabled --profile finanzas >/dev/null
# update-schedule exige la definición completa: la de infra/, con State DISABLED.
temporal="$(mktemp)"
jq '.State = "DISABLED"' "$PROGRAMACION" > "$temporal"
aws scheduler update-schedule --cli-input-json "file://$temporal" --profile finanzas >/dev/null
jq '.State = "DISABLED"' "$PROGRAMACION_RESUMEN" > "$temporal"
aws scheduler update-schedule --cli-input-json "file://$temporal" --profile finanzas >/dev/null
rm -f "$temporal"
hash_codigo="$(aws ssm get-parameter --name "$PARAMETRO_CODIGO" --profile finanzas --query Parameter.Value --output text 2>/dev/null || true)"
if [ -n "$hash_codigo" ] && [ "${hash_codigo#"$PREFIJO_APAGADO"}" = "$hash_codigo" ]; then
  aws ssm put-parameter --name "$PARAMETRO_CODIGO" --value "$PREFIJO_APAGADO$hash_codigo" --type String --overwrite --profile finanzas >/dev/null
fi

estado="$(aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query DisableExecuteApiEndpoint --output text)"
[ "$estado" = "True" ] || { echo "FALLO: el endpoint sigue activo ($estado). Revísalo a mano." >&2; exit 1; }
notificaciones="$(aws s3api get-bucket-notification-configuration --bucket "$BUCKET_IMPORTACIONES" --profile finanzas --query 'length(LambdaFunctionConfigurations || `[]`)' --output text)"
[ "$notificaciones" = "0" ] || { echo "FALLO: la notificación de S3 sigue puesta. Revísalo a mano." >&2; exit 1; }
estado_mapeo="$(aws lambda get-event-source-mapping --uuid "$mapeo" --profile finanzas --query State --output text)"
{ [ "$estado_mapeo" = "Disabling" ] || [ "$estado_mapeo" = "Disabled" ]; } \
  || { echo "FALLO: el mapeo de la cola de solicitudes no se está parando ($estado_mapeo). Revísalo a mano." >&2; exit 1; }
estado_fotos="$(aws lambda get-event-source-mapping --uuid "$mapeo_fotos" --profile finanzas --query State --output text)"
{ [ "$estado_fotos" = "Disabling" ] || [ "$estado_fotos" = "Disabled" ]; } \
  || { echo "FALLO: el mapeo de la cola de fotos no se está parando ($estado_fotos). Revísalo a mano." >&2; exit 1; }
estado_programacion="$(aws scheduler get-schedule --name finanzas-ejecutor-recurrentes --group-name finanzas-app --profile finanzas --query State --output text)"
[ "$estado_programacion" = "DISABLED" ] || { echo "FALLO: la programación de recurrentes sigue $estado_programacion. Revísalo a mano." >&2; exit 1; }
estado_resumen="$(aws scheduler get-schedule --name finanzas-generador-resumen-ia --group-name finanzas-app --profile finanzas --query State --output text)"
[ "$estado_resumen" = "DISABLED" ] || { echo "FALLO: la programación del resumen con IA sigue $estado_resumen. Revísalo a mano." >&2; exit 1; }
hash_codigo="$(aws ssm get-parameter --name "$PARAMETRO_CODIGO" --profile finanzas --query Parameter.Value --output text 2>/dev/null || true)"
[ -z "$hash_codigo" ] || [ "${hash_codigo#"$PREFIJO_APAGADO"}" != "$hash_codigo" ] \
  || { echo "FALLO: el registro sigue abierto. Revísalo a mano." >&2; exit 1; }
echo "Endpoint desactivado, notificación de S3 quitada, colas de solicitudes y de fotos paradas (tarda unos segundos), recurrentes y resumen con IA en pausa y registro cerrado."
echo "Para volver a encender: scripts/encender-app.sh"
