#!/usr/bin/env bash
# Prueba de extremo a extremo de los tickets con IA contra AWS (etapa 8, ADR 0024 y 0025).
# Criterios de "terminado" (docs/etapas.md y Definition of Done de CLAUDE.md):
#   - las 4 rutas exigen el token (401 de API Gateway) y el ID token lo rechaza la Lambda;
#   - una foto de un ticket inventado se sube con la presigned POST, Bedrock la lee y el ticket
#     queda PENDIENTE con la fecha y el total bien interpretados (día/mes; coma decimal);
#   - repetir la petición con la misma Idempotency-Key da la misma respuesta sin gastar cupo;
#   - S3 rechaza una foto de más de 2 MB;
#   - B no ve ni puede borrar los tickets de A;
#   - descartar con un If-Match antiguo da 412 y no borra nada;
#   - confirmar (POST /v1/transacciones con origen TICKET y el id del ticket) deja el ticket
#     CONFIRMADO por evento, y confirmarlo otra vez desde "otro dispositivo" da 409;
#   - descartar borra el ticket y su foto;
#   - la undécima foto del día da 429 cupo-agotado con Retry-After;
#   - la cola de fallidos queda vacía y los logs no llevan ni el sub ni lo leído del ticket.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-tickets.sh
#
# Solo funciona en macOS: genera la foto del ticket inventado con cupsfilter y sips. Hace UNA
# llamada real a Bedrock (menos de una décima de céntimo). Solo datos ficticios de prueba-a y
# prueba-b: al terminar borra la partición de A, su carpeta del bucket y el cupo de fotos de B.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

TABLA="finanzas-datos"
BUCKET="finanzas-tickets-340cec2e"
COLA_FALLIDOS="https://sqs.eu-south-2.amazonaws.com/211107604348/finanzas-tickets-fallidos"
HOY_UTC="$(date -u +%Y-%m-%d)"
# La fecha impresa en el ticket: hace dos días, como en un ticket español (día/mes/año).
FECHA_ISO="$(date -v-2d +%Y-%m-%d)"
FECHA_IMPRESA="$(date -v-2d +%d/%m/%Y)"
SUB_A=""
SUB_B=""

for herramienta in cupsfilter sips; do
  command -v "$herramienta" >/dev/null || { echo "Falta $herramienta (esta prueba solo funciona en macOS)." >&2; exit 1; }
done

limpiar_datos() {
  [ -n "$SUB_A" ] && aws s3 rm "s3://$BUCKET/$SUB_A/" --recursive --quiet --profile finanzas
  [ -n "$SUB_B" ] && reiniciar_cupo_de_fotos "$SUB_B"
  [ -n "$SUB_A" ] && vaciar_particion "$SUB_A"
}
trap limpiar EXIT

reiniciar_cupo_de_fotos() { # <sub>: el contador de hoy (RECEIPTQUOTA#), como reiniciar_cupo
  aws dynamodb delete-item --table-name "$TABLA" --profile finanzas \
    --key "$(jq -n --arg pk "USER#$1" --arg sk "RECEIPTQUOTA#$HOY_UTC" '{PK:{S:$pk},SK:{S:$sk}}')"
}

fotos_de_hoy() { # <sub> → el contador del cupo (0 si no existe)
  aws dynamodb get-item --table-name "$TABLA" --consistent-read --profile finanzas \
    --key "$(jq -n --arg pk "USER#$1" --arg sk "RECEIPTQUOTA#$HOY_UTC" '{PK:{S:$pk},SK:{S:$sk}}')" \
    --query 'Item.fotos.N' --output text | sed 's/None/0/'
}

# pedir_url <nombre> <id> <clave>: POST /v1/tickets/url-subida de la usuaria A.
pedir_url() {
  pedir "$1" POST /v1/tickets/url-subida -H "Idempotency-Key: $3" -d "{\"id\":\"$2\"}"
}

# subir <nombre de la respuesta con la URL> <archivo> → el código HTTP de S3.
subir() {
  local url campos=() par
  url="$(jq -r .url "$T/$1.b")"
  while IFS= read -r par; do campos+=(--form-string "$par"); done < <(jq -r '.campos | to_entries[] | "\(.key)=\(.value)"' "$T/$1.b")
  curl -sS -o "$T/s3.b" -w '%{http_code}' -X POST "$url" "${campos[@]}" -F "file=@$2;type=image/jpeg"
}

