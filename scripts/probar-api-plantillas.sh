#!/usr/bin/env bash
# Prueba de extremo a extremo de la API de plantillas contra AWS, y del "registro en un toque"
# (etapa 4: la plantilla la lee el cliente y pide la transacción con origen PLANTILLA, ADR 0005).
# Solo datos ficticios, con los usuarios de prueba prueba-a y prueba-b @example.com; borra lo
# que crea. Los registros de idempotencia caducan solos en 24 h.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-api-plantillas.sh
#
# Los IDs están en docs/registro-recursos.md. La identidad de prueba y las utilidades comunes
# están en scripts/lib/pruebas-e2e.sh. Termina con error si falla algo.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

ID="$(nuevo_uuid)"
K1="$(nuevo_uuid)"
K2="$(nuevo_uuid)"
RUTA="/v1/plantillas/$ID"
HOY="$(date +%Y-%m-%d)"
MES="${HOY%-*}"
ID_TX="$(nuevo_uuid)"
RUTA_TX="/v1/transacciones/$HOY/$ID_TX"
# Throttling por ruta (ADR 0019): las escrituras van a 1 por segundo (ráfaga 5). Las altas y
# bajas en bloque van con una pausa para no depender de los reintentos de pedir_con.
PAUSA=1.1

# Borra todas las plantillas de A (solo hay ficticias: es una usuaria de prueba) y la
# transacción registrada desde la plantilla, cada una con su versión actual.
limpiar_datos() {
  local id version etag
  curl -sS "$API/v1/plantillas" -H "Authorization: Bearer $TOKEN_A" -o "$T/restos.b"
  jq -r '.plantillas[]? | "\(.id) \(.version)"' "$T/restos.b" | while read -r id version; do
    curl -sS -o /dev/null -X DELETE "$API/v1/plantillas/$id" -H "Authorization: Bearer $TOKEN_A" -H "If-Match: \"$version\""
    sleep "$PAUSA"
  done
  etag="$(curl -sS -o /dev/null -D - "$API$RUTA_TX" -H "Authorization: Bearer $TOKEN_A" \
    | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
  if [ -n "$etag" ]; then
    curl -sS -o /dev/null -X DELETE "$API$RUTA_TX" -H "Authorization: Bearer $TOKEN_A" -H "If-Match: $etag"
    echo "  (limpieza: borrada la transacción de prueba)"
  fi
}
trap limpiar EXIT

plantilla() { # $1 id, $2 nombre, $3 orden
  printf '{"id":"%s","nombre":"%s","tipo":"GASTO","importeCentimos":150,"categoria":"RESTAURANTES","metodoPago":"TARJETA","naturalezaGasto":"VARIABLE","etiquetas":["#Prueba E2E"],"orden":%s}' "$1" "$2" "$3"
}
sin_id() { plantilla "$@" | jq -c 'del(.id)'; }

obtener_tokens

echo "1. Crear"
pedir alta POST /v1/plantillas -H "Idempotency-Key: $K1" -d "$(plantilla "$ID" "  Café ficticio  " 0)"
comprobar "POST nuevo" 201 "$(estado alta)"
comprobar "ETag" '"1"' "$(cabecera alta etag)"
comprobar "Location" "$RUTA" "$(cabecera alta location)"
comprobar "nombre y etiqueta normalizados" 'Café ficticio ["prueba-e2e"]' "$(jq -r '"\(.nombre) \(.etiquetas | tojson)"' "$T/alta.b")"

echo "2. Idempotencia"
pedir repe POST /v1/plantillas -H "Idempotency-Key: $K1" -d "$(plantilla "$ID" "  Café ficticio  " 0)"
comprobar "misma clave y cuerpo" 201 "$(estado repe)"
comprobar "misma respuesta" "$(jq -cS . "$T/alta.b")" "$(jq -cS . "$T/repe.b")"
pedir lista1 GET /v1/plantillas
comprobar "no duplica" 1 "$(jq '.plantillas | length' "$T/lista1.b")"
pedir otro POST /v1/plantillas -H "Idempotency-Key: $K1" -d "$(plantilla "$ID" "Otro nombre" 0)"
comprobar "misma clave, otro cuerpo" 422 "$(estado otro)"
pedir conflicto POST /v1/plantillas -H "Idempotency-Key: $K2" -d "$(plantilla "$ID" "Otro nombre" 0)"
comprobar "mismo id, otra clave" 409 "$(estado conflicto)"

echo "3. Aislamiento: la usuaria B no alcanza la plantilla de A"
pedir_con "$TOKEN_B" b_get GET "$RUTA"
comprobar "B no la obtiene" 404 "$(estado b_get)"
pedir_con "$TOKEN_B" b_put PUT "$RUTA" -H 'If-Match: "1"' -d "$(sin_id "$ID" Robada 0)"
comprobar "B no la edita" 404 "$(estado b_put)"
pedir_con "$TOKEN_B" b_del DELETE "$RUTA" -H 'If-Match: "1"'
comprobar "B no la borra" 404 "$(estado b_del)"
pedir_con "$TOKEN_B" b_lista GET /v1/plantillas
comprobar "B no la ve en su listado" "200 0" "$(estado b_lista) $(jq '.plantillas | length' "$T/b_lista.b")"

