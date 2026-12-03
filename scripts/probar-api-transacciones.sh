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
#
# Identidad (etapa 3, ADR 0011): en cada ejecución activa a los usuarios de prueba, pone a
# cada uno una contraseña aleatoria (admin-set-user-password) que solo vive en una variable,
# saca sus tokens con el cliente finanzas-pruebas (ADMIN_USER_PASSWORD_AUTH) y, al salir,
# cierra sus sesiones (admin-user-global-sign-out) y los desactiva hasta la siguiente vez.
# Ni contraseñas ni tokens se imprimen.
# Riesgo aceptado (revisión de seguridad de la etapa 3): mientras el script corre, la
# contraseña y los tokens van como argumentos de la CLI y de curl, visibles con `ps` en este
# equipo. Es un Mac personal, los usuarios son ficticios, la contraseña cambia en cada
# ejecución y los tokens duran 15 minutos.
set -uo pipefail

API="${API_URL:?Falta API_URL (endpoint de la HTTP API, ver docs/registro-recursos.md)}"
API="${API%/}"
POOL="${COGNITO_USER_POOL_ID:?Falta COGNITO_USER_POOL_ID (ver docs/registro-recursos.md)}"
CLIENTE="${COGNITO_CLIENTE_PRUEBAS_ID:?Falta COGNITO_CLIENTE_PRUEBAS_ID (cliente finanzas-pruebas)}"
USUARIO_A="prueba-a@example.com"
USUARIO_B="prueba-b@example.com"
for herramienta in curl jq uuidgen openssl aws; do
  command -v "$herramienta" >/dev/null || { echo "Falta $herramienta." >&2; exit 1; }
done
ID="$(uuidgen | tr 'A-Z' 'a-z')"
K1="$(uuidgen | tr 'A-Z' 'a-z')"
K2="$(uuidgen | tr 'A-Z' 'a-z')"
T="$(mktemp -d)"
fallos=0
RUTA="/v1/transacciones/2026-12-03/$ID"
RUTA_NUEVA="/v1/transacciones/2026-11-28/$ID"
TOKEN_A=""
ID_TOKEN_A=""
TOKEN_B=""

# Pase lo que pase (un paso que falla, Ctrl+C), al salir se borra la transacción ficticia,
# esté en la ruta vieja o en la nueva, con su ETag actual; se cierran las sesiones de los
# usuarios de prueba (revoca sus refresh tokens) y se borra la carpeta temporal.
limpiar() {
  local ruta etag usuario
  if [ -n "$TOKEN_A" ]; then
    for ruta in "$RUTA" "$RUTA_NUEVA"; do
      etag="$(curl -sS -o /dev/null -D - "$API$ruta" -H "Authorization: Bearer $TOKEN_A" \
        | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
      if [ -n "$etag" ]; then
        curl -sS -o /dev/null -X DELETE "$API$ruta" -H "Authorization: Bearer $TOKEN_A" -H "If-Match: $etag"
        echo "  (limpieza: borrada la transacción de prueba de $ruta)"
      fi
    done
  fi
  # Entre ejecuciones, los usuarios de prueba quedan desactivados: no pueden pedir tokens.
  for usuario in "$USUARIO_A" "$USUARIO_B"; do
    aws cognito-idp admin-user-global-sign-out --user-pool-id "$POOL" --username "$usuario" --profile finanzas \
      || echo "  (limpieza: no se pudo cerrar la sesión de $usuario)" >&2
    aws cognito-idp admin-disable-user --user-pool-id "$POOL" --username "$usuario" --profile finanzas \
      || echo "  (limpieza: no se pudo desactivar a $usuario)" >&2
  done
  rm -rf "$T"
}
trap limpiar EXIT

