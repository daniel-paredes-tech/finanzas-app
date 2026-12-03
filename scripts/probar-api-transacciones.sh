#!/usr/bin/env bash
# Prueba de extremo a extremo de la API de transacciones contra AWS (criterio de "terminado"
# de la etapa 2, CLAUDE.md sección 6). Solo datos ficticios, con un usuario nuevo en cada
# ejecución, y deja la tabla como estaba (borra lo que crea). Los registros de idempotencia
# caducan solos en 24 h.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com scripts/probar-api-transacciones.sh
#
# Necesita curl, jq y uuidgen. Termina con error si falla alguna comprobación.
# Etapa 3: la identidad pasará de la cabecera x-usuario-prueba a un token JWT.
set -uo pipefail

API="${API_URL:?Falta API_URL (endpoint de la HTTP API, ver docs/registro-recursos.md)}"
API="${API%/}"
for herramienta in curl jq uuidgen; do
  command -v "$herramienta" >/dev/null || { echo "Falta $herramienta." >&2; exit 1; }
done
U="$(uuidgen | tr 'A-Z' 'a-z')"          # usuario ficticio, nuevo en cada ejecución
ID="$(uuidgen | tr 'A-Z' 'a-z')"
K1="$(uuidgen | tr 'A-Z' 'a-z')"
K2="$(uuidgen | tr 'A-Z' 'a-z')"
T="$(mktemp -d)"
fallos=0
RUTA="/v1/transacciones/2026-12-03/$ID"
RUTA_NUEVA="/v1/transacciones/2026-11-28/$ID"

# Pase lo que pase (un paso que falla, Ctrl+C), al salir se borra la transacción ficticia,
# esté en la ruta vieja o en la nueva, con su ETag actual, y la carpeta temporal.
limpiar() {
  local ruta etag
  for ruta in "$RUTA" "$RUTA_NUEVA"; do
    etag="$(curl -sS -o /dev/null -D - "$API$ruta" -H "x-usuario-prueba: $U" \
      | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
    if [ -n "$etag" ]; then
      curl -sS -o /dev/null -X DELETE "$API$ruta" -H "x-usuario-prueba: $U" -H "If-Match: $etag"
      echo "  (limpieza: borrada la transacción de prueba de $ruta)"
    fi
  done
  rm -rf "$T"
}
trap limpiar EXIT

cuerpo() { # $1 importe, $2 método, $3 fecha
  printf '{"id":"%s","fecha":"%s","tipo":"GASTO","importeCentimos":%s,"categoria":"RESTAURANTES","metodoPago":"%s","naturalezaGasto":"VARIABLE","etiquetas":["#Prueba E2E"],"nota":"Dato ficticio"}' "$ID" "$3" "$1" "$2"
}
sin_id() { cuerpo "$@" | jq -c 'del(.id)'; }

# pedir <nombre> <método> <ruta> [opciones de curl...] → guarda cabeceras y cuerpo
pedir() {
  local nombre="$1" metodo="$2" ruta="$3"; shift 3
  curl -sS -X "$metodo" "$API$ruta" -H "x-usuario-prueba: $U" -H "content-type: application/json" \
    -D "$T/$nombre.h" -o "$T/$nombre.b" "$@"
}
estado() { head -1 "$T/$1.h" | awk '{print $2}'; }
cabecera() { grep -i "^$2:" "$T/$1.h" | head -1 | cut -d' ' -f2- | tr -d '\r'; }
comprobar() { # descripción, esperado, obtenido
  if [ "$2" == "$3" ]; then echo "  OK    $1 → $3"; else echo "  FALLO $1 → esperado $2, obtenido $3"; fallos=$((fallos+1)); fi
}

echo "1. Registrar"
pedir alta POST /v1/transacciones -H "Idempotency-Key: $K1" -d "$(cuerpo 1250 TARJETA 2026-12-03)"
comprobar "POST nuevo" 201 "$(estado alta)"
comprobar "ETag" '"1"' "$(cabecera alta etag)"
comprobar "Location" "$RUTA" "$(cabecera alta location)"
comprobar "etiqueta normalizada" '["prueba-e2e"]' "$(jq -c .etiquetas "$T/alta.b")"

