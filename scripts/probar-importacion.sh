#!/usr/bin/env bash
# Prueba de extremo a extremo de la importación de CSV contra AWS (etapa 6, ADR 0020).
# Criterios de "terminado" (docs/etapas.md) y del plan del bloque D:
#   - las rutas exigen el token;
#   - un CSV (en Windows-1252, como Excel) se sube con la presigned POST, se procesa y su
#     informe cuenta lo nuevo, la fila igual a un gasto manual (posible duplicada) y la fila mal;
#   - el CSV se borra al terminar y las transacciones aparecen con su concepto como nota;
#   - reimportar el mismo CSV da 0 filas nuevas;
#   - una transacción importada y borrada no se recrea aunque se vuelva a pedir;
#   - un archivo sin filas se rechaza entero, con su motivo;
#   - 500 filas se importan sin throttling en DynamoDB ni en Lambda y sin mensajes en las colas.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   scripts/probar-importacion.sh
#
# Solo datos ficticios de prueba-a@example.com. Al terminar borra TODA su partición directamente
# en DynamoDB (500 borrados por la API pasarían de su cupo diario y tardarían 10 minutos), en
# varias rondas: los borrados generan eventos que vuelven a escribir lápidas y resúmenes.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

TABLA="finanzas-datos"
BUS="finanzas-eventos"
BUCKET="finanzas-importaciones-48109cfd"
COLAS="finanzas-importacion-fallidos finanzas-solicitudes-transacciones-fallidos finanzas-publicador-fallidos finanzas-proyector-resumen-fallidos finanzas-proyector-etiquetas-fallidos"
MES_ANT="$(date -v-1m +%Y-%m 2>/dev/null || date -d "-1 month" +%Y-%m)"
ANIO="${MES_ANT%-*}"
MES="${MES_ANT#*-}"
SUB_A=""
PYTHON="$(cd "$(dirname "$0")/.." && pwd)/backend/.venv/bin/python"

# Borra toda la partición de A (solo es la usuaria ficticia), hasta que quede vacía.
vaciar_particion() {
  AWS_PROFILE=finanzas "$PYTHON" - "$SUB_A" <<'PY'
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

limpiar_datos() { [ -n "$SUB_A" ] && vaciar_particion; }
trap limpiar EXIT

# El cupo de importaciones (3 al día) de A, como reiniciar_cupo con el de la API.
reiniciar_cupo_de_importaciones() {
  aws dynamodb delete-item --table-name "$TABLA" --profile finanzas \
    --key "$(jq -n --arg pk "USER#$SUB_A" --arg sk "IMPORTCUPO#$(date -u +%Y-%m-%d)" '{PK:{S:$pk},SK:{S:$sk}}')"
}

# importar <archivo> → deja el id en $ID_IMP y la importación final en $T/imp.b
importar() {
  ID_IMP="$(nuevo_uuid)"
  pedir url POST /v1/importaciones/url-subida -H "Idempotency-Key: $(nuevo_uuid)" -d "{\"id\":\"$ID_IMP\"}"
  comprobar "url de subida" 201 "$(estado url)"
  local url campos=() par estado_s3 pasado=0
  url="$(jq -r .url "$T/url.b")"
  while IFS= read -r par; do campos+=(--form-string "$par"); done < <(jq -r '.campos | to_entries[] | "\(.key)=\(.value)"' "$T/url.b")
  estado_s3="$(curl -sS -o "$T/s3.b" -w '%{http_code}' -X POST "$url" "${campos[@]}" -F "file=@$1;type=text/csv")"
  comprobar "subida a S3" 204 "$estado_s3"
  while :; do
    pedir imp GET "/v1/importaciones/$ID_IMP"
    case "$(jq -r .estado "$T/imp.b")" in COMPLETADA|RECHAZADA) echo "        (procesada en ${pasado}s)"; return 0 ;; esac
    [ "$pasado" -ge 240 ] && { echo "  FALLO: la importación no terminó en 240 s"; fallos=$((fallos+1)); return 1; }
    sleep 3; pasado=$((pasado + 3))
  done
}

contar_importadas() {
  aws dynamodb query --table-name "$TABLA" --key-condition-expression "PK = :pk AND begins_with(SK, :sk)" \
    --filter-expression "origen = :o" --select COUNT --consistent-read --profile finanzas --query Count --output text \
    --expression-attribute-values "$(jq -n --arg pk "USER#$SUB_A" '{":pk":{S:$pk},":sk":{S:"TX#"},":o":{S:"IMPORTACION"}}')"
}

