#!/usr/bin/env bash
# Prueba de extremo a extremo del borrado de los datos de una persona (etapa 9, ADR 0027):
#   - crea un usuario temporal, prueba-borrado@example.com (admin-create-user, sin email), y le
#     da datos de casi todos los contextos por la API: transacciones (y con ellas resúmenes,
#     copias, índices de etiqueta y copias de resumen-ia), una plantilla, un presupuesto, una
#     foto de ticket (que procesa la IA) y un CSV de importación (que crea más transacciones);
#   - `borrar-usuario.sh <sub>` SIMULA: lista los ítems y la foto sin borrar nada;
#   - `borrar-usuario.sh <sub> --confirmar` (respondiendo BORRAR) no deja NADA: 0 ítems
#     USER#<sub>, 0 objetos <sub>/ en los dos buckets y el usuario borrado de Cognito, también
#     pasados 30 s (lo que escriben los proyectores tras cada borrado);
#   - los datos de prueba-a no cambian.
# La baja de la suscripción de email la cubren los tests de integración (moto): crear una
# suscripción confirmada para un usuario ficticio exigiría un buzón real.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   CUENTA_AWS_ESPERADA=<id-de-la-cuenta> scripts/probar-borrado.sh
#
# Si algo falla a mitad, la limpieza borra al usuario temporal, su partición y sus objetos.
# Llama una vez a Bedrock (la foto del ticket).
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"
: "${CUENTA_AWS_ESPERADA:?Define CUENTA_AWS_ESPERADA (la usa borrar-usuario.sh)}"

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
TABLA="finanzas-datos"
BUCKET_TICKETS="finanzas-tickets-340cec2e"
BUCKET_IMPORTACIONES="finanzas-importaciones-48109cfd"
USUARIO_C="prueba-borrado@example.com"
TOKEN_C=""
SUB_C=""
SUB_A="7d907754-d0c1-70df-8e10-74d30a4b8f93"   # prueba-a (ficticia): no debe cambiar
HOY="$(date +%Y-%m-%d)"
MES="${HOY%-*}"
UUID_RE='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'

# La limpieza de la librería trabaja con prueba-a; esta prueba usa su propio usuario.
limpiar_prueba() {
  if [[ "$SUB_C" =~ $UUID_RE ]] && aws cognito-idp admin-get-user --user-pool-id "$POOL" --username "$USUARIO_C" --profile finanzas >/dev/null 2>&1; then
    echo "  (limpieza: el usuario temporal sigue ahí; se borra con todo lo suyo)"
    aws cognito-idp admin-delete-user --user-pool-id "$POOL" --username "$USUARIO_C" --profile finanzas || true
    aws s3 rm "s3://$BUCKET_TICKETS/$SUB_C/" --recursive --profile finanzas >/dev/null || true
    aws s3 rm "s3://$BUCKET_IMPORTACIONES/$SUB_C/" --recursive --profile finanzas >/dev/null || true
    vaciar_particion "$SUB_C"
  elif aws cognito-idp admin-get-user --user-pool-id "$POOL" --username "$USUARIO_C" --profile finanzas >/dev/null 2>&1; then
    aws cognito-idp admin-delete-user --user-pool-id "$POOL" --username "$USUARIO_C" --profile finanzas || true
  fi
  rm -rf "$T"
}
trap limpiar_prueba EXIT

items_de() { # <sub> → cuántos ítems USER#<sub> hay
  aws dynamodb query --table-name "$TABLA" --key-condition-expression "PK = :pk" \
    --expression-attribute-values "$(jq -n --arg pk "USER#$1" '{":pk":{S:$pk}}')" \
    --consistent-read --select COUNT --profile finanzas --query Count --output text
}

objetos_de() { # <bucket> <sub> → cuántos objetos hay bajo <sub>/
  aws s3api list-objects-v2 --bucket "$1" --prefix "$2/" --profile finanzas --query 'length(Contents || `[]`)' --output text
}

