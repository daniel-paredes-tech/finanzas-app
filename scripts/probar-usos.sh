#!/usr/bin/env bash
# Prueba de extremo a extremo del contador de usos de las plantillas contra AWS (etapa 6,
# ADR 0018):
#   - registrar dos movimientos desde una plantilla deja `usos` = 2 en el listado;
#   - un movimiento manual no cuenta;
#   - borrar uno deja `usos` = 1;
#   - reenviar a mano el mismo evento (put-events, dos veces) no cambia nada;
#   - las colas de fallidos siguen vacías.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-usos.sh
#
# Solo datos ficticios de prueba-a@example.com. Al terminar borra la plantilla y sus
# transacciones; sus ítems de informes y sus marcas y contadores de usos (que la API no deja
# borrar) los borra limpiar_informes (scripts/lib/pruebas-e2e.sh). Termina con error si falla algo.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

TABLA="finanzas-datos"
BUS="finanzas-eventos"
COLA="finanzas-contador-usos-plantillas-fallidos"
HOY="$(date +%Y-%m-%d)"
PLANTILLA="$(nuevo_uuid)"
TX1="$(nuevo_uuid)"
TX2="$(nuevo_uuid)"
TX3="$(nuevo_uuid)"
SUB_A=""

# Las claves de los ítems de A con un prefijo de SK.
claves_de_a() { # <prefijo de SK>
  aws dynamodb query --table-name "$TABLA" --key-condition-expression "PK = :pk AND begins_with(SK, :sk)" \
    --expression-attribute-values "$(jq -n --arg pk "USER#$SUB_A" --arg sk "$1" '{":pk":{S:$pk},":sk":{S:$sk}}')" \
    --consistent-read --profile finanzas --query 'Items[].SK.S' --output text | tr '\t' '\n' | grep -v '^None$' | grep -v '^$'
}

limpiar_datos() {
  local tx etag sk
  for tx in "$TX1" "$TX2" "$TX3"; do
    etag="$(curl -sS -o /dev/null -D - "$API/v1/transacciones/$HOY/$tx" -H "Authorization: Bearer $TOKEN_A" \
      | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
    [ -n "$etag" ] && { pedir borrar DELETE "/v1/transacciones/$HOY/$tx" -H "If-Match: $etag"; sleep 1.1; }
  done
  pedir borrar DELETE "/v1/plantillas/$PLANTILLA" -H 'If-Match: "1"'
  # Las marcas y el contador (que la API no deja borrar) los borra limpiar_informes, después.
  echo "  (limpieza: plantilla y transacciones borradas)"
}
trap limpiar EXIT

# alta_desde <id> [origen]: un gasto de hoy, desde la plantilla (o manual).
alta() {
  local origen="${2:-PLANTILLA}" cuerpo
  cuerpo="$(jq -nc --arg id "$1" --arg f "$HOY" --arg o "$origen" --arg p "$PLANTILLA" \
    '{id:$id, fecha:$f, tipo:"GASTO", importeCentimos:150, categoria:"RESTAURANTES", metodoPago:"TARJETA",
      naturalezaGasto:"VARIABLE", origen:$o} + (if $o == "MANUAL" then {} else {origenId:$p} end)')"
  pedir alta POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" -d "$cuerpo"
  comprobar "alta $origen" 201 "$(estado alta)"
  sleep 1.1
}

# esperar_usos <n> <segundos>: hasta que el listado diga `usos` = n para la plantilla.
esperar_usos() {
  local pasado=0
  while :; do
    pedir lista GET /v1/plantillas
    [ "$(jq --arg p "$PLANTILLA" '.plantillas[] | select(.id == $p) | .usos' "$T/lista.b")" = "$1" ] \
      && { echo "        (en ${pasado}s)"; return 0; }
    [ "$pasado" -ge "$2" ] && return 1
    sleep 3
    pasado=$((pasado + 3))
  done
}

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"