echo "4. Editar (bloqueo optimista)"
pedir ed1 PUT "$RUTA" -H 'If-Match: "1"' -d "$(sin_id "$ID" "Café ficticio" 3)"
comprobar "PUT con If-Match actual" '200 "2" 3' "$(estado ed1) $(cabecera ed1 etag) $(jq .orden "$T/ed1.b")"
pedir viejo PUT "$RUTA" -H 'If-Match: "1"' -d "$(sin_id "$ID" "Café ficticio" 9)"
comprobar "PUT con If-Match viejo" 412 "$(estado viejo)"
pedir sinif PUT "$RUTA" -d "$(sin_id "$ID" "Café ficticio" 9)"
comprobar "PUT sin If-Match" 428 "$(estado sinif)"
pedir tras GET "$RUTA"
comprobar "GET con ETag; el 412 no cambió nada" '200 "2" 3' "$(estado tras) $(cabecera tras etag) $(jq .orden "$T/tras.b")"

echo "5. Registrar desde la plantilla, con un doble toque (criterio de \"terminado\")"
# Lo que hará la web: con los datos de la plantilla, un id y una Idempotency-Key preparados
# para el botón. Un doble toque manda dos veces la misma petición, aquí a la vez.
KT="$(nuevo_uuid)"
jq -c --arg id "$ID_TX" --arg fecha "$HOY" '{id: $id, fecha: $fecha, tipo, importeCentimos, categoria, metodoPago, naturalezaGasto, etiquetas, origen: "PLANTILLA", origenId: .id}' "$T/tras.b" > "$T/tx.json"
pedir toque1 POST /v1/transacciones -H "Idempotency-Key: $KT" -d @"$T/tx.json" &
pedir toque2 POST /v1/transacciones -H "Idempotency-Key: $KT" -d @"$T/tx.json" &
wait
# El segundo puede llegar con el primero aún en curso (409 peticion-en-curso) o después (201
# con la misma respuesta). Lo que importa: ninguno crea una segunda transacción.
# (En una función y no dentro de $(...): el bash de macOS, 3.2, confunde el ")" de un case
# con el cierre de la sustitución.)
estados_de_dos_toques() {
  local estados
  estados="$(estado toque1) $(estado toque2)"
  case "$estados" in
    "201 201" | "201 409" | "409 201") echo "sin segundo 201 distinto" ;;
    *) echo "$estados" ;;
  esac
}
comprobar "dos toques a la vez: estados (201 y 201, o 201 y 409)" "sin segundo 201 distinto" "$(estados_de_dos_toques)"
comprobar "dos toques a la vez: ninguno crea otra" "$ID_TX" "$(jq -r '.id // empty' "$T/toque1.b" "$T/toque2.b" | sort -u | tr '\n' ' ' | xargs)"
pedir toque3 POST /v1/transacciones -H "Idempotency-Key: $KT" -d @"$T/tx.json"
comprobar "un tercer toque tardío: misma respuesta" '201 PLANTILLA' "$(estado toque3) $(jq -r .origen "$T/toque3.b")"
comprobar "con el id de la plantilla" "$ID" "$(jq -r .origenId "$T/toque3.b")"
pedir mes GET "/v1/transacciones?mes=$MES"
comprobar "una sola transacción de la plantilla en el mes" 1 "$(jq --arg p "$ID" '[.transacciones[] | select(.origenId == $p)] | length' "$T/mes.b")"

echo "6. Errores de validación"
pedir invalido POST /v1/plantillas -H "Idempotency-Key: $(nuevo_uuid)" -d "$(plantilla "$(nuevo_uuid)" "" -1)"
comprobar "validación (400, problem+json)" "400 application/problem+json" "$(estado invalido) $(cabecera invalido content-type)"
comprobar "campos con error" '["nombre","orden"]' "$(jq -c '[.errores[].campo]' "$T/invalido.b")"

echo "7. Autenticación (ADR 0011)"
sin_token_en "GET /v1/plantillas" "POST /v1/plantillas" "GET $RUTA" "PUT $RUTA" "DELETE $RUTA"
id_token_rechazado_en /v1/plantillas

echo "8. Como mucho 30 por persona (ADR 0012)"
for n in $(seq 2 30); do
  pedir lleno POST /v1/plantillas -H "Idempotency-Key: $(nuevo_uuid)" -d "$(plantilla "$(nuevo_uuid)" "Relleno $n" 10)"
  [ "$(estado lleno)" = 201 ] || echo "  (aviso: la plantilla $n dio $(estado lleno))"
  sleep "$PAUSA"
done
pedir lista30 GET /v1/plantillas
comprobar "30 plantillas" 30 "$(jq '.plantillas | length' "$T/lista30.b")"
comprobar "la primera, por orden" "Café ficticio" "$(jq -r '.plantillas[0].nombre' "$T/lista30.b")"
K31="$(nuevo_uuid)"
ID31="$(nuevo_uuid)"
pedir la31 POST /v1/plantillas -H "Idempotency-Key: $K31" -d "$(plantilla "$ID31" "La 31" 10)"
comprobar "la número 31" "409 urn:finanzas:problema:limite-alcanzado" "$(estado la31) $(jq -r .type "$T/la31.b")"

echo "9. Eliminar"
pedir delviejo DELETE "$RUTA" -H 'If-Match: "1"'
comprobar "DELETE con If-Match viejo" 412 "$(estado delviejo)"
pedir del DELETE "$RUTA" -H 'If-Match: "2"'
comprobar "DELETE con If-Match actual" 204 "$(estado del)"
pedir deldos DELETE "$RUTA" -H 'If-Match: "2"'
comprobar "DELETE otra vez" 404 "$(estado deldos)"
# El error del límite no se guardó en la idempotencia: con una menos, la misma clave crea.
pedir reintento31 POST /v1/plantillas -H "Idempotency-Key: $K31" -d "$(plantilla "$ID31" "La 31" 10)"
comprobar "tras borrar una, la misma clave de la 31 crea" 201 "$(estado reintento31)"
pedir txsigue GET "$RUTA_TX"
comprobar "borrar la plantilla no toca la transacción" 200 "$(estado txsigue)"

terminar
