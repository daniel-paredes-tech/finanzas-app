#!/usr/bin/env bash
# Prueba de extremo a extremo de la API de transacciones contra AWS (criterio de "terminado"
# de las etapas 2 y 3, CLAUDE.md sección 6). Solo datos ficticios, con los dos usuarios de
# prueba del User Pool (prueba-a y prueba-b @example.com), y deja la tabla como estaba (borra
# lo que crea). Los registros de idempotencia caducan solos en 24 h.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-api-transacciones.sh
#
# Los IDs están en docs/registro-recursos.md. Necesita curl, jq, uuidgen, openssl y la AWS CLI
# con una sesión vigente (aws login --profile finanzas). Termina con error si falla algo.
# La identidad de prueba y las utilidades comunes están en scripts/lib/pruebas-e2e.sh.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

ID="$(nuevo_uuid)"
K1="$(nuevo_uuid)"
K2="$(nuevo_uuid)"
RUTA="/v1/transacciones/2026-12-03/$ID"
RUTA_NUEVA="/v1/transacciones/2026-11-28/$ID"

# Borra la transacción ficticia, esté en la ruta vieja o en la nueva, con su ETag actual.
limpiar_datos() {
  local ruta etag
  for ruta in "$RUTA" "$RUTA_NUEVA"; do
    etag="$(curl -sS -o /dev/null -D - "$API$ruta" -H "Authorization: Bearer $TOKEN_A" \
      | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
    if [ -n "$etag" ]; then
      curl -sS -o /dev/null -X DELETE "$API$ruta" -H "Authorization: Bearer $TOKEN_A" -H "If-Match: $etag"
      echo "  (limpieza: borrada la transacción de prueba de $ruta)"
    fi
  done
}
trap limpiar EXIT

cuerpo() { # $1 importe, $2 método, $3 fecha
  printf '{"id":"%s","fecha":"%s","tipo":"GASTO","importeCentimos":%s,"categoria":"RESTAURANTES","metodoPago":"%s","naturalezaGasto":"VARIABLE","etiquetas":["#Prueba E2E"],"nota":"Dato ficticio"}' "$ID" "$3" "$1" "$2"
}
sin_id() { cuerpo "$@" | jq -c 'del(.id)'; }

obtener_tokens

echo "1. Registrar"
pedir alta POST /v1/transacciones -H "Idempotency-Key: $K1" -d "$(cuerpo 1250 TARJETA 2026-12-03)"
comprobar "POST nuevo" 201 "$(estado alta)"
comprobar "ETag" '"1"' "$(cabecera alta etag)"
comprobar "Location" "$RUTA" "$(cabecera alta location)"
comprobar "etiqueta normalizada" '["prueba-e2e"]' "$(jq -c .etiquetas "$T/alta.b")"
comprobar "origen MANUAL sin origenId" 'MANUAL null' "$(jq -r '"\(.origen) \(.origenId)"' "$T/alta.b")"

echo "2. Idempotencia"
pedir repe POST /v1/transacciones -H "Idempotency-Key: $K1" -d "$(cuerpo 1250 TARJETA 2026-12-03)"
comprobar "misma clave y cuerpo" 201 "$(estado repe)"
comprobar "misma respuesta" "$(jq -cS . "$T/alta.b")" "$(jq -cS . "$T/repe.b")"
pedir lista1 GET "/v1/transacciones?mes=2026-12"
comprobar "no duplica (transacciones del mes)" 1 "$(jq '.transacciones | length' "$T/lista1.b")"
comprobar "listado sin truncar" false "$(jq '.truncado' "$T/lista1.b")"
pedir otro POST /v1/transacciones -H "Idempotency-Key: $K1" -d "$(cuerpo 9999 TARJETA 2026-12-03)"
comprobar "misma clave, otro cuerpo" 422 "$(estado otro)"
# Otro contenido (importe): idéntico y en el mismo segundo sería un reintento (ADR 0009).
pedir conflicto POST /v1/transacciones -H "Idempotency-Key: $K2" -d "$(cuerpo 1300 TARJETA 2026-12-03)"
comprobar "mismo id, otra clave" 409 "$(estado conflicto)"

