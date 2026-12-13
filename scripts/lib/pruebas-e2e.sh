#!/usr/bin/env bash
# Piezas comunes de las pruebas de extremo a extremo contra AWS (scripts/probar-api-*.sh).
# Se carga con `source`; no se ejecuta sola.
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
#
# Quien la carga define `limpiar_datos` (borrar lo que ha creado) y hace `trap limpiar EXIT`.

API="${API_URL:?Falta API_URL (endpoint de la HTTP API, ver docs/registro-recursos.md)}"
API="${API%/}"
POOL="${COGNITO_USER_POOL_ID:?Falta COGNITO_USER_POOL_ID (ver docs/registro-recursos.md)}"
CLIENTE="${COGNITO_CLIENTE_PRUEBAS_ID:?Falta COGNITO_CLIENTE_PRUEBAS_ID (cliente finanzas-pruebas)}"
USUARIO_A="prueba-a@example.com"
USUARIO_B="prueba-b@example.com"
for herramienta in curl jq uuidgen openssl aws; do
  command -v "$herramienta" >/dev/null || { echo "Falta $herramienta." >&2; exit 1; }
done
T="$(mktemp -d)"
PYTHON="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/backend/.venv/bin/python"
fallos=0
TOKEN_A=""
ID_TOKEN_A=""
TOKEN_B=""

nuevo_uuid() { uuidgen | tr 'A-Z' 'a-z'; }

# Pase lo que pase (un paso que falla, Ctrl+C): se borran los datos ficticios, se cierran las
# sesiones de los usuarios de prueba (revoca sus refresh tokens) y se borra la carpeta temporal.
limpiar() {
  local usuario
  [ -n "$TOKEN_A" ] && limpiar_datos
  [ -n "$TOKEN_A" ] && limpiar_informes "$(reclamos "$TOKEN_A" | jq -r .sub)"
  # Entre ejecuciones, los usuarios de prueba quedan desactivados: no pueden pedir tokens.
  for usuario in "$USUARIO_A" "$USUARIO_B"; do
    aws cognito-idp admin-user-global-sign-out --user-pool-id "$POOL" --username "$usuario" --profile finanzas \
      || echo "  (limpieza: no se pudo cerrar la sesión de $usuario)" >&2
    aws cognito-idp admin-disable-user --user-pool-id "$POOL" --username "$usuario" --profile finanzas \
      || echo "  (limpieza: no se pudo desactivar a $usuario)" >&2
  done
  rm -rf "$T"
}

# Desde la etapa 5, cada transacción hace que los proyectores escriban ítems de informes
# (copias INFTX#, índice TAG# y resúmenes SUMMARY#, ADR 0017), que la API no deja borrar. Tras
# borrar las transacciones se espera a que lleguen sus eventos (si no, un proyector podría
# volver a escribir un resumen) y se borran todos los ítems de informes de la usuaria A. Desde la
# etapa 6, también las marcas y contadores de usos de plantillas (ADR 0018), por el mismo motivo.
limpiar_informes() { # <sub de A>
  local sk pk restantes
  [ -n "$1" ] || return 0
  pk="$(jq -n --arg pk "USER#$1" '{":pk":{S:$pk}}')"
  sleep 15
  for sk in $(aws dynamodb query --table-name finanzas-datos --key-condition-expression "PK = :pk" --expression-attribute-values "$pk" --consistent-read --profile finanzas --query 'Items[].SK.S' --output text); do
    case "$sk" in
      # Informes (ADR 0017), el contador de usos de plantillas (ADR 0018) y las huellas de
      # importacion (ADR 0020), las marcas de aviso de presupuestos (ADR 0022) y, desde la
      # etapa 9, las copias y marcas del resumen con IA (ADR 0026): los escriben los
      # consumidores y la API no deja borrarlos.
      INFTX#*|TAG#*|SUMMARY#*|USOPLANTILLA#*|CONTEOUSOS#*|IMPHUELLA#*|AVISOPRES#*|RESUMENIACOPIA#*|RESUMENIA#*)
        aws dynamodb delete-item --table-name finanzas-datos --key "$(jq -n --arg pk "USER#$1" --arg sk "$sk" '{PK:{S:$pk},SK:{S:$sk}}')" --profile finanzas ;;
    esac
  done
  restantes="$(aws dynamodb query --table-name finanzas-datos --key-condition-expression "PK = :pk" --expression-attribute-values "$pk" --consistent-read --select COUNT --profile finanzas --query Count --output text)"
  echo "  (limpieza: ítems de prueba-a que quedan en la tabla: $restantes)"
}

