#!/usr/bin/env bash
# Permite o quita el origen de desarrollo (http://localhost:5173) en el CORS de la API y de los
# dos buckets que reciben subidas desde el navegador (mantenimiento 02, C3).
#
#   scripts/cors-desarrollo.sh activar      antes de trabajar con `npm run dev`
#   scripts/cors-desarrollo.sh desactivar   al terminar (estado normal: las webs de infra/)
#
# Por qué: con la app en uso, cualquier página servida en localhost:5173 del ordenador de una
# persona podría llamar a la API con su token si lo tuviera (riesgo aceptado en el ADR 0014
# mientras se desarrollaba).
#
# El estado normal vive en el repositorio (ADR 0033): infra/apigateway/cors.json y
# infra/s3/*/cors.json, con la web de producción y la de staging. El script envía esos archivos
# completos (más localhost al activar): así desactivar nunca borra un origen que no conoce, y
# update-api y put-bucket-cors, que sustituyen toda la configuración, no pierden nada.
set -euo pipefail

accion="${1:-}"
case "$accion" in
  activar | desactivar) ;;
  *) echo "Uso: $0 activar|desactivar" >&2; exit 2 ;;
esac

API_ID="z95mnpns7e"
LOCAL="http://localhost:5173"
BUCKETS=(finanzas-importaciones-48109cfd:importaciones finanzas-tickets-340cec2e:tickets)
raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# Filtro de jq que deja los orígenes de infra/ y, al activar, añade localhost al final.
if [ "$accion" = activar ]; then
  con_local='(. - [$l]) + [$l]'
else
  con_local='.'
fi

# API: la configuración completa de infra/apigateway/cors.json.
jq --arg id "$API_ID" --arg l "$LOCAL" \
  "{ApiId: \$id, CorsConfiguration: (.AllowOrigins |= ($con_local))}" \
  "$raiz/infra/apigateway/cors.json" >"$tmp/api.json"
aws apigatewayv2 update-api --cli-input-json "file://$tmp/api.json" --profile finanzas --query CorsConfiguration.AllowOrigins --output text

# Buckets: la regla de infra/s3/<carpeta>/cors.json.
for par in "${BUCKETS[@]}"; do
  bucket="${par%%:*}"
  carpeta="${par##*:}"
  jq --arg l "$LOCAL" ".CORSRules[0].AllowedOrigins |= ($con_local)" "$raiz/infra/s3/$carpeta/cors.json" >"$tmp/$carpeta.json"
  aws s3api put-bucket-cors --bucket "$bucket" --cors-configuration "file://$tmp/$carpeta.json" --profile finanzas
  echo "$bucket: $(aws s3api get-bucket-cors --bucket "$bucket" --profile finanzas --query 'CORSRules[0].AllowedOrigins' --output text)"
done

if [ "$accion" = activar ]; then
  echo "Recuerda: con datos reales, ejecuta 'scripts/cors-desarrollo.sh desactivar' al terminar de desarrollar."
fi
# Para comprobarlo en cualquier momento (solo lectura):
#   aws apigatewayv2 get-api --api-id z95mnpns7e --profile finanzas --query CorsConfiguration.AllowOrigins