# esperar_estado <id> <estado> <segundos>: consulta el ticket hasta que tenga ese estado.
esperar_estado() {
  local pasado=0 actual
  while :; do
    pedir ticket GET "/v1/tickets/$1"
    actual="$(jq -r .estado "$T/ticket.b")"
    [ "$actual" = "$2" ] && { echo "        ($2 en ${pasado}s)"; return 0; }
    [ "$actual" = "FALLIDO" ] && [ "$2" != "FALLIDO" ] && { echo "  FALLO: el ticket ha quedado FALLIDO"; fallos=$((fallos+1)); return 1; }
    [ "$pasado" -ge "$3" ] && { echo "  FALLO: el ticket sigue en $actual tras ${pasado}s"; fallos=$((fallos+1)); return 1; }
    sleep 2; pasado=$((pasado + 2))
  done
}

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"
SUB_B="$(reclamos "$TOKEN_B" | jq -r .sub)"
reiniciar_cupo_de_fotos "$SUB_A"
reiniciar_cupo_de_fotos "$SUB_B"
INICIO_MS="$(( $(date +%s) * 1000 ))"

echo "1. Las rutas exigen el token"
sin_token_en "POST /v1/tickets/url-subida" "GET /v1/tickets" "GET /v1/tickets/$(nuevo_uuid)" "DELETE /v1/tickets/$(nuevo_uuid)"
id_token_rechazado_en /v1/tickets

echo "2. La foto de un ticket inventado (sin datos de nadie)"
cat > "$T/ticket.txt" <<EOF
        SUPERMERCADO EJEMPLO S.L.
        C/ Inventada 1, 08000 Ciudad
        NIF B00000000

  Fecha: $FECHA_IMPRESA        Hora: 18:42
  ------------------------------------
  LECHE ENTERA 1L        2 x 0,95  1,90
  PAN BARRA                        1,20
  MANZANAS GOLDEN KG               2,35
  ACEITE OLIVA 1L                  8,49
  YOGUR NATURAL PACK 4             1,85
  ------------------------------------
  TOTAL                    EUR    15,79
  Tarjeta  **** **** **** 0000    15,79

        Gracias por su visita
EOF
cupsfilter "$T/ticket.txt" > "$T/ticket.pdf" 2>/dev/null
sips -s format jpeg -s formatOptions 80 -Z 1600 "$T/ticket.pdf" --out "$T/ticket.jpg" >/dev/null
comprobar "foto generada, menos de 2 MB" true "$( [ -s "$T/ticket.jpg" ] && [ "$(stat -f %z "$T/ticket.jpg")" -lt 2097152 ] && echo true || echo false)"

echo "3. Pedir la URL y repetir con la misma Idempotency-Key"
ID_TICKET="$(nuevo_uuid)"
CLAVE="$(nuevo_uuid)"
pedir_url url "$ID_TICKET" "$CLAVE"
comprobar "POST url-subida" 201 "$(estado url)"
comprobar "la clave de la foto es la de A y el tipo, JPEG" "$SUB_A/$ID_TICKET.jpg image/jpeg 2097152" \
  "$(jq -r '"\(.campos.key) \(.campos["Content-Type"]) \(.tamanoMaximoBytes)"' "$T/url.b")"
pedir_url url_otra_vez "$ID_TICKET" "$CLAVE"
comprobar "misma clave: misma respuesta" "201 true" "$(estado url_otra_vez) $(jq -n --slurpfile a "$T/url.b" --slurpfile b "$T/url_otra_vez.b" '$a == $b')"
comprobar "y no gasta otra foto del cupo" 1 "$(fotos_de_hoy "$SUB_A")"
pedir_url mismo_id "$ID_TICKET" "$(nuevo_uuid)"
comprobar "mismo id con otra clave" "409 urn:finanzas:problema:conflicto" "$(estado mismo_id) $(jq -r .type "$T/mismo_id.b")"

echo "4. Subir la foto y que Bedrock la lea"
comprobar "subida a S3" 204 "$(subir url "$T/ticket.jpg")"
esperar_estado "$ID_TICKET" PENDIENTE 60
comprobar "ETag tras la lectura" '"2"' "$(cabecera ticket etag)"
comprobar "fecha (día/mes) e importe (coma decimal)" "$FECHA_ISO 1579" \
  "$(jq -r '"\(.datosExtraidos.fecha) \(.datosExtraidos.importeCentimos)"' "$T/ticket.b")"