# vaciar_particion <sub>: borra toda la partición de un usuario de prueba, hasta que quede vacía.
# Incluye lo que la API no deja borrar (guardas TXID#, solicitudes SOLICITUDTX#, marcas, copias).
# Solo se llama con el sub de prueba-a, que es ficticia. Etapa 6; desde la etapa 7, en lib/.
vaciar_particion() {
  [ -n "$1" ] || return 0
  AWS_PROFILE=finanzas "$PYTHON" - "$1" <<'PY'
import sys, time
import boto3
tabla = boto3.resource("dynamodb", region_name="eu-south-2").Table("finanzas-datos")
pk = f"USER#{sys.argv[1]}"
for ronda in range(6):
    claves, inicio = [], None
    while True:
        args = {"KeyConditionExpression": "PK = :pk", "ExpressionAttributeValues": {":pk": pk},
                "ProjectionExpression": "PK, SK", "ConsistentRead": True}
        if inicio: args["ExclusiveStartKey"] = inicio
        r = tabla.query(**args)
        claves += r["Items"]
        inicio = r.get("LastEvaluatedKey")
        if not inicio: break
    if not claves and ronda > 0:
        print(f"  (limpieza: partición vacía tras {ronda} rondas)")
        break
    with tabla.batch_writer() as lote:
        for n, clave in enumerate(claves):
            lote.delete_item(Key=clave)
            if n % 20 == 19: time.sleep(1)  # por debajo del techo de 25 escrituras/s
    time.sleep(25)  # que lleguen los eventos de los borrados (lápidas, resúmenes)
else:
    print("  (limpieza: AVISO, quedan ítems tras 6 rondas)")
PY
}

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

# Paso 0 de cada prueba: los tokens de A (access e ID) y de B (access).
obtener_tokens() {
  echo "0. Tokens de los usuarios de prueba (cliente finanzas-pruebas)"
  read -r TOKEN_A ID_TOKEN_A < <(tokens "$USUARIO_A") || true
  read -r TOKEN_B _ < <(tokens "$USUARIO_B") || true
  if [ -z "$TOKEN_A" ] || [ -z "$ID_TOKEN_A" ] || [ -z "$TOKEN_B" ]; then
    echo "No se pudieron obtener los tokens: ¿sesión de aws login caducada, o IDs del pool o del cliente mal?" >&2
    exit 1
  fi
  reiniciar_cupo "$(reclamos "$TOKEN_A" | jq -r .sub)"
  reiniciar_cupo "$(reclamos "$TOKEN_B" | jq -r .sub)"
  comprobar "access token de A" access "$(reclamos "$TOKEN_A" | jq -r .token_use)"
  comprobar "ID token de A" id "$(reclamos "$ID_TOKEN_A" | jq -r .token_use)"
}

# reiniciar_cupo <sub>: borra el contador de hoy del cupo diario (ADR 0019) de un usuario de
# prueba. Sin esto, una prueba dependería de cuánto se ha escrito ese día: con varias pruebas
# seguidas se llega a las 300 escrituras y todo da 429 cupo-agotado (pasó el 07/12/2026). Solo
# se llama con los dos usuarios ficticios: el cupo de las personas reales no se toca.
reiniciar_cupo() {
  [ -n "$1" ] || return 0
  aws dynamodb delete-item --table-name finanzas-idempotencia --profile finanzas \
    --key "$(jq -n --arg id "cupo#$1#$(date -u +%Y-%m-%d)" '{id:{S:$id}}')"
}

