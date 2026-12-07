#!/usr/bin/env bash
# Corte de emergencia del gasto (ADR 0019, decisión D1): apaga la app al momento y sin coste.
#
#   scripts/apagar-app.sh        pide confirmación [s/N]; lo deshace scripts/encender-app.sh
#
# Qué apaga:
#   - el endpoint de la API (update-api --disable-execute-api-endpoint): la URL deja de
#     responder, también a quien NO tiene token, que es lo único que el throttling por ruta no
#     frena (ADR 0019, "Lo verificado con un experimento");
#   - (bloque D de la etapa 6) el disparador de S3 de la importación, cuando exista.
# Qué NO apaga, a propósito:
#   - el mapeo de Streams del publicador: sin API no hay escrituras nuevas, y pararlo podría
#     hacer perder eventos (el stream solo los guarda 24 h);
#   - la web (CloudFront): cuesta casi nada y sin API no sirve para nada.
#
# Variables: CUENTA_AWS_ESPERADA (el ID de la cuenta del proyecto), definida en tu terminal y
# nunca en el repositorio, como en scripts/migrar.sh. Si la sesión es de otra cuenta, no hace nada.
set -euo pipefail

API_ID="z95mnpns7e"   # finanzas-api (docs/registro-recursos.md)

esperada="${CUENTA_AWS_ESPERADA:?Define CUENTA_AWS_ESPERADA con el ID de la cuenta del proyecto}"
if ! cuenta="$(aws sts get-caller-identity --profile finanzas --query Account --output text 2>/dev/null)"; then
  echo "La sesión ha caducado o no hay credenciales: ejecuta 'aws login --profile finanzas'." >&2
  exit 1
fi
[ "$cuenta" = "$esperada" ] || { echo "La sesión es de la cuenta $cuenta, no de $esperada: no se hace nada." >&2; exit 1; }

echo "Se va a APAGAR la app en la cuenta $cuenta:"
echo "  - desactivar el endpoint de la API $API_ID (la web dejará de funcionar)"
printf "¿Seguir? [s/N] "
read -r respuesta
[ "$respuesta" = "s" ] || { echo "Cancelado: no se ha cambiado nada."; exit 1; }

aws apigatewayv2 update-api --api-id "$API_ID" --disable-execute-api-endpoint --profile finanzas >/dev/null

estado="$(aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query DisableExecuteApiEndpoint --output text)"
[ "$estado" = "True" ] || { echo "FALLO: el endpoint sigue activo ($estado). Revísalo a mano." >&2; exit 1; }
echo "Endpoint desactivado. Puede tardar unos segundos en dejar de responder."
echo "Para volver a encender: scripts/encender-app.sh"
