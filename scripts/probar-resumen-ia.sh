#!/usr/bin/env bash
# Prueba de extremo a extremo del resumen mensual con IA contra AWS (etapa 9, ADR 0026):
#   - registrar movimientos de prueba-a en un mes aislado (2020-02, y uno en 2020-01 para la
#     comparación) hace que finanzas-copia-resumen-ia guarde sus copias (D1);
#   - el generador, invocado DOS veces con {"mes": "2020-02"}, envía **un solo** resumen:
#     la primera vez "enviados": 1 y la segunda "yaEnviados": 1, con una sola marca (D3);
#   - los logs de las dos Lambdas no llevan el sub de prueba-a (docs/producto.md, "Privacidad");
#   - cada suscripción del tema filtra por un solo usuarioId (ADR 0022);
#   - las colas de fallidos de resumen-ia siguen vacías.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-resumen-ia.sh
#
# Si hay una suscripción de email filtrada por el sub de prueba-a (la de prueba, con un alias
# +prueba), debe llegar **un solo** email "Tu resumen de febrero de 2020". Llama una vez a
# Bedrock (Nova 2 Lite): unos 700 tokens. Solo datos ficticios de prueba-a@example.com; al
# terminar borra las transacciones, y limpiar_informes las copias, la marca y los resúmenes.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

TABLA="finanzas-datos"
GENERADOR="finanzas-generador-resumen-ia"
MES="2020-02"
MES_ANTERIOR="2020-01"
# id, fecha, tipo, céntimos, categoría, método, naturaleza (vacía en los ingresos)
MOVIMIENTOS=(
  "$(nuevo_uuid) 2020-02-03 INGRESO 200000 NOMINA TRANSFERENCIA -"
  "$(nuevo_uuid) 2020-02-05 GASTO 80000 VIVIENDA TRANSFERENCIA FIJO"
  "$(nuevo_uuid) 2020-02-10 GASTO 15050 ALIMENTACION TARJETA VARIABLE"
  "$(nuevo_uuid) 2020-01-20 GASTO 70000 VIVIENDA TRANSFERENCIA FIJO"
)
INICIO_MS="$(($(date +%s) * 1000))"
SUB_A=""

limpiar_datos() {
  local linea id fecha etag
  for linea in "${MOVIMIENTOS[@]}"; do
    read -r id fecha _ <<< "$linea"
    etag="$(curl -sS -o /dev/null -D - "$API/v1/transacciones/$fecha/$id" -H "Authorization: Bearer $TOKEN_A" \
      | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
    [ -n "$etag" ] && { pedir borrar DELETE "/v1/transacciones/$fecha/$id" -H "If-Match: $etag"; sleep 1.1; }
  done
  echo "  (limpieza: transacciones borradas)"
}
trap limpiar EXIT

registrar() { # <id> <fecha> <tipo> <céntimos> <categoría> <método> <naturaleza o ->
  local cuerpo
  cuerpo="$(jq -nc --arg id "$1" --arg f "$2" --arg t "$3" --argjson c "$4" --arg cat "$5" --arg m "$6" --arg n "$7" \
    '{id:$id, fecha:$f, tipo:$t, importeCentimos:$c, categoria:$cat, metodoPago:$m}
     + (if $n == "-" then {} else {naturalezaGasto:$n} end)')"
  pedir alta POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" -d "$cuerpo"
  comprobar "alta: $3 de $5 el $2" 201 "$(estado alta)"
  sleep 1.1
}

copia() { # <mes> → numTransacciones de la copia de prueba-a, o "nada"
  aws dynamodb get-item --table-name "$TABLA" --consistent-read \
    --key "$(jq -n --arg pk "USER#$SUB_A" --arg sk "RESUMENIACOPIA#$1" '{PK:{S:$pk},SK:{S:$sk}}')" \
    --profile finanzas --query 'Item.numTransacciones.N' --output text | sed 's/^None$/nada/'
}

esperar_copia() { # <mes> <transacciones> <segundos>
  local pasado=0
  until [ "$(copia "$1")" = "$2" ]; do
    [ "$pasado" -ge "$3" ] && return 1
    sleep 5
    pasado=$((pasado + 5))
  done
  echo "        (${pasado}s)"
}

personas_del_mes() { # <mes> → cuántas copias hay de ese mes en el GSI1 (de cualquiera)
  aws dynamodb query --table-name "$TABLA" --index-name GSI1 --key-condition-expression "GSI1PK = :pk" \
    --expression-attribute-values "$(jq -n --arg pk "RESUMENIAMES#$1" '{":pk":{S:$pk}}')" \
    --select COUNT --profile finanzas --query Count --output text
}

marcas() { # cuántas marcas RESUMENIA# tiene prueba-a para el mes
  aws dynamodb query --table-name "$TABLA" --key-condition-expression "PK = :pk AND SK = :sk" \
    --expression-attribute-values "$(jq -n --arg pk "USER#$SUB_A" --arg sk "RESUMENIA#$MES" '{":pk":{S:$pk},":sk":{S:$sk}}')" \
    --consistent-read --select COUNT --profile finanzas --query Count --output text
}

