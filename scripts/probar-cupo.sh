#!/usr/bin/env bash
# Prueba de extremo a extremo del cupo diario por persona contra AWS (etapa 6, ADR 0019):
#   - las tres APIs responden con el cupo instalado (su rol puede escribir el contador);
#   - el ítem cupo#<sub>#<día UTC> de finanzas-idempotencia solo lleva sus cuatro atributos;
#   - con un límite bajado a propósito en informes, la persona A recibe 429 problem+json
#     cupo-agotado con Retry-After, y la persona B sigue pudiendo leer;
#   - al restaurar la configuración, A vuelve a poder leer.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-cupo.sh
#
# Cambia durante unos segundos las variables de entorno de finanzas-informes-api
# (CUPO_LECTURAS_DIA) y las restaura al salir, pase lo que pase. No crea datos: solo lee.
# Los contadores de cupo de los usuarios de prueba caducan solos (TTL, 2 días).
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

FUNCION="finanzas-informes-api"
TABLA_CUPO="finanzas-idempotencia"
DIA_UTC="$(date -u +%Y-%m-%d)"
MES="$(date +%Y-%m)"
RUTA="/v1/informes/resumen?mes=$MES"
ENTORNO_ORIGINAL=""

limpiar_datos() { :; }   # solo lee: no hay datos que borrar

restaurar_entorno() {
  [ -n "$ENTORNO_ORIGINAL" ] || return 0
  echo "  (restaurando las variables de $FUNCION)"
  aws lambda update-function-configuration --function-name "$FUNCION" \
    --environment "$(jq -c '{Variables: .}' <<<"$ENTORNO_ORIGINAL")" --profile finanzas >/dev/null \
    && aws lambda wait function-updated --function-name "$FUNCION" --profile finanzas \
    && ENTORNO_ORIGINAL="" \
    || echo "  FALLO: no se pudieron restaurar las variables de $FUNCION: revísalo a mano" >&2
}
trap 'restaurar_entorno; limpiar' EXIT

# lecturas_de <sub> → el contador de lecturas de hoy (0 si aún no existe).
lecturas_de() {
  aws dynamodb get-item --table-name "$TABLA_CUPO" --consistent-read --profile finanzas \
    --key "$(jq -n --arg id "cupo#$1#$DIA_UTC" '{id: {S: $id}}')" \
    --query 'Item.lecturas.N' --output text | sed 's/^None$/0/'
}

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"
SUB_B="$(reclamos "$TOKEN_B" | jq -r .sub)"

echo "1. Las tres APIs responden con el cupo instalado"
pedir inf GET "$RUTA"
comprobar "GET informes" 200 "$(estado inf)"
pedir tx GET "/v1/transacciones?mes=$MES"
comprobar "GET transacciones" 200 "$(estado tx)"
pedir pl GET /v1/plantillas
comprobar "GET plantillas" 200 "$(estado pl)"

echo "2. El contador de A en finanzas-idempotencia"
aws dynamodb get-item --table-name "$TABLA_CUPO" --consistent-read --profile finanzas \
  --key "$(jq -n --arg id "cupo#$SUB_A#$DIA_UTC" '{id: {S: $id}}')" --output json >"$T/item.json"
# Solo id, expiration y los contadores (escrituras puede faltar si A aún no ha escrito hoy).
comprobar "atributos de más en el ítem" "" \
  "$(jq -r '.Item | keys - ["id", "expiration", "lecturas", "escrituras"] | join(",")' "$T/item.json")"
comprobar "tiene lecturas y caducidad" true "$(jq '.Item | has("lecturas") and has("expiration")' "$T/item.json")"
caduca="$(jq -r '.Item.expiration.N' "$T/item.json")"
dentro_de=$(( caduca - $(date -u +%s) ))
comprobar "caduca en 1 a 2 días" true "$([ "$dentro_de" -gt 86400 ] && [ "$dentro_de" -le 172800 ] && echo true || echo false)"

echo "3. Límite de lecturas bajado a propósito en $FUNCION"
CA="$(lecturas_de "$SUB_A")"
CB="$(lecturas_de "$SUB_B")"
LIMITE=$(( (CA > CB ? CA : CB) + 2 ))
ENTORNO_ORIGINAL="$(aws lambda get-function-configuration --function-name "$FUNCION" --profile finanzas \
  --query 'Environment.Variables' --output json)"
aws lambda update-function-configuration --function-name "$FUNCION" --profile finanzas >/dev/null \
  --environment "$(jq -c --arg l "$LIMITE" '{Variables: (. + {CUPO_LECTURAS_DIA: $l})}' <<<"$ENTORNO_ORIGINAL")"
aws lambda wait function-updated --function-name "$FUNCION" --profile finanzas
echo "  límite temporal: $LIMITE lecturas (A llevaba $CA, B llevaba $CB)"

for _ in $(seq $(( LIMITE - CA ))); do
  pedir dentro GET "$RUTA"
  [ "$(estado dentro)" = 200 ] || echo "  (aviso: una lectura dentro del cupo dio $(estado dentro))"
  sleep 0.3
done
pedir agotado GET "$RUTA"
comprobar "A pasa del límite" "429 urn:finanzas:problema:cupo-agotado" "$(estado agotado) $(jq -r .type "$T/agotado.b")"
comprobar "formato" "application/problem+json" "$(cabecera agotado content-type)"
espera="$(cabecera agotado retry-after)"
comprobar "Retry-After entre 1 y 86400" true \
  "$([[ "$espera" =~ ^[0-9]+$ ]] && [ "$espera" -ge 1 ] && [ "$espera" -le 86400 ] && echo true || echo false)"
pedir_con "$TOKEN_B" otra GET "$RUTA"
comprobar "B sigue leyendo" 200 "$(estado otra)"
# El contador es por persona y día, compartido por las tres APIs; el límite es de cada Lambda.
pedir otra_api GET "/v1/transacciones?mes=$MES"
comprobar "A en transacciones (límite 3.000)" 200 "$(estado otra_api)"

echo "4. Configuración restaurada"
restaurar_entorno
pedir restaurado GET "$RUTA"
comprobar "A vuelve a leer en informes" 200 "$(estado restaurado)"

terminar
