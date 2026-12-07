#!/usr/bin/env bash
# Prueba de extremo a extremo de la etapa 5 contra AWS: eventos y resumen mensual (ADR 0015 y
# 0017). Criterios de "terminado" (docs/etapas.md):
#   - registrar, editar y borrar un movimiento actualiza el resumen;
#   - mover un movimiento a otro mes actualiza los dos resúmenes;
#   - reenviar a mano el mismo evento (put-events) no cambia el resultado;
#   - escribir ítems TAG# (o INFTX#) no invoca al publicador (métricas del mapeo de Streams).
# Además: las colas de fallidos siguen vacías, los logs no llevan el importe de prueba, y el
# 412 con un If-Match antiguo sigue funcionando.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-eventos.sh
#
# Solo datos ficticios de la usuaria de prueba prueba-a@example.com. Al terminar borra su
# transacción y todos sus ítems de informes (copias, lápidas, etiquetas y resúmenes), que crean
# los proyectores y no se pueden borrar por la API. Termina con error si falla algo.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

TABLA="finanzas-datos"
BUS="finanzas-eventos"
MAPEO="e6df3c79-1d23-482f-83c3-8269770b4fb6"   # docs/registro-recursos.md
COLAS="finanzas-publicador-fallidos finanzas-proyector-resumen-fallidos finanzas-proyector-etiquetas-fallidos"
ID="$(nuevo_uuid)"
HOY="$(date +%Y-%m-%d)"
MES="${HOY%-*}"
# El mes anterior, con aritmética de fechas de macOS (date -v) o de GNU (date -d).
MES_ANT="$(date -v-1m +%Y-%m 2>/dev/null || date -d "$HOY -1 month" +%Y-%m)"
FECHA_ANT="$MES_ANT-01"
# Un importe raro: si aparece en algún log, es que un log lleva datos de la persona.
IMPORTE=98765
EDITADO=43219
INICIO_PRUEBA="$(date -u +%s)"
SUB_A=""

# Espera hasta `segundos` a que `jq_filtro` sobre el resumen del `mes` dé "true".
esperar_resumen() { # <mes> <filtro jq> <segundos> → deja el resumen en $T/resumen.b
  local mes="$1" filtro="$2" limite="$3" pasado=0
  while :; do
    pedir resumen GET "/v1/informes/resumen?mes=$mes"
    if [ "$(estado resumen)" = 200 ] && [ "$(jq -r "$filtro" "$T/resumen.b")" = true ]; then
      echo "        (en ${pasado}s)"
      return 0
    fi
    [ "$pasado" -ge "$limite" ] && return 1
    sleep 3
    pasado=$((pasado + 3))
  done
}

# Las claves de los ítems de A en la tabla, de un tipo (prefijo de SK).
claves_de_a() { # <prefijo de SK>
  aws dynamodb query --table-name "$TABLA" --key-condition-expression "PK = :pk AND begins_with(SK, :sk)" \
    --expression-attribute-values "$(jq -n --arg pk "USER#$SUB_A" --arg sk "$1" '{":pk":{S:$pk},":sk":{S:$sk}}')" \
    --consistent-read --profile finanzas --query 'Items[].SK.S' --output text
}

# Los ítems de informes de A los borra después limpiar_informes (scripts/lib/pruebas-e2e.sh).
limpiar_datos() {
  local ruta etag
  # La transacción, esté en el mes que esté.
  for ruta in "/v1/transacciones/$HOY/$ID" "/v1/transacciones/$FECHA_ANT/$ID"; do
    etag="$(curl -sS -o /dev/null -D - "$API$ruta" -H "Authorization: Bearer $TOKEN_A" \
      | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
    if [ -n "$etag" ]; then
      curl -sS -o /dev/null -X DELETE "$API$ruta" -H "Authorization: Bearer $TOKEN_A" -H "If-Match: $etag"
      echo "  (limpieza: borrada la transacción de prueba)"
    fi
  done
}
trap limpiar EXIT

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"

echo "1. La API de informes exige el token"
sin_token_en "GET /v1/informes/resumen?mes=$MES" "GET /v1/informes/evolucion?hasta=$MES"
id_token_rechazado_en "/v1/informes/resumen?mes=$MES"

