#!/usr/bin/env bash
# Prueba de extremo a extremo de presupuestos contra AWS (etapa 7, ADR 0022):
#   - la API: crear con If-None-Match: *, 412 al repetir, cambiar con If-Match, 412 con un
#     If-Match antiguo, 428 sin condición, 400 con una categoría de ingreso, aislamiento entre
#     usuarios y 401 sin token o con el ID token;
#   - superar un presupuesto envía **un único aviso**: aunque el resumen se recalcule con más
#     gastos, aunque se reenvíe el mismo evento (put-events, dos veces) y aunque se borre y se
#     vuelva a crear el presupuesto en el mismo mes;
#   - cada suscripción confirmada del tema tiene su filtro con un solo usuarioId (ADR 0022);
#   - la cola de fallidos sigue vacía.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-presupuestos.sh
#
# Los avisos se cuentan en los logs (todas las páginas: --query se aplica a cada una) de finanzas-alertas-presupuesto ("avisosEnviados": 1). Si
# hay una suscripción de email filtrada por el sub de prueba-a, debe llegar **un solo** email.
# Solo datos ficticios de prueba-a@example.com. Al terminar borra el presupuesto y las
# transacciones; los resúmenes y las marcas AVISOPRES# los borra limpiar_informes.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

TABLA="finanzas-datos"
BUS="finanzas-eventos"
COLA="finanzas-alertas-presupuesto-fallidos"
GRUPO_LOGS="/aws/lambda/finanzas-alertas-presupuesto"
HOY="$(date +%Y-%m-%d)"
MES="${HOY%-*}"
RUTA="/v1/presupuestos/OCIO"
TXS=("$(nuevo_uuid)" "$(nuevo_uuid)" "$(nuevo_uuid)" "$(nuevo_uuid)")
INICIO_MS="$(($(date +%s) * 1000))"
SUB_A=""

limpiar_datos() {
  local tx etag
  etag="$(curl -sS -o /dev/null -D - "$API$RUTA" -H "Authorization: Bearer $TOKEN_A" | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
  [ -n "$etag" ] && pedir borrar DELETE "$RUTA" -H "If-Match: $etag"
  for tx in "${TXS[@]}"; do
    etag="$(curl -sS -o /dev/null -D - "$API/v1/transacciones/$HOY/$tx" -H "Authorization: Bearer $TOKEN_A" \
      | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
    [ -n "$etag" ] && { pedir borrar DELETE "/v1/transacciones/$HOY/$tx" -H "If-Match: $etag"; sleep 1.1; }
  done
  echo "  (limpieza: presupuesto y transacciones borrados)"
}
trap limpiar EXIT

definir() { # <nombre> <límite> <cabecera de condición o vacío> [ruta]
  local condicion=()
  [ -n "$3" ] && condicion=(-H "$3")
  pedir "$1" PUT "${4:-$RUTA}" ${condicion[@]+"${condicion[@]}"} -d "{\"limiteMensualCentimos\":$2}"
  sleep 1.1
}

gasto_de_ocio() { # <id>: 15,00 € de ocio, hoy
  pedir alta POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" \
    -d "{\"id\":\"$1\",\"fecha\":\"$HOY\",\"tipo\":\"GASTO\",\"importeCentimos\":1500,\"categoria\":\"OCIO\",\"metodoPago\":\"TARJETA\",\"naturalezaGasto\":\"VARIABLE\"}"
  comprobar "alta de 15,00 € de ocio" 201 "$(estado alta)"
  sleep 1.1
}

marcas() { # cuántas marcas de aviso tiene A para OCIO este mes
  aws dynamodb query --table-name "$TABLA" --key-condition-expression "PK = :pk AND SK = :sk" \
    --expression-attribute-values "$(jq -n --arg pk "USER#$SUB_A" --arg sk "AVISOPRES#OCIO#$MES" '{":pk":{S:$pk},":sk":{S:$sk}}')" \
    --consistent-read --select COUNT --profile finanzas --query Count --output text
}

avisos_en_logs() { # cuántas ejecuciones han enviado un aviso desde el inicio de la prueba
  aws logs filter-log-events --log-group-name "$GRUPO_LOGS" --start-time "$INICIO_MS" \
    --filter-pattern '{ $.avisosEnviados = 1 }' --profile finanzas --query 'events[].eventId' --output text | wc -w | tr -d ' '
}

evaluaciones_en_logs() { # cuántas veces se ha evaluado un resumen desde el inicio
  aws logs filter-log-events --log-group-name "$GRUPO_LOGS" --start-time "$INICIO_MS" \
    --filter-pattern '{ $.message = "Resumen evaluado" }' --profile finanzas --query 'events[].eventId' --output text | wc -w | tr -d ' '
}

esperar_evaluaciones() { # <mínimo> <segundos>: hasta que la Lambda haya evaluado tantos resúmenes
  local pasado=0
  while [ "$(evaluaciones_en_logs)" -lt "$1" ]; do
    [ "$pasado" -ge "$2" ] && return 1
    sleep 5
    pasado=$((pasado + 5))
  done
  echo "        (${pasado}s)"
}

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"

echo "1. Crear y cambiar con bloqueo optimista"
pedir lista GET /v1/presupuestos
comprobar "listado inicial vacío" "200 0" "$(estado lista) $(jq '.presupuestos | length' "$T/lista.b")"
definir crear 2000 "If-None-Match: *"
comprobar "crear con If-None-Match: * (20,00 €)" "201 \"1\"" "$(estado crear) $(cabecera crear etag)"
definir repetir 2000 "If-None-Match: *"
comprobar "crear otra vez" "412 urn:finanzas:problema:version-distinta" "$(estado repetir) $(jq -r .type "$T/repetir.b")"
definir sin_condicion 2000 ""
comprobar "sin If-Match ni If-None-Match" 428 "$(estado sin_condicion)"
definir cambiar 3000 'If-Match: "1"'
comprobar "cambiar con If-Match actual (30,00 €)" "200 \"2\"" "$(estado cambiar) $(cabecera cambiar etag)"
definir viejo 9999 'If-Match: "1"'
comprobar "cambiar con un If-Match antiguo" 412 "$(estado viejo)"
definir otra_vez 2000 'If-Match: "2"'
comprobar "volver a 20,00 €" "200 \"3\"" "$(estado otra_vez) $(cabecera otra_vez etag)"
definir ingreso 2000 "If-None-Match: *" /v1/presupuestos/NOMINA
comprobar "categoría de ingreso" 400 "$(estado ingreso)"
pedir_con "$TOKEN_B" de_b GET "$RUTA"
comprobar "B no ve el presupuesto de A" 404 "$(estado de_b)"
sin_token_en "GET /v1/presupuestos" "GET $RUTA" "PUT $RUTA" "DELETE $RUTA"
id_token_rechazado_en /v1/presupuestos

echo "2. Superar el presupuesto avisa una sola vez"
gasto_de_ocio "${TXS[0]}"   # 15,00 € de 20,00 €: no se supera
esperar_evaluaciones 1 90 || true
comprobar "sin superar: ninguna marca" 0 "$(marcas)"
gasto_de_ocio "${TXS[1]}"   # 30,00 €: se supera
esperar_evaluaciones 2 90 || true
comprobar "al superar: una marca" 1 "$(marcas)"
gasto_de_ocio "${TXS[2]}"   # 45,00 €: ya avisado
esperar_evaluaciones 3 90 || true

echo "3. Reenviar a mano el mismo resumen, dos veces"
jq -nc --arg u "$SUB_A" --arg m "$MES" --arg id "e2e-presupuestos-$(nuevo_uuid)" --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  '{version:1, idEvento:$id, ocurridoEn:$t, correlationId:"e2e-presupuestos", usuarioId:$u,
    resumen:{mes:$m, version:99, ingresos:0, gastos:4500, fijos:0, variables:4500, porCategoria:{OCIO:4500},
             porMetodoPago:{TARJETA:4500}, tasaAhorroPuntosBasicos:null, numTransacciones:3}}' > "$T/detalle.json"