subir() { # <nombre de la respuesta de url-subida> <archivo> <tipo> → código HTTP de S3
  local url campos=() par
  url="$(jq -r .url "$T/$1.b")"
  while IFS= read -r par; do campos+=(--form-string "$par"); done < <(jq -r '.campos | to_entries[] | "\(.key)=\(.value)"' "$T/$1.b")
  curl -sS -o "$T/s3.b" -w '%{http_code}' -X POST "$url" "${campos[@]}" -F "file=@$2;type=$3"
}

esperar() { # <descripción> <segundos> <comando...>: hasta que el comando tenga éxito
  local descripcion="$1" limite="$2" pasado=0
  shift 2
  until "$@"; do
    [ "$pasado" -ge "$limite" ] && { echo "        ($descripcion: no en ${limite}s)"; return 1; }
    sleep 3
    pasado=$((pasado + 3))
  done
  echo "        ($descripcion: ${pasado}s)"
}

ticket_procesado() { pedir_con "$TOKEN_C" ticket GET "/v1/tickets/$ID_TICKET"; [ "$(jq -r .estado "$T/ticket.b")" != PROCESANDO ]; }
importacion_terminada() {
  pedir_con "$TOKEN_C" imp GET "/v1/importaciones/$ID_IMP"
  case "$(jq -r .estado "$T/imp.b")" in COMPLETADA|RECHAZADA) return 0 ;; *) return 1 ;; esac
}

echo "0. Usuario temporal $USUARIO_C"
items_a_antes="$(items_de "$SUB_A")"
aws cognito-idp admin-create-user --user-pool-id "$POOL" --username "$USUARIO_C" \
  --user-attributes Name=email,Value="$USUARIO_C" Name=email_verified,Value=true --message-action SUPPRESS \
  --profile finanzas >/dev/null || { echo "No se pudo crear el usuario temporal (¿quedó de otra ejecución?)." >&2; exit 1; }
read -r TOKEN_C _ < <(tokens "$USUARIO_C") || true
[ -n "$TOKEN_C" ] || { echo "No se pudo obtener su token." >&2; exit 1; }
SUB_C="$(reclamos "$TOKEN_C" | jq -r .sub)"
comprobar "su sub es un UUID" true "$([[ "$SUB_C" =~ $UUID_RE ]] && echo true || echo false)"