echo "1. Una plantilla nueva empieza sin usos"
pedir crear POST /v1/plantillas -H "Idempotency-Key: $(nuevo_uuid)" \
  -d "{\"id\":\"$PLANTILLA\",\"nombre\":\"Café ficticio\",\"tipo\":\"GASTO\",\"importeCentimos\":150,\"categoria\":\"RESTAURANTES\",\"metodoPago\":\"TARJETA\",\"naturalezaGasto\":\"VARIABLE\",\"etiquetas\":[],\"orden\":0}"
comprobar "POST de la plantilla" 201 "$(estado crear)"
esperar_usos 0 0 >/dev/null
comprobar "usos al crearla" 0 "$(jq --arg p "$PLANTILLA" '.plantillas[] | select(.id == $p) | .usos' "$T/lista.b")"

echo "2. Dos movimientos desde la plantilla y uno manual"
alta "$TX1"
alta "$TX2"
alta "$TX3" MANUAL
esperar_usos 2 60 || true
comprobar "usos tras dos registros" 2 "$(jq --arg p "$PLANTILLA" '.plantillas[] | select(.id == $p) | .usos' "$T/lista.b")"
comprobar "marcas en la tabla" 2 "$(claves_de_a "USOPLANTILLA#$PLANTILLA#" | wc -l | tr -d ' ')"

echo "3. Borrar uno lo descuenta"
pedir del DELETE "/v1/transacciones/$HOY/$TX1" -H 'If-Match: "1"'
comprobar "DELETE de la transacción" 204 "$(estado del)"
esperar_usos 1 60 || true
comprobar "usos tras borrar uno" 1 "$(jq --arg p "$PLANTILLA" '.plantillas[] | select(.id == $p) | .usos' "$T/lista.b")"

echo "4. Reenviar a mano el mismo evento no cambia nada"
pedir actual GET "/v1/transacciones/$HOY/$TX2"
# Sin la transacción, el evento saldría sin ella y acabaría en las colas de fallidos: no se
# publica (como en probar-eventos.sh).
if [ "$(estado actual)" != 200 ]; then
  comprobar "la transacción a reenviar existe" 200 "$(estado actual)"
  echo "  (no se reenvía nada)"
  terminar
  exit
fi
jq -c --arg u "$SUB_A" --arg id "e2e-usos-$(nuevo_uuid)" --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  '{version:1, idEvento:$id, ocurridoEn:$t, correlationId:"e2e-usos", usuarioId:$u,
    transaccion: ({id,fecha,version,tipo,importeCentimos,moneda,categoria,metodoPago,naturalezaGasto,etiquetas,origen,origenId}
                  | with_entries(select(.value != null)))}' "$T/actual.b" > "$T/detalle.json"
jq -n --arg bus "$BUS" --rawfile d "$T/detalle.json" \
  '[{EventBusName:$bus, Source:"finanzas.transacciones", DetailType:"TransaccionRegistrada", Detail:($d|rtrimstr("\n"))}]' > "$T/entradas.json"
for vez in 1 2; do
  comprobar "put-events (vez $vez)" 0 "$(aws events put-events --entries "file://$T/entradas.json" --profile finanzas --query FailedEntryCount --output text)"
done
sleep 15
pedir lista GET /v1/plantillas
comprobar "usos tras el reenvío" 1 "$(jq --arg p "$PLANTILLA" '.plantillas[] | select(.id == $p) | .usos' "$T/lista.b")"

echo "5. La cola de fallidos sigue vacía"
URL_COLA="$(aws sqs get-queue-url --queue-name "$COLA" --profile finanzas --query QueueUrl --output text)"
comprobar "$COLA" 0 "$(aws sqs get-queue-attributes --queue-url "$URL_COLA" --attribute-names ApproximateNumberOfMessages --profile finanzas --query 'Attributes.ApproximateNumberOfMessages' --output text)"

terminar