jq -n --arg bus "$BUS" --rawfile d "$T/detalle.json" \
  '[{EventBusName:$bus, Source:"finanzas.informes", DetailType:"ResumenMensualRecalculado", Detail:($d|rtrimstr("\n"))}]' > "$T/entradas.json"
for vez in 1 2; do
  comprobar "put-events (vez $vez)" 0 "$(aws events put-events --entries "file://$T/entradas.json" --profile finanzas --query FailedEntryCount --output text)"
done
esperar_evaluaciones 5 90 || true

echo "4. Borrar y volver a crear el presupuesto en el mismo mes no repite el aviso"
pedir borrar DELETE "$RUTA" -H 'If-Match: "3"'
comprobar "DELETE del presupuesto" 204 "$(estado borrar)"
sleep 1.1
definir recrear 2000 "If-None-Match: *"
comprobar "volver a crearlo" 201 "$(estado recrear)"
gasto_de_ocio "${TXS[3]}"   # 60,00 €
esperar_evaluaciones 6 90 || true
comprobar "marcas de aviso al final" 1 "$(marcas)"
comprobar "ejecuciones que enviaron un aviso (logs)" 1 "$(avisos_en_logs)"

echo "5. Cada suscripción del tema solo recibe los avisos de una persona"
# Es el único control que impide que alguien reciba los avisos de otra (ADR 0022, D1): toda
# suscripción confirmada debe tener una filter policy con exactamente un usuarioId y alcance
# MessageAttributes. Las pendientes de confirmar no reciben nada (y no tienen ARN que leer).
TEMA="arn:aws:sns:eu-south-2:211107604348:finanzas-avisos"
pendientes=0
for suscripcion in $(aws sns list-subscriptions-by-topic --topic-arn "$TEMA" --profile finanzas --query 'Subscriptions[].SubscriptionArn' --output text); do
  if [ "$suscripcion" = "PendingConfirmation" ]; then pendientes=$((pendientes + 1)); continue; fi
  aws sns get-subscription-attributes --subscription-arn "$suscripcion" --profile finanzas \
    --query 'Attributes.[FilterPolicy,FilterPolicyScope]' --output text > "$T/filtro.txt"
  filtro="$(cut -f1 "$T/filtro.txt")"
  alcance="$(cut -f2 "$T/filtro.txt")"
  valores="$(jq -r 'if (.usuarioId | type) == "array" and (keys == ["usuarioId"]) then (.usuarioId | length) else "mal" end' <<< "$filtro" 2>/dev/null || echo mal)"
  comprobar "filtro de la suscripción ${suscripcion##*:}" "1 MessageAttributes" "$valores $alcance"
done
echo "        ($pendientes pendientes de confirmar)"

echo "6. La cola de fallidos sigue vacía"
URL_COLA="$(aws sqs get-queue-url --queue-name "$COLA" --profile finanzas --query QueueUrl --output text)"
comprobar "$COLA" 0 "$(aws sqs get-queue-attributes --queue-url "$URL_COLA" --attribute-names ApproximateNumberOfMessages --profile finanzas --query 'Attributes.ApproximateNumberOfMessages' --output text)"

terminar