echo "2. Registrar un gasto actualiza el resumen del mes"
pedir alta POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" \
  -d "{\"id\":\"$ID\",\"fecha\":\"$HOY\",\"tipo\":\"GASTO\",\"importeCentimos\":$IMPORTE,\"categoria\":\"OCIO\",\"metodoPago\":\"BIZUM\",\"naturalezaGasto\":\"VARIABLE\",\"etiquetas\":[\"prueba-e2e\"],\"nota\":\"Nota ficticia\"}"
comprobar "POST de la transacción" 201 "$(estado alta)"
esperar_resumen "$MES" ".numTransacciones == 1 and .gastos == $IMPORTE" 60
comprobar "resumen del mes" "$IMPORTE 1 $IMPORTE $IMPORTE" \
  "$(jq -r '"\(.gastos) \(.numTransacciones) \(.porCategoria.OCIO) \(.porMetodoPago.BIZUM)"' "$T/resumen.b")"
pedir evolucion GET "/v1/informes/evolucion?hasta=$MES&meses=2"
comprobar "evolución: el último mes es el actual" "$MES $IMPORTE" \
  "$(jq -r '.meses[-1] | "\(.mes) \(.gastos)"' "$T/evolucion.b")"
comprobar "índice de etiquetas (TAG#)" "TAG#prueba-e2e#$HOY#$ID" "$(claves_de_a TAG#prueba-e2e)"

echo "3. Editar el importe actualiza el resumen; un If-Match antiguo da 412"
pedir editar PUT "/v1/transacciones/$HOY/$ID" -H 'If-Match: "1"' \
  -d "{\"fecha\":\"$HOY\",\"tipo\":\"GASTO\",\"importeCentimos\":$EDITADO,\"categoria\":\"OCIO\",\"metodoPago\":\"BIZUM\",\"naturalezaGasto\":\"VARIABLE\",\"etiquetas\":[\"prueba-e2e\"]}"
comprobar "PUT con la versión actual" 200 "$(estado editar)"
pedir viejo PUT "/v1/transacciones/$HOY/$ID" -H 'If-Match: "1"' \
  -d "{\"fecha\":\"$HOY\",\"tipo\":\"GASTO\",\"importeCentimos\":1,\"categoria\":\"OCIO\",\"metodoPago\":\"BIZUM\",\"naturalezaGasto\":\"VARIABLE\"}"
comprobar "PUT con un If-Match antiguo" 412 "$(estado viejo)"
esperar_resumen "$MES" ".gastos == $EDITADO" 60
comprobar "resumen tras editar" "$EDITADO 1" "$(jq -r '"\(.gastos) \(.numTransacciones)"' "$T/resumen.b")"

echo "4. Mover al mes anterior actualiza los dos resúmenes"
pedir mover PUT "/v1/transacciones/$HOY/$ID" -H 'If-Match: "2"' \
  -d "{\"fecha\":\"$FECHA_ANT\",\"tipo\":\"GASTO\",\"importeCentimos\":$EDITADO,\"categoria\":\"OCIO\",\"metodoPago\":\"BIZUM\",\"naturalezaGasto\":\"VARIABLE\",\"etiquetas\":[\"prueba-e2e\"]}"
comprobar "PUT con otra fecha" 200 "$(estado mover)"
esperar_resumen "$MES" ".numTransacciones == 0" 60
comprobar "el mes actual se queda en cero" "0 0" "$(jq -r '"\(.gastos) \(.numTransacciones)"' "$T/resumen.b")"
esperar_resumen "$MES_ANT" ".gastos == $EDITADO" 60
comprobar "el mes anterior lo recibe" "$EDITADO 1" "$(jq -r '"\(.gastos) \(.numTransacciones)"' "$T/resumen.b")"
cp "$T/resumen.b" "$T/antes-del-reenvio.b"

echo "5. Reenviar a mano el mismo evento no cambia nada"
pedir actual GET "/v1/transacciones/$FECHA_ANT/$ID"
# Sin la transacción (porque un paso anterior falló), el evento saldría sin ella y acabaría en las
# colas de fallidos de los proyectores (pasó el 07/12/2026 con el cupo agotado): no se publica.
if [ "$(estado actual)" != 200 ]; then
  comprobar "la transacción a reenviar existe" 200 "$(estado actual)"
  echo "  (no se reenvía nada)"
  terminar
  exit
fi
# El TransaccionRegistrada de la versión actual, como lo publicaría el publicador (sin nota).
jq -c --arg u "$SUB_A" --arg id "e2e-reenvio-$(nuevo_uuid)" --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  '{version:1, idEvento:$id, ocurridoEn:$t, correlationId:"e2e-reenvio", usuarioId:$u,
    transaccion: ({id,fecha,version,tipo,importeCentimos,moneda,categoria,metodoPago,naturalezaGasto,etiquetas,origen,origenId}
                  | with_entries(select(.value != null)))}' "$T/actual.b" > "$T/detalle.json"