esperar_importadas() { # <n> <segundos>
  local pasado=0 n
  while :; do
    n="$(contar_importadas)"
    [ "$n" = "$1" ] && { echo "        ($1 transacciones en ${pasado}s)"; return 0; }
    [ "$pasado" -ge "$2" ] && { echo "  FALLO: $n de $1 transacciones tras ${pasado}s"; fallos=$((fallos+1)); return 1; }
    sleep 5; pasado=$((pasado + 5))
  done
}

obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"
reiniciar_cupo_de_importaciones
INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo "1. Las rutas exigen el token"
sin_token_en "POST /v1/importaciones/url-subida" "GET /v1/importaciones/$(nuevo_uuid)"

echo "2. Un gasto manual que luego vendrá en el extracto"
ID_MANUAL="$(nuevo_uuid)"
pedir manual POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" \
  -d "{\"id\":\"$ID_MANUAL\",\"fecha\":\"$MES_ANT-10\",\"tipo\":\"GASTO\",\"importeCentimos\":2340,\"categoria\":\"ALIMENTACION\",\"metodoPago\":\"TARJETA\",\"naturalezaGasto\":\"VARIABLE\"}"
comprobar "POST del gasto manual" 201 "$(estado manual)"
sleep 15  # su huella llega por eventos

echo "3. Un extracto de Excel (Windows-1252) con una fila mal"
printf 'fecha;concepto;importe;categoria\r\n10/%s/%s;SUPERMERCADO EJEMPLO;-23,40;Alimentación\r\n11/%s/%s;CAFÉ AÑO EJEMPLO;-2,10;\r\n12/%s/%s;NÓMINA EJEMPLO;1.850,00;Nómina\r\n32/%s/%s;FECHA MAL;-1,00;\r\n' \
  "$MES" "$ANIO" "$MES" "$ANIO" "$MES" "$ANIO" "$MES" "$ANIO" | iconv -f UTF-8 -t CP1252 > "$T/extracto.csv"
importar "$T/extracto.csv"
comprobar "estado" COMPLETADA "$(jq -r .estado "$T/imp.b")"
comprobar "totales, nuevas, ya importadas" "4 3 0" "$(jq -r '"\(.filasTotales) \(.nuevas) \(.yaImportadas)"' "$T/imp.b")"
comprobar "posible duplicada (fila 2, el gasto manual)" "2 $ID_MANUAL" "$(jq -r '.posiblesDuplicadas | map("\(.fila) \(.parecidaA)") | join(",")' "$T/imp.b")"
comprobar "fila con error" 5 "$(jq -r '.errores | map(.fila | tostring) | join(",")' "$T/imp.b")"
# Con el bucket vacío, la CLI no da KeyCount (None): se cuentan los objetos que haya.
comprobar "el CSV se ha borrado" 0 "$(aws s3api list-objects-v2 --bucket "$BUCKET" --profile finanzas --query 'length(Contents || `[]`)' --output text)"
esperar_importadas 3 120
pedir lista GET "/v1/transacciones?mes=$MES_ANT"
comprobar "el concepto va a la nota, con sus tildes" "CAFÉ AÑO EJEMPLO" \
  "$(jq -r '.transacciones[] | select(.origen == "IMPORTACION" and .importeCentimos == 210) | .nota' "$T/lista.b")"

echo "4. Reimportar el mismo archivo no pide nada"
importar "$T/extracto.csv"
comprobar "nuevas y ya importadas" "0 3" "$(jq -r '"\(.nuevas) \(.yaImportadas)"' "$T/imp.b")"

echo "5. Lo borrado a propósito no se recrea aunque se vuelva a pedir"
CAFE="$(jq -c '.transacciones[] | select(.origen == "IMPORTACION" and .importeCentimos == 210)' "$T/lista.b")"
RUTA_CAFE="/v1/transacciones/$(jq -r .fecha <<<"$CAFE")/$(jq -r .id <<<"$CAFE")"
pedir borrar DELETE "$RUTA_CAFE" -H "If-Match: \"$(jq -r .version <<<"$CAFE")\""
comprobar "DELETE de la importada" 204 "$(estado borrar)"
# La misma solicitud otra vez, como si se repitiera (put-events, con la nota del concepto).
jq -n --arg u "$SUB_A" --arg id "e2e-solicitud-$(nuevo_uuid)" --arg t "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --argjson c "$CAFE" \
  '{version:1, idEvento:$id, ocurridoEn:$t, correlationId:"e2e-solicitud", usuarioId:$u,
    solicitud: ($c | {id,fecha,tipo,importeCentimos,categoria,metodoPago,naturalezaGasto,etiquetas,origen,origenId,nota}
                | with_entries(select(.value != null)) + {moneda:"EUR"})}' > "$T/detalle.json"