generar() { # <nombre>: invoca el generador con el mes de la prueba y guarda la respuesta
  aws lambda invoke --function-name "$GENERADOR" --payload "{\"mes\":\"$MES\"}" --cli-binary-format raw-in-base64-out \
    --cli-read-timeout 320 --profile finanzas --query FunctionError --output text "$T/$1.json" > "$T/$1.error"
}

sub_en_logs() { # <grupo> → cuántos eventos de log desde el inicio contienen el sub de prueba-a
  aws logs filter-log-events --log-group-name "$1" --start-time "$INICIO_MS" --filter-pattern "\"$SUB_A\"" \
    --profile finanzas --query 'events[].eventId' --output text | wc -w | tr -d ' '
}

cola_vacia() { # <nombre de la cola>
  local url
  url="$(aws sqs get-queue-url --queue-name "$1" --profile finanzas --query QueueUrl --output text)"
  comprobar "$1 vacía" 0 "$(aws sqs get-queue-attributes --queue-url "$url" --attribute-names ApproximateNumberOfMessages --profile finanzas --query 'Attributes.ApproximateNumberOfMessages' --output text)"
}

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"

echo "1. El mes de la prueba está aislado"
comprobar "nadie tiene copia de $MES" 0 "$(personas_del_mes "$MES")"

echo "2. Los movimientos dejan sus copias (D1)"
for linea in "${MOVIMIENTOS[@]}"; do
  # shellcheck disable=SC2086
  registrar $linea
done
esperar_copia "$MES" 3 120 || true
comprobar "copia de $MES con 3 movimientos" 3 "$(copia "$MES")"
esperar_copia "$MES_ANTERIOR" 1 60 || true
comprobar "copia de $MES_ANTERIOR con 1 movimiento" 1 "$(copia "$MES_ANTERIOR")"
comprobar "solo prueba-a tiene copia de $MES" 1 "$(personas_del_mes "$MES")"

echo "3. Dos ejecuciones del generador, un solo resumen (D3)"
generar primera
comprobar "primera ejecución sin error" None "$(cat "$T/primera.error")"
comprobar "primera: enviados, yaEnviados, fallidos" "1 0 0" "$(jq -r '"\(.enviados) \(.yaEnviados) \(.fallidos)"' "$T/primera.json")"
echo "        (sinComentario: $(jq -r .sinComentario "$T/primera.json"); 1 significaría que la IA no respondió algo válido)"
generar segunda
comprobar "segunda ejecución sin error" None "$(cat "$T/segunda.error")"
comprobar "segunda: enviados, yaEnviados, fallidos" "0 1 0" "$(jq -r '"\(.enviados) \(.yaEnviados) \(.fallidos)"' "$T/segunda.json")"
comprobar "una sola marca RESUMENIA#$MES" 1 "$(marcas)"

echo "4. Los logs no llevan el sub de prueba-a"
comprobar "logs del generador" 0 "$(sub_en_logs /aws/lambda/finanzas-generador-resumen-ia)"
comprobar "logs de la copia" 0 "$(sub_en_logs /aws/lambda/finanzas-copia-resumen-ia)"

echo "5. Cada suscripción del tema solo recibe lo de una persona (ADR 0022)"
# Exactamente un usuarioId, que sea un texto con forma de sub: un filtro como
# {"usuarioId":[{"exists":true}]} también tiene longitud 1 y dejaría pasar los de todos
# (revisión de seguridad de la etapa 9, R1).
TEMA="arn:aws:sns:eu-south-2:211107604348:finanzas-avisos"
pendientes=0
for suscripcion in $(aws sns list-subscriptions-by-topic --topic-arn "$TEMA" --profile finanzas --query 'Subscriptions[].SubscriptionArn' --output text); do
  if [ "$suscripcion" = "PendingConfirmation" ]; then pendientes=$((pendientes + 1)); continue; fi
  aws sns get-subscription-attributes --subscription-arn "$suscripcion" --profile finanzas \
    --query 'Attributes.[FilterPolicy,FilterPolicyScope]' --output text > "$T/filtro.txt"
  filtro="$(cut -f1 "$T/filtro.txt")"
  alcance="$(cut -f2 "$T/filtro.txt")"
  valores="$(jq -r 'if (keys == ["usuarioId"]) and (.usuarioId | type) == "array" and (.usuarioId | length) == 1 and (.usuarioId[0] | type) == "string" and (.usuarioId[0] | test("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")) then 1 else "mal" end' <<< "$filtro" 2>/dev/null || echo mal)"
  comprobar "filtro de la suscripción ${suscripcion##*:}" "1 MessageAttributes" "$valores $alcance"
done
echo "        ($pendientes pendientes de confirmar)"

echo "6. Las colas de fallidos de resumen-ia siguen vacías"
cola_vacia finanzas-copia-resumen-ia-fallidos
cola_vacia finanzas-generador-resumen-ia-fallidos

echo "Revisa el buzón de la suscripción de prueba: debe haber UN email \"Tu resumen de febrero de 2020\"."
terminar
