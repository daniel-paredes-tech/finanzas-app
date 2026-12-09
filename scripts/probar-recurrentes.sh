#!/usr/bin/env bash
# Prueba de extremo a extremo de recurrentes contra AWS (etapa 7, ADR 0023):
#   - la API: crear (y repetir con la misma Idempotency-Key, 422 con otro cuerpo), editar con
#     If-Match (412 con uno antiguo, 428 sin él), aislamiento entre usuarios y 401;
#   - los criterios de "terminado": invocar el ejecutor dos veces el mismo día crea el
#     recurrente una sola vez; cambiar diaDelMes después de generado el mes no lo duplica; un
#     recurrente con día 31 se crea el 30 de noviembre. Las transacciones las crea de verdad la
#     cadena completa (marca → stream → publicador → bus → cola → transacciones);
#   - las colas de fallidos siguen vacías.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-recurrentes.sh
#
# CUIDADO: el ejecutor procesa los recurrentes de TODAS las personas del día que se le pase. Dos
# defensas para no crear movimientos de noviembre a personas reales:
#   - el ejecutor solo genera recurrentes creados no después de ese día (`creadoEn`, revisión de
#     seguridad de la etapa 7, R1). Por eso el script retrocede la `creadoEn` de los de prueba-a
#     (datos ficticios, directamente en DynamoDB, como al limpiar);
#   - antes de invocarlo, comprueba en GSI1 que los únicos de los días 30 y 31 son de prueba-a.
#
# Solo datos ficticios de prueba-a@example.com. Al terminar vacía su partición (también las
# guardas TXID#, que la API no deja borrar). Termina con error si falla algo.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

TABLA="finanzas-datos"
EJECUTOR="finanzas-ejecutor-recurrentes"
# Si se cambia HOY a un día que no sea el último del mes, cambian los días que procesa el
# ejecutor (dias_a_procesar): hay que cambiar también los de solo_de_prueba_a (seguridad, R7).
HOY="2026-11-30"
REC_31="$(nuevo_uuid)"   # alquiler, día 31: se crea el 30 de noviembre
REC_30="$(nuevo_uuid)"   # nómina, día 30
SUB_A=""

limpiar_datos() { [ -n "$SUB_A" ] && vaciar_particion "$SUB_A"; }
trap limpiar EXIT

alta() { # <id> <cuerpo sin id> [clave]
  local cuerpo
  cuerpo="$(jq -c --arg id "$1" '. + {id: $id}' <<< "$2")"
  pedir alta POST /v1/recurrentes -H "Idempotency-Key: ${3:-$(nuevo_uuid)}" -d "$cuerpo"
  sleep 1.1
}
ALQUILER='{"nombre":"Alquiler ficticio","tipo":"GASTO","importeCentimos":80000,"categoria":"VIVIENDA","metodoPago":"TRANSFERENCIA","naturalezaGasto":"FIJO","diaDelMes":31,"activo":true}'
NOMINA='{"nombre":"Nómina ficticia","tipo":"INGRESO","importeCentimos":180000,"categoria":"NOMINA","metodoPago":"TRANSFERENCIA","diaDelMes":30,"activo":true}'

# solo_de_prueba_a <día>: éxito si todos los recurrentes de ese día en GSI1 son de prueba-a.
solo_de_prueba_a() {
  local ajenos
  ajenos="$(aws dynamodb query --table-name "$TABLA" --index-name GSI1 --key-condition-expression "GSI1PK = :d" \
    --expression-attribute-values "$(jq -n --arg d "REC#DIA#$1" '{":d":{S:$d}}')" --projection-expression GSI1SK \
    --profile finanzas --query 'Items[].GSI1SK.S' --output text | tr '\t' '\n' | grep -v '^None$' | grep -v '^$' | grep -vc "^USER#$SUB_A#")"
  [ "$ajenos" = "0" ]
}

ejecutar() { # <nombre> → invoca el ejecutor con {"hoy": $HOY}
  echo "{\"hoy\":\"$HOY\"}" > "$T/hoy.json"
  aws lambda invoke --function-name "$EJECUTOR" --payload "fileb://$T/hoy.json" --profile finanzas "$T/$1.json" \
    --query FunctionError --output text > "$T/$1.error"
}

# esperar_transaccion <id> <segundos>: hasta que la API devuelva la transacción del recurrente.
esperar_transaccion() {
  local pasado=0
  while :; do
    pedir tx GET "/v1/transacciones/$HOY/REC-$1-${HOY%-*}"
    [ "$(estado tx)" = 200 ] && { echo "        (${pasado}s)"; return 0; }
    [ "$pasado" -ge "$2" ] && return 1
    sleep 5
    pasado=$((pasado + 5))
  done
}

recurrentes_de_noviembre() { # cuántas transacciones con origen RECURRENTE tiene A en noviembre
  pedir lista GET "/v1/transacciones?mes=${HOY%-*}"
  jq '[.transacciones[] | select(.origen == "RECURRENTE")] | length' "$T/lista.b"
}

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"