echo "3. Aislamiento: la usuaria B no alcanza la transacción de A"
pedir_con "$TOKEN_B" b_get GET "$RUTA"
comprobar "B no la obtiene" 404 "$(estado b_get)"
pedir_con "$TOKEN_B" b_put PUT "$RUTA" -H 'If-Match: "1"' -d "$(sin_id 1 EFECTIVO 2026-12-03)"
comprobar "B no la edita" 404 "$(estado b_put)"
pedir_con "$TOKEN_B" b_del DELETE "$RUTA" -H 'If-Match: "1"'
comprobar "B no la borra" 404 "$(estado b_del)"
pedir_con "$TOKEN_B" b_lista GET "/v1/transacciones?mes=2026-12"
comprobar "B no la ve en su listado" "200 0" "$(estado b_lista) $(jq '.transacciones | length' "$T/b_lista.b")"
pedir intacta GET "$RUTA"
comprobar "la de A sigue intacta" '200 "1" TARJETA' "$(estado intacta) $(cabecera intacta etag) $(jq -r .metodoPago "$T/intacta.b")"

echo "4. Obtener y editar (bloqueo optimista)"
pedir uno GET "$RUTA"
comprobar "GET con ETag" '200 "1"' "$(estado uno) $(cabecera uno etag)"
pedir ed1 PUT "$RUTA" -H 'If-Match: "1"' -d "$(sin_id 1250 BIZUM 2026-12-03)"
comprobar "PUT con If-Match actual" '200 "2"' "$(estado ed1) $(cabecera ed1 etag)"
pedir viejo PUT "$RUTA" -H 'If-Match: "1"' -d "$(sin_id 1250 EFECTIVO 2026-12-03)"
comprobar "PUT con If-Match viejo" 412 "$(estado viejo)"
pedir sinif PUT "$RUTA" -d "$(sin_id 1250 EFECTIVO 2026-12-03)"
comprobar "PUT sin If-Match" 428 "$(estado sinif)"
pedir comodin PUT "$RUTA" -H 'If-Match: *' -d "$(sin_id 1250 EFECTIVO 2026-12-03)"
comprobar "PUT con If-Match *" 400 "$(estado comodin)"
pedir tras GET "$RUTA"
comprobar "el 412 no cambió nada" BIZUM "$(jq -r .metodoPago "$T/tras.b")"

echo "5. Cambiar la fecha (mover, ADR 0002)"
pedir mover PUT "$RUTA" -H 'If-Match: "2"' -d "$(sin_id 1250 BIZUM 2026-11-28)"
comprobar "PUT con fecha nueva" '200 "3"' "$(estado mover) $(cabecera mover etag)"
comprobar "Location nueva" "$RUTA_NUEVA" "$(cabecera mover location)"
pedir vieja GET "$RUTA"
comprobar "la ruta vieja ya no existe" 404 "$(estado vieja)"
pedir dic GET "/v1/transacciones?mes=2026-12"
comprobar "fuera del listado de diciembre" 0 "$(jq '.transacciones | length' "$T/dic.b")"
pedir nov GET "/v1/transacciones?mes=2026-11"
comprobar "en el de noviembre, el mismo id" "$ID" "$(jq -r '.transacciones[0].id' "$T/nov.b")"

echo "6. Errores de validación"
pedir invalido POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" -d "$(cuerpo 0 CHEQUE 2026-12-03 | jq -c --arg i "$(nuevo_uuid)" '.id=$i')"
comprobar "validación (400, problem+json)" "400 application/problem+json" "$(estado invalido) $(cabecera invalido content-type)"
comprobar "campos con error" '["importeCentimos","metodoPago"]' "$(jq -c '[.errores[].campo]' "$T/invalido.b")"
# ADR 0005: los orígenes del sistema no se piden por la API.
pedir sistema POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" -d "$(cuerpo 1250 TARJETA 2026-12-03 | jq -c --arg i "$(nuevo_uuid)" '.id=$i | .origen="RECURRENTE" | .origenId="abc"')"
comprobar "origen RECURRENTE por la API" '400 ["origen"]' "$(estado sistema) $(jq -c '[.errores[].campo]' "$T/sistema.b")"

