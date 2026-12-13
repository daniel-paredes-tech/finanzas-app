#!/usr/bin/env bash
# Permite o quita el origen de desarrollo (http://localhost:5173) en el CORS de la API y de los
# dos buckets que reciben subidas desde el navegador (mantenimiento 02, C3).
#
#   scripts/cors-desarrollo.sh activar      antes de trabajar con `npm run dev`
#   scripts/cors-desarrollo.sh desactivar   al terminar (estado normal: solo la web real)
#
# Por qué: con la app en uso, cualquier página servida en localhost:5173 del ordenador de una
# persona podría llamar a la API con su token si lo tuviera (riesgo aceptado en el ADR 0014
# mientras se desarrollaba). Los JSON de infra/s3/*/cors.json son el estado normal, sin localhost.
set -euo pipefail

accion="${1:-}"
case "$accion" in
  activar | desactivar) ;;
  *) echo "Uso: $0 activar|desactivar" >&2; exit 2 ;;
esac

API_ID="z95mnpns7e"
WEB="https://d2p2v3xreq3qqe.cloudfront.net"
LOCAL="http://localhost:5173"
BUCKETS=(finanzas-importaciones-48109cfd:importaciones finanzas-tickets-340cec2e:tickets)
raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

if [ "$accion" = activar ]; then
  origenes="[\"$WEB\",\"$LOCAL\"]"
else
  origenes="[\"$WEB\"]"
fi

# API: se cambian solo los orígenes; el resto del CORS se conserva tal cual.
aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query CorsConfiguration --output json \
  | jq --argjson o "$origenes" '{ApiId: "'"$API_ID"'", CorsConfiguration: (. + {AllowOrigins: $o})}' >"$tmp/api.json"
aws apigatewayv2 update-api --cli-input-json "file://$tmp/api.json" --profile finanzas --query CorsConfiguration.AllowOrigins --output text

# Buckets: la regla del repositorio, con los orígenes que tocan.
for par in "${BUCKETS[@]}"; do
  bucket="${par%%:*}"
  carpeta="${par##*:}"
  jq --argjson o "$origenes" '.CORSRules[0].AllowedOrigins = $o' "$raiz/infra/s3/$carpeta/cors.json" >"$tmp/$carpeta.json"
  aws s3api put-bucket-cors --bucket "$bucket" --cors-configuration "file://$tmp/$carpeta.json" --profile finanzas
  echo "$bucket: $(aws s3api get-bucket-cors --bucket "$bucket" --profile finanzas --query 'CORSRules[0].AllowedOrigins' --output text)"
done

if [ "$accion" = activar ]; then
  echo "Recuerda: con datos reales, ejecuta 'scripts/cors-desarrollo.sh desactivar' al terminar de desarrollar."
fi
# Para comprobarlo en cualquier momento (solo lectura):
#   aws apigatewayv2 get-api --api-id z95mnpns7e --profile finanzas --query CorsConfiguration.AllowOrigins