jq -n --arg bus "$BUS" --rawfile d "$T/detalle.json" \
  '[{EventBusName:$bus, Source:"finanzas.transacciones", DetailType:"TransaccionRegistrada", Detail:($d|rtrimstr("\n"))}]' > "$T/entradas.json"
for vez in 1 2; do
  comprobar "put-events (vez $vez)" 0 "$(aws events put-events --entries "file://$T/entradas.json" --profile finanzas --query FailedEntryCount --output text)"
done
sleep 20
pedir resumen GET "/v1/informes/resumen?mes=$MES_ANT"
comprobar "resumen idéntico, también recalculadoEn" "$(jq -cS . "$T/antes-del-reenvio.b")" "$(jq -cS . "$T/resumen.b")"

echo "6. Borrar deja el mes en cero"
pedir borrar DELETE "/v1/transacciones/$FECHA_ANT/$ID" -H 'If-Match: "3"'
comprobar "DELETE" 204 "$(estado borrar)"
esperar_resumen "$MES_ANT" ".numTransacciones == 0" 60
comprobar "el mes anterior vuelve a cero" "0 0" "$(jq -r '"\(.gastos) \(.numTransacciones)"' "$T/resumen.b")"

echo "7. Colas de fallidos vacías"
for cola in $COLAS; do
  url="$(aws sqs get-queue-url --queue-name "$cola" --profile finanzas --query QueueUrl --output text)"
  # Dos valores separados por un tabulador (--output text), sin join: en JMESPath, `` ` ` `` no es
  # un espacio (lo que va entre comillas invertidas se lee como JSON).
  comprobar "$cola (visibles y en vuelo)" "0 0" "$(aws sqs get-queue-attributes --queue-url "$url" --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible --profile finanzas --query '[Attributes.ApproximateNumberOfMessages, Attributes.ApproximateNumberOfMessagesNotVisible]' --output text | tr '\t' ' ')"
done

echo "8. Los ítems de informes no invocan al publicador (métricas del mapeo; tardan unos minutos)"
# Cada evento de transacción hace escribir INFTX#, TAG# y SUMMARY#: los dos primeros los filtra
# el mapeo (FilteredOutEventCount) y no llegan al publicador.
filtrados=0
for _ in $(seq 1 20); do
  filtrados="$(aws cloudwatch get-metric-statistics --namespace AWS/Lambda --metric-name FilteredOutEventCount \
    --dimensions "Name=EventSourceMappingUUID,Value=$MAPEO" --start-time "$INICIO_PRUEBA" --end-time "$(date -u +%s)" \
    --period 60 --statistics Sum --profile finanzas --query 'sum(Datapoints[].Sum)' --output text)"
  [ "${filtrados%.*}" -gt 0 ] 2>/dev/null && break
  sleep 15
done
comprobar "hay registros filtrados (INFTX#, TAG#)" true "$([ "${filtrados%.*}" -gt 0 ] 2>/dev/null && echo true || echo "false ($filtrados)")"

echo "9. Los logs no llevan datos de la persona (importes, etiqueta, sub)"
# Entre comillas en el patrón: un término exacto (el sub lleva guiones, que el patrón de
# CloudWatch leería como exclusiones).
for dato in "$IMPORTE" "$EDITADO" "prueba-e2e" "$SUB_A"; do
  for grupo in finanzas-transacciones-api finanzas-publicador-eventos finanzas-proyector-resumen finanzas-proyector-etiquetas finanzas-informes-api; do
    comprobar "$grupo sin ${dato:0:8}…" 0 "$(aws logs filter-log-events --log-group-name "/aws/lambda/$grupo" --start-time "${INICIO_PRUEBA}000" --filter-pattern "\"$dato\"" --profile finanzas --query 'length(events)' --output text)"
  done
done

terminar