echo "2. Idempotencia"
pedir repe POST /v1/transacciones -H "Idempotency-Key: $K1" -d "$(cuerpo 1250 TARJETA 2026-12-03)"
comprobar "misma clave y cuerpo" 201 "$(estado repe)"
comprobar "misma respuesta" "$(jq -cS . "$T/alta.b")" "$(jq -cS . "$T/repe.b")"
pedir lista1 GET "/v1/transacciones?mes=2026-12"
comprobar "no duplica (transacciones del mes)" 1 "$(jq '.transacciones | length' "$T/lista1.b")"
pedir otro POST /v1/transacciones -H "Idempotency-Key: $K1" -d "$(cuerpo 9999 TARJETA 2026-12-03)"
comprobar "misma clave, otro cuerpo" 422 "$(estado otro)"
# Otro contenido (importe): idéntico y en el mismo segundo sería un reintento (ADR 0009).
pedir conflicto POST /v1/transacciones -H "Idempotency-Key: $K2" -d "$(cuerpo 1300 TARJETA 2026-12-03)"
comprobar "mismo id, otra clave" 409 "$(estado conflicto)"

echo "3. Obtener y editar (bloqueo optimista)"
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

echo "4. Cambiar la fecha (mover, ADR 0002)"
pedir mover PUT "$RUTA" -H 'If-Match: "2"' -d "$(sin_id 1250 BIZUM 2026-11-28)"
comprobar "PUT con fecha nueva" '200 "3"' "$(estado mover) $(cabecera mover etag)"
comprobar "Location nueva" "$RUTA_NUEVA" "$(cabecera mover location)"
pedir vieja GET "$RUTA"
comprobar "la ruta vieja ya no existe" 404 "$(estado vieja)"
pedir dic GET "/v1/transacciones?mes=2026-12"
comprobar "fuera del listado de diciembre" 0 "$(jq '.transacciones | length' "$T/dic.b")"
pedir nov GET "/v1/transacciones?mes=2026-11"
comprobar "en el de noviembre, el mismo id" "$ID" "$(jq -r '.transacciones[0].id' "$T/nov.b")"

echo "5. Errores"
pedir invalido POST /v1/transacciones -H "Idempotency-Key: $(uuidgen | tr 'A-Z' 'a-z')" -d "$(cuerpo 0 CHEQUE 2026-12-03 | jq -c --arg i "$(uuidgen | tr 'A-Z' 'a-z')" '.id=$i')"
comprobar "validación (400, problem+json)" "400 application/problem+json" "$(estado invalido) $(cabecera invalido content-type)"
comprobar "campos con error" '["importeCentimos","metodoPago"]' "$(jq -c '[.errores[].campo]' "$T/invalido.b")"
curl -sS -o /dev/null -D "$T/anon.h" "$API/v1/transacciones?mes=2026-12"
comprobar "sin usuario" 401 "$(estado anon)"

echo "6. CORS (preflight del navegador)"
curl -sS -o /dev/null -D "$T/cors.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: PUT" -H "Access-Control-Request-Headers: if-match,content-type"
comprobar "origen permitido" "http://localhost:5173" "$(cabecera cors access-control-allow-origin)"
curl -sS -o /dev/null -D "$T/cors2.h" "$API/v1/transacciones?mes=2026-12" -H "Origin: http://localhost:5173" -H "x-usuario-prueba: $U"
comprobar "cabeceras expuestas" "etag,location" "$(cabecera cors2 access-control-expose-headers)"
curl -sS -o /dev/null -D "$T/cors3.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: https://otra-web.example" -H "Access-Control-Request-Method: POST"
comprobar "otro origen no recibe permiso" "" "$(cabecera cors3 access-control-allow-origin)"

echo "7. Eliminar (y limpiar)"
pedir delviejo DELETE "$RUTA_NUEVA" -H 'If-Match: "2"'
comprobar "DELETE con If-Match viejo" 412 "$(estado delviejo)"
pedir del DELETE "$RUTA_NUEVA" -H 'If-Match: "3"'
comprobar "DELETE con If-Match actual" 204 "$(estado del)"
pedir deldos DELETE "$RUTA_NUEVA" -H 'If-Match: "3"'
comprobar "DELETE otra vez" 404 "$(estado deldos)"

echo
echo "Usuario de prueba: $U"
echo "Fallos: $fallos"
[ "$fallos" -eq 0 ]
