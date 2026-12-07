#!/usr/bin/env bash
# Deshace scripts/apagar-app.sh (ADR 0019): vuelve a activar el endpoint de la API.
#
#   scripts/encender-app.sh      pide confirmación [s/N]
#
# Antes de encender, revisa por qué se apagó (alarmas, logs de acceso, Cost Explorer): si el
# ataque o el bucle sigue, volverá a gastar.
#
# Variables: CUENTA_AWS_ESPERADA, como en scripts/apagar-app.sh.
set -euo pipefail

API_ID="z95mnpns7e"   # finanzas-api (docs/registro-recursos.md)

esperada="${CUENTA_AWS_ESPERADA:?Define CUENTA_AWS_ESPERADA con el ID de la cuenta del proyecto}"
if ! cuenta="$(aws sts get-caller-identity --profile finanzas --query Account --output text 2>/dev/null)"; then
  echo "La sesión ha caducado o no hay credenciales: ejecuta 'aws login --profile finanzas'." >&2
  exit 1
fi
[ "$cuenta" = "$esperada" ] || { echo "La sesión es de la cuenta $cuenta, no de $esperada: no se hace nada." >&2; exit 1; }

echo "Se va a ENCENDER la app en la cuenta $cuenta:"
echo "  - activar el endpoint de la API $API_ID"
printf "¿Seguir? [s/N] "
read -r respuesta
[ "$respuesta" = "s" ] || { echo "Cancelado: no se ha cambiado nada."; exit 1; }

aws apigatewayv2 update-api --api-id "$API_ID" --no-disable-execute-api-endpoint --profile finanzas >/dev/null

estado="$(aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query DisableExecuteApiEndpoint --output text)"
[ "$estado" = "False" ] || { echo "FALLO: el endpoint sigue desactivado ($estado). Revísalo a mano." >&2; exit 1; }
echo "Endpoint activado. Puede tardar unos segundos en volver a responder."