# tokens <email> → "<access token> <ID token>". Contraseña nueva y aleatoria en cada ejecución:
# el prefijo cumple la política del pool (mayúscula, minúscula y número) y el resto da 128 bits.
tokens() {
  local clave
  clave="Aa1-$(openssl rand -hex 16)"
  aws cognito-idp admin-enable-user --user-pool-id "$POOL" --username "$1" --profile finanzas || return 1
  aws cognito-idp admin-set-user-password --user-pool-id "$POOL" --username "$1" --password "$clave" --permanent --profile finanzas \
    || return 1
  # jq construye el JSON con los valores bien escapados.
  aws cognito-idp admin-initiate-auth --user-pool-id "$POOL" --client-id "$CLIENTE" --auth-flow ADMIN_USER_PASSWORD_AUTH \
    --auth-parameters "$(jq -n --arg u "$1" --arg p "$clave" '{USERNAME:$u,PASSWORD:$p}')" \
    --profile finanzas --query 'AuthenticationResult.[AccessToken,IdToken]' --output text
}

# reclamos <jwt> → la parte central del token, decodificada. Es base64url sin relleno, y el
# base64 de macOS sin los "=" finales se come el final: se añaden antes de decodificar.
reclamos() {
  local carga
  carga="$(cut -d. -f2 <<<"$1" | tr '_-' '/+')"
  while [ $(( ${#carga} % 4 )) -ne 0 ]; do carga="$carga="; done
  base64 -d <<<"$carga"
}

cuerpo() { # $1 importe, $2 método, $3 fecha
  printf '{"id":"%s","fecha":"%s","tipo":"GASTO","importeCentimos":%s,"categoria":"RESTAURANTES","metodoPago":"%s","naturalezaGasto":"VARIABLE","etiquetas":["#Prueba E2E"],"nota":"Dato ficticio"}' "$ID" "$3" "$1" "$2"
}
sin_id() { cuerpo "$@" | jq -c 'del(.id)'; }

# pedir_con <token> <nombre> <método> <ruta> [opciones de curl...] → guarda cabeceras y cuerpo.
# Con un token vacío, la petición va sin Authorization.
pedir_con() {
  local token="$1" nombre="$2" metodo="$3" ruta="$4"; shift 4
  local autorizacion=()
  [ -n "$token" ] && autorizacion=(-H "Authorization: Bearer $token")
  # ${a[@]+"${a[@]}"}: el bash de macOS (3.2) da "unbound variable" con un array vacío y set -u.
  curl -sS -X "$metodo" "$API$ruta" ${autorizacion[@]+"${autorizacion[@]}"} -H "content-type: application/json" \
    -D "$T/$nombre.h" -o "$T/$nombre.b" "$@"
}
pedir() { pedir_con "$TOKEN_A" "$@"; }   # por defecto, la usuaria A
estado() { head -1 "$T/$1.h" | awk '{print $2}'; }
cabecera() { grep -i "^$2:" "$T/$1.h" | head -1 | cut -d' ' -f2- | tr -d '\r'; }
comprobar() { # descripción, esperado, obtenido
  if [ "$2" == "$3" ]; then echo "  OK    $1 → $3"; else echo "  FALLO $1 → esperado $2, obtenido $3"; fallos=$((fallos+1)); fi
}

echo "0. Tokens de los usuarios de prueba (cliente finanzas-pruebas)"
read -r TOKEN_A ID_TOKEN_A < <(tokens "$USUARIO_A") || true
read -r TOKEN_B _ < <(tokens "$USUARIO_B") || true
if [ -z "$TOKEN_A" ] || [ -z "$ID_TOKEN_A" ] || [ -z "$TOKEN_B" ]; then
  echo "No se pudieron obtener los tokens: ¿sesión de aws login caducada, o IDs del pool o del cliente mal?" >&2
  exit 1
fi
comprobar "access token de A" access "$(reclamos "$TOKEN_A" | jq -r .token_use)"
comprobar "ID token de A" id "$(reclamos "$ID_TOKEN_A" | jq -r .token_use)"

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
pedir invalido POST /v1/transacciones -H "Idempotency-Key: $(uuidgen | tr 'A-Z' 'a-z')" -d "$(cuerpo 0 CHEQUE 2026-12-03 | jq -c --arg i "$(uuidgen | tr 'A-Z' 'a-z')" '.id=$i')"
comprobar "validación (400, problem+json)" "400 application/problem+json" "$(estado invalido) $(cabecera invalido content-type)"
comprobar "campos con error" '["importeCentimos","metodoPago"]' "$(jq -c '[.errores[].campo]' "$T/invalido.b")"

echo "7. Autenticación (ADR 0011)"
# Sin token, en las 5 rutas: el authorizer se asigna ruta a ruta, y si una lo perdiera la
# Lambda seguiría dando 401, pero en problem+json. {"message":"Unauthorized"} prueba que es
# API Gateway quien responde.
for metodo_ruta in "GET /v1/transacciones?mes=2026-12" "POST /v1/transacciones" "GET $RUTA" "PUT $RUTA" "DELETE $RUTA"; do
  metodo="${metodo_ruta%% *}"
  ruta="${metodo_ruta#* }"
  pedir_con "" anon "$metodo" "$ruta"
  comprobar "sin token en $metodo ${ruta%%\?*} (API Gateway)" "401 Unauthorized" "$(estado anon) $(jq -r .message "$T/anon.b")"
done
pedir_con "" cabecera_vieja GET "/v1/transacciones?mes=2026-12" -H "x-usuario-prueba: $(uuidgen | tr 'A-Z' 'a-z')"
comprobar "solo x-usuario-prueba (API Gateway)" "401 Unauthorized" "$(estado cabecera_vieja) $(jq -r .message "$T/cabecera_vieja.b")"
# El token de A con la firma cambiada en su primer carácter: la firma ya no corresponde.
FIRMA="${TOKEN_A##*.}"
OTRO=A; [ "${FIRMA:0:1}" = A ] && OTRO=B
pedir_con "${TOKEN_A%.*}.${OTRO}${FIRMA:1}" manipulado GET "/v1/transacciones?mes=2026-12"
comprobar "firma manipulada (API Gateway)" "401 Unauthorized" "$(estado manipulado) $(jq -r .message "$T/manipulado.b")"
# El ID token pasa el authorizer (mismo pool y aud del cliente): lo rechaza la Lambda.
pedir_con "$ID_TOKEN_A" con_id_token GET "/v1/transacciones?mes=2026-12"
comprobar "ID token (Lambda, problem+json)" "401 urn:finanzas:problema:no-autenticado" "$(estado con_id_token) $(jq -r .type "$T/con_id_token.b")"

echo "8. CORS (preflight del navegador)"
curl -sS -o /dev/null -D "$T/cors.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: PUT" -H "Access-Control-Request-Headers: authorization,if-match,content-type"
comprobar "origen permitido" "http://localhost:5173" "$(cabecera cors access-control-allow-origin)"
comprobar "authorization permitida" "authorization,content-type,idempotency-key,if-match" "$(cabecera cors access-control-allow-headers)"
curl -sS -o /dev/null -D "$T/cors_vieja.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: GET" -H "Access-Control-Request-Headers: x-usuario-prueba"
comprobar "x-usuario-prueba ya no permitida" "" "$(cabecera cors_vieja access-control-allow-headers)"
curl -sS -o /dev/null -D "$T/cors2.h" "$API/v1/transacciones?mes=2026-12" -H "Origin: http://localhost:5173" -H "Authorization: Bearer $TOKEN_A"
comprobar "cabeceras expuestas" "etag,location" "$(cabecera cors2 access-control-expose-headers)"
curl -sS -o /dev/null -D "$T/cors3.h" -X OPTIONS "$API/v1/transacciones" -H "Origin: https://otra-web.example" -H "Access-Control-Request-Method: POST"
comprobar "otro origen no recibe permiso" "" "$(cabecera cors3 access-control-allow-origin)"

echo "9. Eliminar (y limpiar)"
pedir delviejo DELETE "$RUTA_NUEVA" -H 'If-Match: "2"'
comprobar "DELETE con If-Match viejo" 412 "$(estado delviejo)"
pedir del DELETE "$RUTA_NUEVA" -H 'If-Match: "3"'
comprobar "DELETE con If-Match actual" 204 "$(estado del)"
pedir deldos DELETE "$RUTA_NUEVA" -H 'If-Match: "3"'
comprobar "DELETE otra vez" 404 "$(estado deldos)"

echo
echo "Fallos: $fallos"
[ "$fallos" -eq 0 ]