comprobar "categoría y método" "ALIMENTACION TARJETA" "$(jq -r '"\(.datosExtraidos.categoria) \(.datosExtraidos.metodoPago)"' "$T/ticket.b")"
comprobar "comercio leído" true "$(jq -r '.datosExtraidos.comercio | test("EJEMPLO"; "i")' "$T/ticket.b")"
pedir lista GET /v1/tickets
comprobar "aparece en la lista de A" true "$(jq --arg id "$ID_TICKET" '[.tickets[].id] | index($id) != null' "$T/lista.b")"

echo "5. S3 rechaza una foto de más de 2 MB"
ID_GRANDE="$(nuevo_uuid)"
pedir_url url_grande "$ID_GRANDE" "$(nuevo_uuid)"
head -c 2200000 /dev/urandom > "$T/grande.jpg"
comprobar "subida de 2,2 MB" 400 "$(subir url_grande "$T/grande.jpg")"
comprobar "motivo de S3" EntityTooLarge "$(sed -n 's:.*<Code>\(.*\)</Code>.*:\1:p' "$T/s3.b")"

echo "6. B no ve ni borra los tickets de A"
pedir_con "$TOKEN_B" b_get GET "/v1/tickets/$ID_TICKET"
comprobar "GET de B" 404 "$(estado b_get)"
pedir_con "$TOKEN_B" b_delete DELETE "/v1/tickets/$ID_TICKET" -H 'If-Match: "2"'
comprobar "DELETE de B" 404 "$(estado b_delete)"
pedir_con "$TOKEN_B" b_lista GET /v1/tickets
comprobar "la lista de B no lo tiene" false "$(jq --arg id "$ID_TICKET" '[.tickets[].id] | index($id) != null' "$T/b_lista.b")"

echo "7. Descartar con un If-Match antiguo"
pedir antiguo DELETE "/v1/tickets/$ID_TICKET" -H 'If-Match: "1"'
comprobar "If-Match antiguo" "412 urn:finanzas:problema:version-distinta" "$(estado antiguo) $(jq -r .type "$T/antiguo.b")"
pedir sin_if_match DELETE "/v1/tickets/$ID_TICKET"
comprobar "sin If-Match" 428 "$(estado sin_if_match)"
pedir sigue GET "/v1/tickets/$ID_TICKET"
comprobar "el ticket sigue ahí" 200 "$(estado sigue)"

echo "8. Confirmar: la transacción lleva el id del ticket y el ticket queda CONFIRMADO"
jq -c --arg id "$ID_TICKET" '{id:$id, fecha:.datosExtraidos.fecha, tipo:"GASTO", importeCentimos:.datosExtraidos.importeCentimos,
  categoria:.datosExtraidos.categoria, metodoPago:.datosExtraidos.metodoPago, naturalezaGasto:"VARIABLE",
  etiquetas:[], nota:.datosExtraidos.comercio, origen:"TICKET", origenId:$id}' "$T/ticket.b" > "$T/confirmar.json"
pedir confirmar POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" --data @"$T/confirmar.json"
comprobar "POST /v1/transacciones con origen TICKET" "201 TICKET $ID_TICKET" \
  "$(estado confirmar) $(jq -r '"\(.origen) \(.origenId)"' "$T/confirmar.b")"
esperar_estado "$ID_TICKET" CONFIRMADO 30
pedir lista GET /v1/tickets
comprobar "ya no está en la lista de abiertos" false "$(jq --arg id "$ID_TICKET" '[.tickets[].id] | index($id) != null' "$T/lista.b")"
pedir confirmar_otra POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" --data @"$T/confirmar.json"
comprobar "confirmar otra vez desde otro dispositivo" "409 urn:finanzas:problema:conflicto" "$(estado confirmar_otra) $(jq -r .type "$T/confirmar_otra.b")"
# Revisión de arquitectura del cierre, B1: con la fecha corregida en el otro dispositivo (otra SK),
# la guarda TXID# también lo para. Sin ella, habría dos transacciones con el mismo id.
pedir confirmar_otra_fecha POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" --data "$(jq -c --arg f "$HOY_UTC" '.fecha = $f' "$T/confirmar.json")"
comprobar "confirmar otra vez con otra fecha" "409 urn:finanzas:problema:conflicto" "$(estado confirmar_otra_fecha) $(jq -r .type "$T/confirmar_otra_fecha.b")"
pedir_url url_tx "$(nuevo_uuid)" "$(nuevo_uuid)" # (gasta otra foto: el paso 10 lo cuenta)
comprobar "un ticket con un id que no es el suyo no se puede confirmar" 400 "$( \
  pedir mal_id POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" \
    --data "$(jq -c --arg o "$(jq -r .id "$T/url_tx.b")" '.origenId = $o' "$T/confirmar.json")"; estado mal_id)"