echo "1. La API"
CLAVE="$(nuevo_uuid)"
alta "$REC_31" "$ALQUILER" "$CLAVE"
comprobar "POST del alquiler" "201 \"1\"" "$(estado alta) $(cabecera alta etag)"
alta "$REC_31" "$ALQUILER" "$CLAVE"
comprobar "repetir con la misma clave" 201 "$(estado alta)"
alta "$REC_31" "$(jq -c '.importeCentimos = 1' <<< "$ALQUILER")" "$CLAVE"
comprobar "misma clave, otro cuerpo" 422 "$(estado alta)"
alta "$REC_30" "$NOMINA"
comprobar "POST de la nómina" 201 "$(estado alta)"
pedir lista GET /v1/recurrentes
comprobar "listado por día" "Nómina ficticia,Alquiler ficticio" "$(jq -r '[.recurrentes[].nombre] | join(",")' "$T/lista.b")"
pedir_con "$TOKEN_B" de_b GET "/v1/recurrentes/$REC_31"
comprobar "B no ve el recurrente de A" 404 "$(estado de_b)"
pedir sin_if PUT "/v1/recurrentes/$REC_31" -d "$ALQUILER"
comprobar "PUT sin If-Match" 428 "$(estado sin_if)"
sleep 1.1
sin_token_en "GET /v1/recurrentes" "POST /v1/recurrentes" "GET /v1/recurrentes/$REC_31" "PUT /v1/recurrentes/$REC_31" "DELETE /v1/recurrentes/$REC_31"
id_token_rechazado_en /v1/recurrentes

echo "2. El ejecutor, dos veces el mismo día ($HOY)"
# Los recurrentes de prueba-a "existían" ya ese día: se retrocede su creadoEn (solo ficticios).
for rec in "$REC_31" "$REC_30"; do
  aws dynamodb update-item --table-name "$TABLA" --profile finanzas \
    --key "$(jq -n --arg pk "USER#$SUB_A" --arg sk "REC#$rec" '{PK:{S:$pk},SK:{S:$sk}}')" \
    --update-expression "SET creadoEn = :antes" --condition-expression "attribute_exists(PK)" \
    --expression-attribute-values '{":antes":{"S":"2020-01-01T00:00:00Z"}}'
done
if ! solo_de_prueba_a 30 || ! solo_de_prueba_a 31; then
  comprobar "los días 30 y 31 solo tienen recurrentes de prueba-a" si no
  echo "  (no se invoca el ejecutor: crearía movimientos de noviembre a otras personas)"
  terminar
  exit
fi
ejecutar primera
comprobar "primera ejecución" "None 2" "$(cat "$T/primera.error") $(jq .generados "$T/primera.json")"
ejecutar segunda
comprobar "segunda ejecución, el mismo día" "None 0" "$(cat "$T/segunda.error") $(jq .generados "$T/segunda.json")"
esperar_transaccion "$REC_31" 120 || true
comprobar "el 31 se crea el 30 de noviembre" "200 $HOY RECURRENTE $REC_31" \
  "$(estado tx) $(jq -r '"\(.fecha) \(.origen) \(.origenId)"' "$T/tx.b")"
comprobar "su nota es el nombre" "Alquiler ficticio" "$(jq -r .nota "$T/tx.b")"
esperar_transaccion "$REC_30" 60 || true
comprobar "la nómina del día 30" 200 "$(estado tx)"

echo "3. Cambiar diaDelMes después de generado no duplica"
pedir rec GET "/v1/recurrentes/$REC_31"
comprobar "la marca sube la versión" "\"2\" ${HOY%-*}" "$(cabecera rec etag) $(jq -r .ultimoMesGenerado "$T/rec.b")"
pedir viejo PUT "/v1/recurrentes/$REC_31" -H 'If-Match: "1"' -d "$(jq -c '.diaDelMes = 30' <<< "$ALQUILER")"
comprobar "PUT con el ETag de antes de la marca" 412 "$(estado viejo)"
sleep 1.1
pedir cambio PUT "/v1/recurrentes/$REC_31" -H 'If-Match: "2"' -d "$(jq -c '.diaDelMes = 30' <<< "$ALQUILER")"
comprobar "PUT diaDelMes 31 → 30" "200 \"3\"" "$(estado cambio) $(cabecera cambio etag)"
ejecutar tercera
comprobar "ejecución tras el cambio" "None 0" "$(cat "$T/tercera.error") $(jq .generados "$T/tercera.json")"
sleep 20
comprobar "transacciones recurrentes de noviembre" 2 "$(recurrentes_de_noviembre)"

echo "4. Las colas de fallidos siguen vacías"
for cola in finanzas-ejecutor-recurrentes-fallidos finanzas-publicador-fallidos finanzas-solicitudes-transacciones-fallidos; do
  url_cola="$(aws sqs get-queue-url --queue-name "$cola" --profile finanzas --query QueueUrl --output text)"
  comprobar "$cola" 0 "$(aws sqs get-queue-attributes --queue-url "$url_cola" --attribute-names ApproximateNumberOfMessages --profile finanzas --query 'Attributes.ApproximateNumberOfMessages' --output text)"
done

terminar