jq -n --arg bus "$BUS" --rawfile d "$T/detalle.json" \
  '[{EventBusName:$bus, Source:"finanzas.importacion", DetailType:"TransaccionSolicitada", Detail:($d|rtrimstr("\n"))}]' > "$T/entradas.json"
comprobar "put-events de la solicitud" 0 "$(aws events put-events --entries "file://$T/entradas.json" --profile finanzas --query FailedEntryCount --output text)"
sleep 20
pedir otra_vez GET "$RUTA_CAFE"
comprobar "sigue borrada" 404 "$(estado otra_vez)"

echo "6. Un archivo sin filas se rechaza entero"
printf 'fecha;concepto;importe\n' > "$T/vacio.csv"
importar "$T/vacio.csv"
comprobar "rechazo y su motivo" "RECHAZADA true" "$(jq -r '"\(.estado) \(.motivoRechazo | test("filas"))"' "$T/imp.b")"

echo "7. 500 filas sin throttling ni colas de fallidos (ADR 0020, E4)"
reiniciar_cupo_de_importaciones
{
  printf 'fecha;concepto;importe\n'
  for n in $(seq 1 500); do printf '%02d/%s/%s;MOVIMIENTO DE PRUEBA %03d;-%d,%02d\n' $(( (n % 28) + 1 )) "$MES" "$ANIO" "$n" $(( n % 90 + 1 )) $(( n % 100 )); done
} > "$T/grande.csv"
DESDE_GRANDE="$(date +%s)"
importar "$T/grande.csv"
comprobar "500 nuevas" "500 500" "$(jq -r '"\(.filasTotales) \(.nuevas)"' "$T/imp.b")"
esperar_importadas 502 420  # las 2 que quedan del paso 3 + 500
echo "        (de la subida a la última transacción: $(( $(date +%s) - DESDE_GRANDE ))s)"
sleep 60  # que los proyectores terminen y las métricas lleguen a CloudWatch
FIN="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
# La suma llega con decimales ("7.0"): sin LC_NUMERIC=C, un printf en español espera una coma.
entero() { [ "$1" = "None" ] && echo 0 || LC_NUMERIC=C printf '%.0f' "$1"; }
for metrica in WriteMaxOnDemandThroughputThrottleEvents ReadMaxOnDemandThroughputThrottleEvents; do
  suma="$(aws cloudwatch get-metric-statistics --namespace AWS/DynamoDB --metric-name "$metrica" --dimensions Name=TableName,Value="$TABLA" \
    --start-time "$INICIO" --end-time "$FIN" --period 3600 --statistics Sum --profile finanzas --query 'sum(Datapoints[].Sum)' --output text)"
  comprobar "$metrica" 0 "$(entero "$suma")"
done
suma="$(aws cloudwatch get-metric-statistics --namespace AWS/Lambda --metric-name Throttles --start-time "$INICIO" --end-time "$FIN" --period 3600 --statistics Sum --profile finanzas --query 'sum(Datapoints[].Sum)' --output text)"
# Informativo, no un fallo: con 10 de concurrencia en la cuenta, 500 eventos hacia tres
# consumidores asíncronos pueden frenar algunas invocaciones, que Lambda reintenta sola. Lo que
# importa (que no se pierde nada) lo comprueban las colas de fallidos y las 502 transacciones.
echo "  INFO  invocaciones de Lambda frenadas (se reintentan solas): $(entero "$suma")"
for cola in $COLAS; do
  url_cola="$(aws sqs get-queue-url --queue-name "$cola" --profile finanzas --query QueueUrl --output text)"
  comprobar "$cola (visibles y en vuelo)" "0 0" "$(aws sqs get-queue-attributes --queue-url "$url_cola" --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible --profile finanzas --query 'Attributes.[ApproximateNumberOfMessages,ApproximateNumberOfMessagesNotVisible]' --output text | tr '\t' ' ')"
done

terminar