echo "1. Datos de casi todos los contextos"
for importe in 1250 4300; do
  pedir_con "$TOKEN_C" alta POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" \
    -d "{\"id\":\"$(nuevo_uuid)\",\"fecha\":\"$HOY\",\"tipo\":\"GASTO\",\"importeCentimos\":$importe,\"categoria\":\"OCIO\",\"metodoPago\":\"TARJETA\",\"naturalezaGasto\":\"VARIABLE\",\"etiquetas\":[\"borrado\"]}"
  comprobar "transacción de $importe céntimos" 201 "$(estado alta)"
  sleep 1.1
done
pedir_con "$TOKEN_C" plantilla POST /v1/plantillas -H "Idempotency-Key: $(nuevo_uuid)" \
  -d "{\"id\":\"$(nuevo_uuid)\",\"nombre\":\"Café de prueba\",\"tipo\":\"GASTO\",\"importeCentimos\":150,\"categoria\":\"RESTAURANTES\",\"metodoPago\":\"TARJETA\",\"naturalezaGasto\":\"VARIABLE\",\"etiquetas\":[],\"orden\":0}"
comprobar "plantilla" 201 "$(estado plantilla)"
sleep 1.1
pedir_con "$TOKEN_C" presupuesto PUT /v1/presupuestos/OCIO -H "If-None-Match: *" -d '{"limiteMensualCentimos":10000}'
comprobar "presupuesto" 201 "$(estado presupuesto)"
sleep 1.1

ID_TICKET="$(nuevo_uuid)"
printf 'TIENDA DE PRUEBA\n%s\n\nPAN  1,20\nTOTAL EUR  1,20\nTarjeta\n' "$(date +%d/%m/%Y)" > "$T/ticket.txt"
cupsfilter "$T/ticket.txt" > "$T/ticket.pdf" 2>/dev/null
sips -s format jpeg -s formatOptions 80 -Z 1600 "$T/ticket.pdf" --out "$T/ticket.jpg" >/dev/null
pedir_con "$TOKEN_C" url_ticket POST /v1/tickets/url-subida -H "Idempotency-Key: $(nuevo_uuid)" -d "{\"id\":\"$ID_TICKET\"}"
comprobar "URL de subida de la foto" 201 "$(estado url_ticket)"
comprobar "subida de la foto" 204 "$(subir url_ticket "$T/ticket.jpg" image/jpeg)"
esperar "foto procesada" 120 ticket_procesado || true

ID_IMP="$(nuevo_uuid)"
printf 'fecha;concepto;importe\n%s;TIENDA EJEMPLO;-3,10\n%s;OTRA TIENDA;-7,25\n' \
  "$(date +%d/%m/%Y)" "$(date +%d/%m/%Y)" > "$T/extracto.csv"
pedir_con "$TOKEN_C" url_imp POST /v1/importaciones/url-subida -H "Idempotency-Key: $(nuevo_uuid)" -d "{\"id\":\"$ID_IMP\"}"
comprobar "URL de subida del CSV" 201 "$(estado url_imp)"
comprobar "subida del CSV" 204 "$(subir url_imp "$T/extracto.csv" text/csv)"
esperar "importación procesada" 240 importacion_terminada || true
sleep 20   # que terminen proyectores y consumidores (resúmenes, copias, huellas)
ITEMS_ANTES="$(items_de "$SUB_C")"
echo "        (ítems de $USUARIO_C: $ITEMS_ANTES; foto en tickets: $(objetos_de "$BUCKET_TICKETS" "$SUB_C"))"
comprobar "tiene ítems y su foto" "true 1" "$([ "$ITEMS_ANTES" -gt 10 ] && echo true || echo false) $(objetos_de "$BUCKET_TICKETS" "$SUB_C")"

echo "2. Simular no borra nada"
"$RAIZ/scripts/borrar-usuario.sh" "$SUB_C" > "$T/simular.txt" 2>&1
comprobar "simulación terminada" 0 "$?"
comprobar "dice que es una simulación" 1 "$(grep -c 'Simulación: no se ha borrado nada' "$T/simular.txt")"
comprobar "lista la cuenta y la foto" "1 1" "$(grep -c 'Cuenta de Cognito: sí' "$T/simular.txt") $(grep -c 'tickets 1' "$T/simular.txt")"
comprobar "mismos ítems tras simular" "$ITEMS_ANTES" "$(items_de "$SUB_C")"
grep -E '^- ' "$T/simular.txt" | sed 's/^/        /'

echo "3. Confirmar y escribir BORRAR lo borra todo"
printf 'BORRAR\n' | "$RAIZ/scripts/borrar-usuario.sh" "$SUB_C" --confirmar > "$T/confirmar.txt" 2>&1
comprobar "borrado terminado" "0 1" "$? $(grep -c 'Borrado terminado' "$T/confirmar.txt")"
sed -n '/Borrado terminado/,$p' "$T/confirmar.txt" | sed 's/^.*Borrado terminado/Borrado terminado/' | sed 's/^/        /'
comprobar "ítems USER#<sub>" 0 "$(items_de "$SUB_C")"
comprobar "objetos en tickets" 0 "$(objetos_de "$BUCKET_TICKETS" "$SUB_C")"
comprobar "objetos en importaciones" 0 "$(objetos_de "$BUCKET_IMPORTACIONES" "$SUB_C")"
comprobar "usuario de Cognito" UserNotFoundException \
  "$(aws cognito-idp admin-get-user --user-pool-id "$POOL" --username "$USUARIO_C" --profile finanzas 2>&1 | grep -o UserNotFoundException)"
sleep 30
comprobar "ítems USER#<sub> pasados 30 s" 0 "$(items_de "$SUB_C")"
comprobar "prueba-a no cambia" "$items_a_antes" "$(items_de "$SUB_A")"

echo "4. Informativo: su access token sigue valiendo hasta que caduca (authorizer JWT sin revocación)"
pedir_con "$TOKEN_C" despues GET "/v1/transacciones?mes=$MES"
echo "        (GET con el token de antes del borrado: $(estado despues))"

terminar