# reclamos <jwt> → la parte central del token, decodificada. Es base64url sin relleno, y el
# base64 de macOS sin los "=" finales se come el final: se añaden antes de decodificar.
reclamos() {
  local carga
  carga="$(cut -d. -f2 <<<"$1" | tr '_-' '/+')"
  while [ $(( ${#carga} % 4 )) -ne 0 ]; do carga="$carga="; done
  base64 -d <<<"$carga"
}

# pedir_con <token> <nombre> <método> <ruta> [opciones de curl...] → guarda cabeceras y cuerpo.
# Con un token vacío, la petición va sin Authorization.
#
# Throttling por ruta (ADR 0019: escrituras a 1 por segundo, ráfaga 5): si API Gateway responde
# su 429 ({"message":"Too Many Requests"}), espera 1,1 s y repite, hasta 5 intentos. Es seguro:
# una petición frenada no llega a la Lambda, así que repetirla (incluso un POST con su
# Idempotency-Key) no duplica nada. El 429 del cupo diario (problem+json, cupo-agotado) NO se
# repite: es un resultado que la prueba debe ver.
pedir_con() {
  local token="$1" nombre="$2" metodo="$3" ruta="$4"; shift 4
  local autorizacion=() intento
  [ -n "$token" ] && autorizacion=(-H "Authorization: Bearer $token")
  for intento in 1 2 3 4 5; do
    # ${a[@]+"${a[@]}"}: el bash de macOS (3.2) da "unbound variable" con un array vacío y set -u.
    curl -sS -X "$metodo" "$API$ruta" ${autorizacion[@]+"${autorizacion[@]}"} -H "content-type: application/json" \
      -D "$T/$nombre.h" -o "$T/$nombre.b" "$@"
    frenada_por_api_gateway "$nombre" || return 0
    echo "  (throttling de API Gateway en $metodo ${ruta%%\?*}: reintento $intento tras 1,1 s)"
    sleep 1.1
  done
}
frenada_por_api_gateway() { # <nombre> → éxito si es el 429 propio de API Gateway
  [ "$(head -1 "$T/$1.h" | awk '{print $2}')" = 429 ] \
    && [ "$(jq -r '.message? // empty' "$T/$1.b" 2>/dev/null)" = "Too Many Requests" ]
}
pedir() { pedir_con "$TOKEN_A" "$@"; }   # por defecto, la usuaria A
estado() { head -1 "$T/$1.h" | awk '{print $2}'; }
cabecera() { grep -i "^$2:" "$T/$1.h" | head -1 | cut -d' ' -f2- | tr -d '\r'; }
comprobar() { # descripción, esperado, obtenido
  if [ "$2" == "$3" ]; then echo "  OK    $1 → $3"; else echo "  FALLO $1 → esperado $2, obtenido $3"; fallos=$((fallos+1)); fi
}

# sin_token_en "MÉTODO ruta"... : cada una, sin token, debe dar el 401 de API Gateway. El
# authorizer se asigna ruta a ruta: si una lo perdiera, la Lambda daría 401 en problem+json, y
# {"message":"Unauthorized"} prueba que es API Gateway quien responde.
sin_token_en() {
  local metodo_ruta metodo ruta
  for metodo_ruta in "$@"; do
    metodo="${metodo_ruta%% *}"
    ruta="${metodo_ruta#* }"
    pedir_con "" anon "$metodo" "$ruta"
    comprobar "sin token en $metodo ${ruta%%\?*} (API Gateway)" "401 Unauthorized" "$(estado anon) $(jq -r .message "$T/anon.b")"
  done
}

# El ID token pasa el authorizer (mismo pool y aud del cliente): lo rechaza la Lambda.
id_token_rechazado_en() { # <ruta GET>
  pedir_con "$ID_TOKEN_A" con_id_token GET "$1"
  comprobar "ID token (Lambda, problem+json)" "401 urn:finanzas:problema:no-autenticado" "$(estado con_id_token) $(jq -r .type "$T/con_id_token.b")"
}

terminar() {
  echo
  echo "Fallos: $fallos"
  [ "$fallos" -eq 0 ]
}
