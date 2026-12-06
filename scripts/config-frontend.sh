#!/usr/bin/env bash
# Imprime la configuración de la web como variables de entorno (ADR 0013), leyéndola de AWS
# con comandos de solo lectura. No escribe ningún archivo: nada de .env en el repositorio ni
# valores puestos a mano que se queden viejos.
#
#   eval "$(scripts/config-frontend.sh)"      # en la shell actual
#   make frontend-dev                          # lo hace por ti y arranca Vite
#
# Son IDs públicos (van dentro de la web que descarga cualquier navegador), no secretos.
# Necesita la AWS CLI con una sesión vigente (aws login --profile finanzas).
set -euo pipefail

uno() { # <descripción> <valor>: exactamente un valor, o error
  local cuantos
  cuantos="$(wc -w <<<"$2" | tr -d ' ')"
  if [ "$cuantos" != 1 ]; then
    echo "No encuentro $1 (o hay $cuantos con ese nombre). ¿Sesión de aws login caducada?" >&2
    exit 1
  fi
  printf '%s' "$2"
}

api="$(aws apigatewayv2 get-apis --profile finanzas --query "Items[?Name=='finanzas-api'].ApiEndpoint" --output text)"
pool="$(aws cognito-idp list-user-pools --max-results 20 --profile finanzas --query "UserPools[?Name=='finanzas-usuarios'].Id" --output text)"
pool="$(uno "el User Pool finanzas-usuarios" "$pool")"
cliente="$(aws cognito-idp list-user-pool-clients --user-pool-id "$pool" --profile finanzas --query "UserPoolClients[?ClientName=='finanzas-web'].ClientId" --output text)"

printf 'export VITE_API_URL=%q\n' "$(uno "la API finanzas-api" "$api")"
printf 'export VITE_COGNITO_USER_POOL_ID=%q\n' "$pool"
printf 'export VITE_COGNITO_CLIENTE_ID=%q\n' "$(uno "el cliente finanzas-web" "$cliente")"