echo "9. Descartar borra el ticket y su foto"
pedir descartar DELETE "/v1/tickets/$ID_GRANDE" -H 'If-Match: "1"'
comprobar "DELETE del ticket sin foto" 204 "$(estado descartar)"
pedir descartado GET "/v1/tickets/$ID_GRANDE"
comprobar "ya no existe" 404 "$(estado descartado)"
ID_FOTO="$(jq -r .id "$T/url_tx.b")"
comprobar "subida de su foto" 204 "$(subir url_tx "$T/ticket.jpg")"
esperar_estado "$ID_FOTO" PENDIENTE 60
pedir descartar_foto DELETE "/v1/tickets/$ID_FOTO" -H 'If-Match: "2"'
comprobar "DELETE de un ticket leído" 204 "$(estado descartar_foto)"
comprobar "y su foto se ha borrado" 0 "$(aws s3api list-objects-v2 --bucket "$BUCKET" --prefix "$SUB_A/$ID_FOTO" --profile finanzas --query 'length(Contents || `[]`)' --output text)"

echo "10. La undécima foto del día"
comprobar "fotos gastadas hasta aquí" 3 "$(fotos_de_hoy "$SUB_A")"
aws dynamodb update-item --table-name "$TABLA" --profile finanzas \
  --key "$(jq -n --arg pk "USER#$SUB_A" --arg sk "RECEIPTQUOTA#$HOY_UTC" '{PK:{S:$pk},SK:{S:$sk}}')" \
  --update-expression "SET fotos = :diez" --expression-attribute-values '{":diez":{"N":"10"}}'
ID_ONCE="$(nuevo_uuid)"
pedir_url once "$ID_ONCE" "$(nuevo_uuid)"
comprobar "POST url-subida" "429 urn:finanzas:problema:cupo-agotado" "$(estado once) $(jq -r .type "$T/once.b")"
comprobar "con Retry-After" true "$(r="$(cabecera once retry-after)"; [ -n "$r" ] && [ "$r" -ge 1 ] && [ "$r" -le 86400 ] && echo true || echo false)"
pedir no_creado GET "/v1/tickets/$ID_ONCE"
comprobar "y no se crea el ticket" 404 "$(estado no_creado)"

echo "11. Sin fallidos y sin datos personales en los logs"
sleep 10
comprobar "cola finanzas-tickets-fallidos" "0 0" \
  "$(aws sqs get-queue-attributes --queue-url "$COLA_FALLIDOS" --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible --profile finanzas --query 'Attributes.[ApproximateNumberOfMessages,ApproximateNumberOfMessagesNotVisible]' --output text | tr '\t' ' ')"
for grupo in finanzas-tickets-api finanzas-procesador-tickets finanzas-tickets-eventos; do
  # El sub de A, el total leído y el comercio no deben aparecer en ninguna línea de log.
  apariciones="$(aws logs filter-log-events --log-group-name "/aws/lambda/$grupo" --start-time "$INICIO_MS" --profile finanzas \
    --query 'events[].message' --output text | grep -c -e "$SUB_A" -e '15,79' -e 'SUPERMERCADO' || true)"
  comprobar "logs de $grupo sin sub, total ni comercio" 0 "$apariciones"
done
errores_lambda="$(aws logs filter-log-events --log-group-name /aws/lambda/finanzas-procesador-tickets --start-time "$INICIO_MS" \
  --filter-pattern '"ERROR"' --profile finanzas --query 'events[].message' --output text | grep -c . || true)"
comprobar "el procesador no ha registrado errores" 0 "$errores_lambda"

terminar
