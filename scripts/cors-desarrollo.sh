#!/usr/bin/env bash
# Permite o quita el origen de desarrollo (http://localhost:5173) en el CORS de la API y de los
# tres buckets que reciben subidas desde el navegador (mantenimiento 02, C3; portabilidad en la
# mejora 05, ADR 0036). La descarga del ZIP es una navegación normal y no necesita CORS.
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
BUCKETS=(
  finanzas-importaciones-48109cfd:importaciones
  finanzas-tickets-340cec2e:tickets
  finanzas-portabilidad-5b8e2c71:portabilidad
)
raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

abortar() { # <mensaje>
  echo "$1 No se ha cambiado nada." >&2
  exit 1
}

# --- 1. Leer el estado real (solo lectura) y compararlo con infra/ ---
# update-api y put-bucket-cors sustituyen toda la configuración: si en AWS hay algo más que
# los orígenes que no está en infra/ (un cambio a mano), se perdería. Antes de escribir nada se
# comprueba la API y los tres buckets; si uno difiere o no se puede leer, no se toca ninguno.
# Los orígenes no cuentan (es lo que cambia este script) ni el orden de las listas.
normalizar='def ordenar: walk(if type == "array" then sort else . end);'
comparar() { # <filtro que quita los orígenes> <real> <de infra/> <pieza>
  # Con -e, jq sale con 1 si el resultado es false (difiere); cualquier otro código es un error
  # suyo (un JSON roto, por ejemplo) y no debe confundirse con una diferencia.
  local codigo=0
  jq -n -e --slurpfile real "$2" --slurpfile infra "$3" \
    "$normalizar (\$real[0] | $1 | ordenar) == (\$infra[0] | $1 | ordenar)" >/dev/null || codigo=$?
  case "$codigo" in
    0) ;;
    1) abortar "El CORS real de $4 difiere de ${3#"$raiz/"} en algo más que los orígenes." ;;
    *) abortar "No he podido comparar el CORS de $4 con ${3#"$raiz/"}: jq ha salido con el código $codigo." ;;
  esac
}

aws apigatewayv2 get-api --api-id "$API_ID" --profile finanzas --query CorsConfiguration --output json >"$tmp/api-real.json" ||
  abortar "No he podido leer el CORS real de la API."
for par in "${BUCKETS[@]}"; do
  bucket="${par%%:*}"
  aws s3api get-bucket-cors --bucket "$bucket" --profile finanzas --output json >"$tmp/${par##*:}-real.json" ||
    abortar "No he podido leer el CORS real de $bucket."
done

comparar 'del(.AllowOrigins)' "$tmp/api-real.json" "$raiz/infra/apigateway/cors.json" "la API"
for par in "${BUCKETS[@]}"; do
  carpeta="${par##*:}"
  comparar 'del(.CORSRules[]?.AllowedOrigins)' "$tmp/$carpeta-real.json" "$raiz/infra/s3/$carpeta/cors.json" "${par%%:*}"
done

# --- 2. Escribir ---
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
  # Relectura informativa: S3 tiene consistencia eventual en la configuración del bucket y puede
  # devolver la anterior unos segundos, así que se reintenta unas pocas veces antes de avisar.
  esperados="$(jq -c '.CORSRules[0].AllowedOrigins' "$tmp/$carpeta.json")"
  leidos=""
  for intento in 1 2 3 4 5; do
    [ "$intento" = 1 ] || sleep 2
    leidos="$(aws s3api get-bucket-cors --bucket "$bucket" --profile finanzas --query 'CORSRules[0].AllowedOrigins' --output json | jq -c .)" || leidos=""
    if [ "$leidos" = "$esperados" ]; then break; fi
  done
  echo "$bucket: $(jq -r 'join(" ")' <<<"${leidos:-[]}" 2>/dev/null || echo "$leidos")"
  [ "$leidos" = "$esperados" ] ||
    echo "Aviso: $bucket aún no devuelve los orígenes escritos; compruébalo en unos segundos." >&2
done

if [ "$accion" = activar ]; then
  echo "Recuerda: con datos reales, ejecuta 'scripts/cors-desarrollo.sh desactivar' al terminar de desarrollar."
fi
# Para comprobarlo en cualquier momento (solo lectura):
#   aws apigatewayv2 get-api --api-id z95mnpns7e --profile finanzas --query CorsConfiguration.AllowOrigins
