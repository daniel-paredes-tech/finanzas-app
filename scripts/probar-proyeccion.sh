#!/usr/bin/env bash
# Prueba de extremo a extremo de la proyección y la comparativa contra AWS (etapa 6, ADR 0021):
#   - las dos rutas exigen el token;
#   - con unos movimientos ficticios de este mes y del anterior, la proyección y "cuánto puedo
#     gastar hoy" dan exactamente lo que dicen las fórmulas del ADR;
#   - la comparativa usa el mes anterior y la media de los meses con datos;
#   - un `hoy` lejano da 400.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-proyeccion.sh
#
# Solo datos ficticios de prueba-a@example.com. Al terminar borra sus transacciones y todos sus
# ítems de informes. Termina con error si falla algo.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

HOY="$(date +%Y-%m-%d)"   # la fecha local, como la enviaría el navegador
MES="${HOY%-*}"
DIA=$((10#${HOY##*-}))
DIAS_DEL_MES=$((10#$(date -j -v1d -v+1m -v-1d -f %Y-%m-%d "$HOY" +%d 2>/dev/null || date -d "$MES-01 +1 month -1 day" +%d)))
RESTANTES=$(( DIAS_DEL_MES - DIA + 1 ))
MES_ANT="$(date -j -v-1m -f %Y-%m-%d "$HOY" +%Y-%m 2>/dev/null || date -d "$HOY -1 month" +%Y-%m)"
FUTURO=""
[ "$DIA" -lt "$DIAS_DEL_MES" ] && FUTURO="$MES-$DIAS_DEL_MES"

# Las transacciones creadas, como "fecha/id", para borrarlas al final.
CREADAS=()

limpiar_datos() {
  local ruta etag
  for ruta in ${CREADAS[@]+"${CREADAS[@]}"}; do
    etag="$(curl -sS -o /dev/null -D - "$API/v1/transacciones/$ruta" -H "Authorization: Bearer $TOKEN_A" \
      | grep -i '^etag:' | cut -d' ' -f2- | tr -d '\r')"
    if [ -n "$etag" ]; then
      pedir borrar DELETE "/v1/transacciones/$ruta" -H "If-Match: $etag"
      sleep 1.1   # throttling de escrituras: 1 por segundo (ADR 0019)
    fi
  done
  echo "  (limpieza: borradas ${#CREADAS[@]} transacciones de prueba)"
}
trap limpiar EXIT

# alta <fecha> <tipo> <importe> <categoria> <metodo> [naturaleza]
alta() {
  local id cuerpo
  id="$(nuevo_uuid)"
  cuerpo="$(jq -nc --arg id "$id" --arg f "$1" --arg t "$2" --argjson i "$3" --arg c "$4" --arg m "$5" --arg n "${6:-}" \
    '{id:$id, fecha:$f, tipo:$t, importeCentimos:$i, categoria:$c, metodoPago:$m}
     + (if $n == "" then {} else {naturalezaGasto:$n} end)')"
  pedir alta POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" -d "$cuerpo"
  comprobar "alta de $2 $4 del $1" 201 "$(estado alta)"
  CREADAS+=("$1/$id")
  sleep 1.1
}

# Espera a que el resumen del mes tenga `n` movimientos: entonces los proyectores ya han escrito
# también las copias INFTX# que usa la proyección.
esperar_movimientos() { # <mes> <n>
  local pasado=0
  while :; do
    pedir resumen GET "/v1/informes/resumen?mes=$1"
    [ "$(jq -r .numTransacciones "$T/resumen.b")" = "$2" ] && { echo "        ($1: en ${pasado}s)"; return 0; }
    [ "$pasado" -ge 60 ] && return 1
    sleep 3
    pasado=$((pasado + 3))
  done
}

obtener_tokens

echo "1. Las rutas nuevas exigen el token"
sin_token_en "GET /v1/informes/proyeccion?hoy=$HOY" "GET /v1/informes/comparativa?mes=$MES"

echo "2. Movimientos ficticios (hoy es $HOY: día $DIA de $DIAS_DEL_MES)"
alta "$MES-01" INGRESO 300000 NOMINA TRANSFERENCIA
alta "$MES-01" GASTO 50000 VIVIENDA TRANSFERENCIA FIJO
alta "$HOY" GASTO 1000 OCIO TARJETA VARIABLE
N=3
FUTUROS=0
if [ -n "$FUTURO" ]; then
  alta "$FUTURO" GASTO 2500 OCIO TARJETA VARIABLE
  N=4
  FUTUROS=2500
fi
alta "$MES_ANT-01" GASTO 4000 OCIO TARJETA VARIABLE
esperar_movimientos "$MES" "$N" || echo "  FALLO: el resumen de $MES no llegó a $N movimientos"
esperar_movimientos "$MES_ANT" 1 || echo "  FALLO: el resumen de $MES_ANT no llegó a 1 movimiento"

echo "3. Proyección (ADR 0021)"
# Redondeo con el ,5 hacia arriba (positivos) y suelo para "puedo gastar".
EXTRAPOLADO=$(( (2 * 1000 * DIAS_DEL_MES + DIA) / (2 * DIA) ))
PROYECCION=$(( 50000 + EXTRAPOLADO + FUTUROS ))
PUEDO=$(( (300000 - 50000 - 1000 - FUTUROS) / RESTANTES ))
pedir proy GET "/v1/informes/proyeccion?hoy=$HOY"
comprobar "estado" 200 "$(estado proy)"
comprobar "días" "$DIAS_DEL_MES $DIA $RESTANTES" "$(jq -r '"\(.diasDelMes) \(.diasTranscurridos) \(.diasRestantes)"' "$T/proy.b")"
comprobar "ingresos, fijos, hasta hoy, futuros" "300000 50000 1000 $FUTUROS" \
  "$(jq -r '"\(.ingresos) \(.fijos) \(.variablesHastaHoy) \(.variablesFuturos)"' "$T/proy.b")"
comprobar "proyección de gastos" "$PROYECCION" "$(jq -r .proyeccionGastos "$T/proy.b")"
comprobar "puedo gastar hoy" "$PUEDO null" "$(jq -r '"\(.puedoGastarHoy) \(.motivoSinPuedoGastar)"' "$T/proy.b")"
pedir lejano GET "/v1/informes/proyeccion?hoy=2020-01-01"
comprobar "hoy lejano" "400 hoy" "$(estado lejano) $(jq -r '.errores[0].campo' "$T/lejano.b")"

echo "4. Comparativa (ADR 0021)"
pedir comp GET "/v1/informes/comparativa?mes=$MES"
comprobar "estado" 200 "$(estado comp)"
comprobar "mes anterior y meses en la media" "$MES_ANT 1" "$(jq -r '"\(.mesAnterior) \(.mesesEnLaMedia)"' "$T/comp.b")"
comprobar "gastos: actual, anterior y media" "$(( 51000 + FUTUROS )) 4000 4000" \
  "$(jq -r '.gastos | "\(.actual) \(.anterior) \(.media)"' "$T/comp.b")"
comprobar "fila de OCIO" "$(( 1000 + FUTUROS )) 4000 4000" \
  "$(jq -r '.categorias[] | select(.categoria == "OCIO") | "\(.actual) \(.anterior) \(.media)"' "$T/comp.b")"

terminar