echo "7. Autenticación (ADR 0011)"
sin_token_en "GET /v1/transacciones?mes=2026-12" "POST /v1/transacciones" "GET $RUTA" "PUT $RUTA" "DELETE $RUTA"
pedir_con "" cabecera_vieja GET "/v1/transacciones?mes=2026-12" -H "x-usuario-prueba: $(nuevo_uuid)"
comprobar "solo x-usuario-prueba (API Gateway)" "401 Unauthorized" "$(estado cabecera_vieja) $(jq -r .message "$T/cabecera_vieja.b")"
# El token de A con la firma cambiada en su primer carácter: la firma ya no corresponde.
FIRMA="${TOKEN_A##*.}"
OTRO=A; [ "${FIRMA:0:1}" = A ] && OTRO=B
pedir_con "${TOKEN_A%.*}.${OTRO}${FIRMA:1}" manipulado GET "/v1/transacciones?mes=2026-12"
comprobar "firma manipulada (API Gateway)" "401 Unauthorized" "$(estado manipulado) $(jq -r .message "$T/manipulado.b")"
id_token_rechazado_en "/v1/transacciones?mes=2026-12"

echo "8. CORS (preflight del navegador)"
# El origen de la web (CloudFront): localhost solo está permitido mientras se desarrolla (scripts/cors-desarrollo.sh).
# Por defecto, la web de producción; otro entorno (la réplica, una cuenta nueva) lo indica con WEB_ORIGEN.
ORIGEN="${WEB_ORIGEN:-https://d2p2v3xreq3qqe.cloudfront.net}"
curl -sS -o /dev/null -D "$T/cors.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: $ORIGEN" -H "Access-Control-Request-Method: PUT" -H "Access-Control-Request-Headers: authorization,if-match,content-type"
comprobar "origen permitido" "$ORIGEN" "$(cabecera cors access-control-allow-origin)"
comprobar "authorization permitida" "authorization,content-type,idempotency-key,if-match,if-none-match" "$(cabecera cors access-control-allow-headers)"
curl -sS -o /dev/null -D "$T/cors_vieja.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: $ORIGEN" -H "Access-Control-Request-Method: GET" -H "Access-Control-Request-Headers: x-usuario-prueba"
comprobar "x-usuario-prueba ya no permitida" "" "$(cabecera cors_vieja access-control-allow-headers)"
curl -sS -o /dev/null -D "$T/cors2.h" "$API/v1/transacciones?mes=2026-12" -H "Origin: $ORIGEN" -H "Authorization: Bearer $TOKEN_A"
comprobar "cabeceras expuestas" "etag,location" "$(cabecera cors2 access-control-expose-headers)"
curl -sS -o /dev/null -D "$T/cors3.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: https://otra-web.example" -H "Access-Control-Request-Method: POST"
comprobar "otro origen no recibe permiso" "" "$(cabecera cors3 access-control-allow-origin)"
# El origen de la web desplegada (ADR 0014), si se indica: WEB_ORIGEN=https://<dominio>.cloudfront.net
if [ -n "${WEB_ORIGEN:-}" ]; then
  curl -sS -o /dev/null -D "$T/cors_web.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: $WEB_ORIGEN" -H "Access-Control-Request-Method: POST" -H "Access-Control-Request-Headers: authorization,idempotency-key,content-type"
  comprobar "la web en CloudFront tiene permiso" "$WEB_ORIGEN" "$(cabecera cors_web access-control-allow-origin)"
fi

echo "9. Eliminar (y limpiar)"
pedir delviejo DELETE "$RUTA_NUEVA" -H 'If-Match: "2"'
comprobar "DELETE con If-Match viejo" 412 "$(estado delviejo)"
pedir del DELETE "$RUTA_NUEVA" -H 'If-Match: "3"'
comprobar "DELETE con If-Match actual" 204 "$(estado del)"
pedir deldos DELETE "$RUTA_NUEVA" -H 'If-Match: "3"'
comprobar "DELETE otra vez" 404 "$(estado deldos)"

terminar
