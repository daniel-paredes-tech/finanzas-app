#!/usr/bin/env bash
# Prueba de extremo a extremo de la portabilidad de datos contra AWS (mejora 05, ADR 0036,
# plan docs/v2/05-exportar-datos.md, sección 12.5). Comprueba, contra la API real:
#   - las 5 rutas exigen el token y una persona no ve las exportaciones ni importaciones de otra;
#   - exportar desde prueba-a (202 con Location, la misma Idempotency-Key no gasta cupo, LISTA,
#     descarga del ZIP con la URL firmada de 15 min) y abrir el ZIP: datos.json válido contra
#     contratos/portabilidad/archivo.v1.json, transacciones.csv con su cabecera y el sub de A en
#     ningún byte;
#   - importar ese ZIP en prueba-b (presigned POST, BORRADOR con su resumen, confirmar dos veces
#     con la misma clave, COMPLETADA) y que B quede con los mismos datos y los mismos resúmenes
#     mensuales que A;
#   - reimportar el mismo ZIP no duplica nada;
#   - los rechazos (sin datos.json, JSON inválido, campo de más) con su motivo fijo, y los más
#     de 5 MB, que rechaza S3;
#   - el cupo de 3 exportaciones al día (la 4.ª da 429 con Retry-After);
#   - sin avisos de presupuesto nuevos por lo importado (D4) y colas de fallidos sin mensajes nuevos.
#
#   API_URL=https://<api-id>.execute-api.eu-south-2.amazonaws.com \
#   COGNITO_USER_POOL_ID=<id-del-pool> COGNITO_CLIENTE_PRUEBAS_ID=<id-de-finanzas-pruebas> \
#   AWS_PROFILE=finanzas scripts/probar-portabilidad.sh
#
# Antes de ejecutarla: las cuentas prueba-a@example.com y prueba-b@example.com deben existir en el
# pool (sin email), la sesión de aws debe estar vigente y el entorno Python de backend/.venv debe
# tener jsonschema y referencing (los usa para validar datos.json). Dura unos 12 a 15 minutos.
#
# Solo datos ficticios. Nunca imprime tokens, contraseñas, URLs firmadas ni contenido financiero:
# lo que se compara (transacciones, plantillas, resúmenes) se compara por huella, y solo salen
# recuentos. Al terminar, pase lo que pase, borra las particiones de A y de B en DynamoDB (con
# los ítems de cupo PORTCUPO# y los de informes) y sus objetos del bucket de portabilidad. No
# borra las cuentas de Cognito: eso lo hace el usuario con scripts/borrar-usuario.sh --confirmar.
set -uo pipefail
# shellcheck source=lib/pruebas-e2e.sh
source "$(dirname "$0")/lib/pruebas-e2e.sh"

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
TABLA="finanzas-datos"
BUCKET="finanzas-portabilidad-5b8e2c71"
GRUPO_AVISOS="/aws/lambda/finanzas-alertas-presupuesto"
COLAS="finanzas-portabilidad-fallidos finanzas-transacciones-portabilidad-fallidos finanzas-plantillas-portabilidad-fallidos finanzas-presupuestos-portabilidad-fallidos finanzas-recurrentes-portabilidad-fallidos finanzas-solicitudes-transacciones-fallidos finanzas-publicador-fallidos finanzas-proyector-resumen-fallidos finanzas-alertas-presupuesto-fallidos"
TAMANO_MAXIMO=5242880
HOY="$(date +%Y-%m-%d)"
MES="${HOY%-*}"
MES_ANT="$(date -v1d -v-1m +%Y-%m 2>/dev/null || date -d "$MES-01 -1 month" +%Y-%m)"
DIA=$((10#${HOY##*-}))
DIA_RECURRENTE=$(( (DIA + 9) % 28 + 1 ))   # nunca hoy ni mañana: el cron diario no lo genera durante la prueba
CABECERA_CSV="fecha;tipo;importe;categoria;metodo;naturaleza;concepto;etiquetas;origen"
INICIO_MS="$(($(date +%s) * 1000))"
SUB_A=""
SUB_B=""
ID_IMP=""
CODIGO_S3=""
total=0

# La biblioteca solo cuenta fallos; aquí también el total, para el "N/M" final.
comprobar() { # descripción, esperado, obtenido
  total=$((total+1))
  if [ "$2" == "$3" ]; then echo "  OK    $1 -> $3"; else echo "  FALLO $1 -> esperado $2, obtenido $3"; fallos=$((fallos+1)); fi
}
fallo() { total=$((total+1)); fallos=$((fallos+1)); echo "  FALLO $1"; }

[ -x "$PYTHON" ] || { echo "Falta $PYTHON (el entorno de backend/.venv)." >&2; exit 1; }
mkdir -p "$T/py" "$T/descargas"

limpiar_datos() {
  local sub
  for sub in "$SUB_A" "$SUB_B"; do
    [ -n "$sub" ] && { aws s3 rm "s3://$BUCKET/$sub/" --recursive --profile finanzas >/dev/null || true; }
  done
  [ -n "$SUB_A" ] && vaciar_particion "$SUB_A"
  [ -n "$SUB_B" ] && vaciar_particion "$SUB_B"
  for sub in "$SUB_A" "$SUB_B"; do
    [ -n "$sub" ] && { aws s3 rm "s3://$BUCKET/$sub/" --recursive --profile finanzas >/dev/null || true; }
  done
  echo "  (limpieza: particiones de A y B vaciadas y sus objetos borrados del bucket de portabilidad)"
}
trap limpiar EXIT

# --- Utilidades --------------------------------------------------------------------------------

huella() { shasum -a 256 | cut -c1-12; }

# esperar_hasta <descripción> <segundos> <comando...>: repite el comando cada 2 s hasta que dé éxito.
esperar_hasta() {
  local descripcion="$1" limite="$2" pasado=0
  shift 2
  while ! "$@"; do
    if [ "$pasado" -ge "$limite" ]; then fallo "$descripcion: no se cumplió en ${limite}s"; return 1; fi
    sleep 2
    pasado=$((pasado + 2))
  done
  echo "        ($descripcion: ${pasado}s)"
}

# estado_en <token> <ruta> <estado>...: éxito si el estado de la respuesta es uno de esos.
# Deja la última respuesta en $T/espera.b.
estado_en() {
  local token="$1" ruta="$2" actual e
  shift 2
  pedir_con "$token" espera GET "$ruta"
  actual="$(jq -r '.estado // empty' "$T/espera.b" 2>/dev/null)"
  for e in "$@"; do [ "$actual" = "$e" ] && return 0; done
  return 1
}

objetos_de() { # <prefijo> -> cuántos objetos hay en el bucket de portabilidad bajo ese prefijo
  aws s3api list-objects-v2 --bucket "$BUCKET" --prefix "$1" --profile finanzas --query 'length(Contents || `[]`)' --output text
}

items_con_prefijo() { # <sub> <prefijo de SK> -> cuántos ítems
  aws dynamodb query --table-name "$TABLA" --key-condition-expression "PK = :pk AND begins_with(SK, :sk)" \
    --expression-attribute-values "$(jq -n --arg pk "USER#$1" --arg sk "$2" '{":pk":{S:$pk},":sk":{S:$sk}}')" \
    --consistent-read --select COUNT --profile finanzas --query Count --output text
}

clave_de_cupo() { jq -n --arg pk "USER#$1" --arg sk "PORTCUPO#$(date -u +%Y-%m-%d)" '{PK:{S:$pk},SK:{S:$sk}}'; }

reiniciar_cupo_portabilidad() { # <sub>: solo de las dos cuentas ficticias
  [ -n "$1" ] || return 0
  aws dynamodb delete-item --table-name "$TABLA" --profile finanzas --key "$(clave_de_cupo "$1")"
}

contador_de_cupo() { # <sub> <exportaciones|importaciones> -> gastado hoy (0 si no hay ítem)
  local n
  n="$(aws dynamodb get-item --table-name "$TABLA" --consistent-read --profile finanzas --key "$(clave_de_cupo "$1")" --query "Item.$2.N" --output text)"
  [ "$n" = "None" ] && n=0
  echo "$n"
}

cola_pendiente() { # <cola> -> "visibles en-vuelo" o "no-existe"
  local url
  url="$(aws sqs get-queue-url --queue-name "$1" --profile finanzas --query QueueUrl --output text 2>/dev/null)" || { echo no-existe; return; }
  aws sqs get-queue-attributes --queue-url "$url" --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible \
    --profile finanzas --query 'Attributes.[ApproximateNumberOfMessages,ApproximateNumberOfMessagesNotVisible]' --output text | tr '\t' ' '
}

avisos_en_logs() { # cuántas ejecuciones han enviado un aviso de presupuesto desde el inicio
  aws logs filter-log-events --log-group-name "$GRUPO_AVISOS" --start-time "$INICIO_MS" \
    --filter-pattern '{ $.avisosEnviados = 1 }' --profile finanzas --query 'events[].eventId' --output text | wc -w | tr -d ' '
}

# Lo que se compara entre A y B va siempre por huella: nunca sale contenido financiero.
proyeccion_tx() { # <token> <mes>
  pedir_con "$1" tx_mes GET "/v1/transacciones?mes=$2"
  jq -cS '[.transacciones[] | {id,fecha,tipo,importeCentimos,categoria,metodoPago,naturalezaGasto,etiquetas,nota,origen,origenId}] | sort_by(.id)' "$T/tx_mes.b"
}
todas_las_tx() { proyeccion_tx "$1" "$MES_ANT"; proyeccion_tx "$1" "$MES"; }
proyeccion_plantillas() {
  pedir_con "$1" pl_lista GET /v1/plantillas
  jq -cS '[.plantillas[] | {id,nombre,tipo,importeCentimos,categoria,metodoPago,naturalezaGasto,etiquetas,orden}] | sort_by(.id)' "$T/pl_lista.b"
}
proyeccion_presupuestos() {
  pedir_con "$1" pr_lista GET /v1/presupuestos
  jq -cS '[.presupuestos[] | {categoria,limiteMensualCentimos}] | sort_by(.categoria)' "$T/pr_lista.b"
}
proyeccion_recurrentes() {
  pedir_con "$1" rec_lista GET /v1/recurrentes
  jq -cS '[.recurrentes[] | {id,nombre,tipo,importeCentimos,categoria,metodoPago,naturalezaGasto,diaDelMes,activo,etiquetas}] | sort_by(.id)' "$T/rec_lista.b"
}
resumen_de() { # <token> <mes>
  pedir_con "$1" resumen GET "/v1/informes/resumen?mes=$2"
  jq -cS '{ingresos,gastos,fijos,variables,porCategoria,porMetodoPago,numTransacciones,tasaAhorroPuntosBasicos}' "$T/resumen.b"
}
resumen_tiene() { # <token> <mes> <n>
  pedir_con "$1" resumen GET "/v1/informes/resumen?mes=$2"
  [ "$(jq -r .numTransacciones "$T/resumen.b" 2>/dev/null)" = "$3" ]
}
b_tiene_las_tx_de_a() { [ "$(todas_las_tx "$TOKEN_B" | huella)" = "$HUELLA_TX_A" ]; }
b_tiene_los_resumenes_de_a() {
  [ "$(resumen_de "$TOKEN_B" "$MES_ANT" | huella)" = "$(resumen_de "$TOKEN_A" "$MES_ANT" | huella)" ] \
    && [ "$(resumen_de "$TOKEN_B" "$MES" | huella)" = "$(resumen_de "$TOKEN_A" "$MES" | huella)" ]
}
marca_de_a() { [ "$(items_con_prefijo "$SUB_A" "AVISOPRES#OCIO#$MES")" = 1 ]; }

# --- Siembra por la API pública ----------------------------------------------------------------

N_ACTUAL=0
N_ANT=0
CREADAS=0
alta_tx() { # <fecha> <tipo> <importe> <categoria> <metodo> <naturaleza o -> <nota o -> [origen origenId]
  local cuerpo
  cuerpo="$(jq -nc --arg id "$(nuevo_uuid)" --arg f "$1" --arg t "$2" --argjson i "$3" --arg c "$4" --arg m "$5" \
    --arg n "$6" --arg nota "$7" --arg o "${8:-}" --arg oid "${9:-}" \
    '{id:$id, fecha:$f, tipo:$t, importeCentimos:$i, categoria:$c, metodoPago:$m}
     + (if $n == "-" then {} else {naturalezaGasto:$n} end)
     + (if $nota == "-" then {} else {nota:$nota} end)
     + (if $o == "" then {} else {origen:$o, origenId:$oid} end)')"
  pedir alta POST /v1/transacciones -H "Idempotency-Key: $(nuevo_uuid)" -d "$cuerpo"
  if [ "$(estado alta)" = 201 ]; then
    CREADAS=$((CREADAS + 1))
    case "$1" in "$MES"-*) N_ACTUAL=$((N_ACTUAL + 1)) ;; *) N_ANT=$((N_ANT + 1)) ;; esac
  fi
  sleep 1.1
}
alta_plantilla() { # <id> <nombre> <categoria> <orden>
  pedir plantilla POST /v1/plantillas -H "Idempotency-Key: $(nuevo_uuid)" \
    -d "$(jq -nc --arg id "$1" --arg n "$2" --arg c "$3" --argjson o "$4" \
      '{id:$id,nombre:$n,tipo:"GASTO",importeCentimos:1250,categoria:$c,metodoPago:"TARJETA",naturalezaGasto:"VARIABLE",etiquetas:["#Prueba E2E"],orden:$o}')"
  comprobar "plantilla $4" 201 "$(estado plantilla)"
  sleep 1.1
}
alta_presupuesto() { # <categoria> <límite en céntimos>
  pedir presupuesto PUT "/v1/presupuestos/$1" -H "If-None-Match: *" -d "{\"limiteMensualCentimos\":$2}"
  comprobar "presupuesto de $1" 201 "$(estado presupuesto)"
  sleep 1.1
}

# --- Importar ----------------------------------------------------------------------------------

# subir <token> <archivo>: pide la URL de subida, sube el archivo con la presigned POST (el campo
# `file` el último) y deja el id en $ID_IMP y el código de S3 en $CODIGO_S3.
subir() {
  local campos=() par url_s3
  ID_IMP="$(nuevo_uuid)"
  pedir_con "$1" url POST /v1/portabilidad/importaciones/url-subida -H "Idempotency-Key: $(nuevo_uuid)" -d "{\"id\":\"$ID_IMP\"}"
  comprobar "url de subida" 201 "$(estado url)"
  url_s3="$(jq -r .url "$T/url.b")"
  while IFS= read -r par; do campos+=(--form-string "$par"); done < <(jq -r '.campos | to_entries[] | "\(.key)=\(.value)"' "$T/url.b")
  CODIGO_S3="$(curl -sS -o "$T/s3.b" -w '%{http_code}' -X POST "$url_s3" "${campos[@]}" -F "file=@$2;type=application/zip" || true)"
}

# caso_rechazado <nombre> <zip> <motivo esperado>
caso_rechazado() {
  subir "$TOKEN_B" "$2"
  comprobar "$1: subida a S3" 204 "$CODIGO_S3"
  esperar_hasta "$1: validada" 90 estado_en "$TOKEN_B" "/v1/portabilidad/importaciones/$ID_IMP" RECHAZADA BORRADOR
  comprobar "$1: estado y motivo fijo" "RECHAZADA|$3" "$(jq -r '"\(.estado)|\(.motivoRechazo)"' "$T/espera.b")"
  comprobar "$1: la subida se borra" 0 "$(objetos_de "$SUB_B/importaciones/$ID_IMP/")"
}

# --- Los dos programas de Python (ZIP) ---------------------------------------------------------

cat > "$T/py/analizar_zip.py" <<'PY'
"""Abre el ZIP exportado y cuenta lo que hay (nunca imprime contenido de la persona)."""
import csv
import io
import json
import sys
import zipfile
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ruta_zip, raiz, sub = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
contratos = raiz / "contratos"
esquemas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((contratos / "eventos").glob("*.json"))]
archivo = json.loads((contratos / "portabilidad" / "archivo.v1.json").read_text(encoding="utf-8"))
recursos = [(e["$id"], Resource.from_contents(e, default_specification=DRAFT202012)) for e in [*esquemas, archivo]]
validador = Draft202012Validator(
    {"$ref": archivo["$id"]},
    registry=Registry().with_resources(recursos),
    format_checker=Draft202012Validator.FORMAT_CHECKER,
)
with zipfile.ZipFile(ruta_zip) as z:
    nombres = sorted(z.namelist())
    contenidos = {n: z.read(n) for n in nombres}
print("entradas=" + ",".join(nombres))
datos = json.loads(contenidos.get("datos.json", b"null"))
print("valido=" + ("si" if validador.is_valid(datos) else "no"))
texto = contenidos.get("transacciones.csv", b"").decode("utf-8")
print("bom=" + ("si" if texto.startswith("\ufeff") else "no"))
filas = list(csv.reader(io.StringIO(texto.lstrip("\ufeff"), newline=""), delimiter=";"))
print("cabecera=" + (";".join(filas[0]) if filas else ""))
print("filas_csv=" + str(max(len(filas) - 1, 0)))
print("sub=" + ("si" if any(sub.encode() in c for c in contenidos.values()) else "no"))
if isinstance(datos, dict):
    print("recuento=" + " ".join(str(len(datos.get(k, []))) for k in ("transacciones", "plantillas", "presupuestos", "recurrentes")))
    avisados = [f"{p['categoria']}={p['ultimoMesAvisado']}" for p in datos.get("presupuestos", []) if "ultimoMesAvisado" in p]
    print("ultimo_mes_avisado=" + ",".join(sorted(avisados)))
PY

cat > "$T/py/fabricar_zips.py" <<'PY'
"""Fabrica tres ZIP defectuosos a partir del ZIP exportado (datos ficticios)."""
import json
import sys
import zipfile

origen, salida = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(origen) as z:
    datos = json.loads(z.read("datos.json"))


def zip_con(nombre, entradas):
    with zipfile.ZipFile(f"{salida}/{nombre}", "w", zipfile.ZIP_DEFLATED) as z:
        for entrada, contenido in entradas.items():
            z.writestr(entrada, contenido)


zip_con("sin-datos.zip", {"LEEME.txt": "no hay datos.json"})
zip_con("json-invalido.zip", {"datos.json": "{esto no es json"})
zip_con("campo-de-mas.zip", {"datos.json": json.dumps({**datos, "intruso": 1})})
# D10: un movimiento inválido (importe 0) no rechaza el archivo; se descarta y se cuenta.
malo = {**datos["transacciones"][0], "importeCentimos": 0}
zip_con("elemento-invalido.zip", {"datos.json": json.dumps({**datos, "transacciones": datos["transacciones"] + [malo]})})
PY

valor() { sed -n "s/^$1=//p" <<<"$ANALISIS"; }

# =================================================================================================
obtener_tokens
SUB_A="$(reclamos "$TOKEN_A" | jq -r .sub)"
SUB_B="$(reclamos "$TOKEN_B" | jq -r .sub)"
reiniciar_cupo_portabilidad "$SUB_A"
reiniciar_cupo_portabilidad "$SUB_B"
for cola in $COLAS; do echo "$cola $(cola_pendiente "$cola")" >> "$T/colas.antes"; done
echo "  (colas de fallidos vigiladas: $(wc -l < "$T/colas.antes" | tr -d ' '))"

echo "1. Las 5 rutas exigen el token"
sin_token_en "POST /v1/portabilidad/exportaciones" \
  "GET /v1/portabilidad/exportaciones/$(nuevo_uuid)" \
  "POST /v1/portabilidad/importaciones/url-subida" \
  "GET /v1/portabilidad/importaciones/$(nuevo_uuid)" \
  "POST /v1/portabilidad/importaciones/$(nuevo_uuid)/confirmar"
id_token_rechazado_en "/v1/portabilidad/exportaciones/$(nuevo_uuid)"

echo "2. Siembra en A (datos ficticios, solo por la API pública)"
PLANT1="$(nuevo_uuid)"
PLANT2="$(nuevo_uuid)"
alta_plantilla "$PLANT1" "Comida ficticia" RESTAURANTES 0
alta_plantilla "$PLANT2" "Compra ficticia" ALIMENTACION 1
alta_presupuesto OCIO 2000              # se superará este mes: deja la marca AVISOPRES#
alta_presupuesto ALIMENTACION 50000
pedir recurrente POST /v1/recurrentes -H "Idempotency-Key: $(nuevo_uuid)" \
  -d "$(jq -nc --arg id "$(nuevo_uuid)" --argjson d "$DIA_RECURRENTE" \
    '{id:$id,nombre:"Alquiler ficticio",tipo:"GASTO",importeCentimos:80000,categoria:"VIVIENDA",metodoPago:"TRANSFERENCIA",naturalezaGasto:"FIJO",diaDelMes:$d,activo:true}')"
comprobar "recurrente" 201 "$(estado recurrente)"
sleep 1.1
# Este mes
alta_tx "$MES-01" INGRESO 200000 NOMINA TRANSFERENCIA - "Nómina ficticia"
alta_tx "$MES-01" GASTO 60000 VIVIENDA TRANSFERENCIA FIJO -
alta_tx "$HOY" GASTO 1500 OCIO TARJETA VARIABLE "Película y palomitas, año ñ"
alta_tx "$MES-01" GASTO 1500 OCIO TARJETA VARIABLE -
alta_tx "$HOY" GASTO 2340 ALIMENTACION EFECTIVO VARIABLE -
alta_tx "$HOY" GASTO 1250 RESTAURANTES TARJETA VARIABLE - PLANTILLA "$PLANT1"
# Mes anterior (todas con día de 1 a 28)
alta_tx "$MES_ANT-01" INGRESO 200000 NOMINA TRANSFERENCIA - -
alta_tx "$MES_ANT-01" GASTO 60000 VIVIENDA TRANSFERENCIA FIJO -
alta_tx "$MES_ANT-10" GASTO 4500 ALIMENTACION TARJETA VARIABLE -
alta_tx "$MES_ANT-17" GASTO 3100 ALIMENTACION EFECTIVO VARIABLE "Cena con los amigos, ñandú"
alta_tx "$MES_ANT-20" GASTO 2890 RESTAURANTES TARJETA VARIABLE -
alta_tx "$MES_ANT-28" GASTO 5 ALIMENTACION EFECTIVO VARIABLE -
N_TX=$((N_ACTUAL + N_ANT))
comprobar "transacciones sembradas (este mes y el anterior)" "12 6 6" "$CREADAS $N_ACTUAL $N_ANT"
RECUENTO_A="$N_TX 2 2 1"

echo "3. La siembra se asienta (resúmenes recalculados y marca de aviso de A)"
esperar_hasta "resumen de $MES_ANT" 120 resumen_tiene "$TOKEN_A" "$MES_ANT" "$N_ANT"
esperar_hasta "resumen de $MES" 120 resumen_tiene "$TOKEN_A" "$MES" "$N_ACTUAL"
esperar_hasta "marca de aviso de presupuesto de A" 120 marca_de_a
sleep 15   # que el aviso de A (si lo hay) termine de registrarse antes de contarlo
AVISOS_ANTES="$(avisos_en_logs)"
HUELLA_TX_A="$(todas_las_tx "$TOKEN_A" | huella)"
HUELLA_PL_A="$(proyeccion_plantillas "$TOKEN_A" | huella)"
HUELLA_PR_A="$(proyeccion_presupuestos "$TOKEN_A" | huella)"
HUELLA_REC_A="$(proyeccion_recurrentes "$TOKEN_A" | huella)"

echo "4. Exportar desde A"
EXP_ID="$(nuevo_uuid)"
CLAVE_EXP="$(nuevo_uuid)"
RUTA_EXP="/v1/portabilidad/exportaciones/$EXP_ID"
pedir exp POST /v1/portabilidad/exportaciones -H "Idempotency-Key: $CLAVE_EXP" -d "{\"id\":\"$EXP_ID\"}"
comprobar "POST de la exportación" 202 "$(estado exp)"
comprobar "Location" "$RUTA_EXP" "$(cabecera exp location)"
comprobar "cupo de exportaciones gastado" 1 "$(contador_de_cupo "$SUB_A" exportaciones)"
cp "$T/exp.b" "$T/exp1.b"
sleep 1.1
pedir exp2 POST /v1/portabilidad/exportaciones -H "Idempotency-Key: $CLAVE_EXP" -d "{\"id\":\"$EXP_ID\"}"
comprobar "misma Idempotency-Key: 202" 202 "$(estado exp2)"
comprobar "misma Idempotency-Key: misma respuesta" "$(jq -cS . "$T/exp1.b")" "$(jq -cS . "$T/exp2.b")"
comprobar "misma Idempotency-Key: el cupo no baja" 1 "$(contador_de_cupo "$SUB_A" exportaciones)"
sleep 1.1
pedir exp3 POST /v1/portabilidad/exportaciones -H "Idempotency-Key: $(nuevo_uuid)" -d "{\"id\":\"$EXP_ID\"}"
comprobar "mismo id con otra clave" 409 "$(estado exp3)"
comprobar "el 409 tampoco gasta cupo" 1 "$(contador_de_cupo "$SUB_A" exportaciones)"
esperar_hasta "exportación lista" 120 estado_en "$TOKEN_A" "$RUTA_EXP" LISTA FALLIDA
cp "$T/espera.b" "$T/exp_lista.b"
comprobar "estado" LISTA "$(jq -r .estado "$T/exp_lista.b")"
comprobar "recuento de la exportación" "$RECUENTO_A" "$(jq -r '.recuento | "\(.transacciones) \(.plantillas) \(.presupuestos) \(.recurrentes)"' "$T/exp_lista.b")"
comprobar "tamaño del ZIP mayor que 0" si "$([ "$(jq -r '.tamanoBytes // 0' "$T/exp_lista.b")" -gt 0 ] && echo si || echo no)"
# El enlace caducado no se puede probar esperando 15 min: se comprueba el plazo con el que se firma.
URL_DESCARGA="$(jq -r '.urlDescarga // empty' "$T/exp_lista.b")"
comprobar "la URL de descarga caduca a los 900 s (X-Amz-Expires=900)" 1 "$(grep -c 'X-Amz-Expires=900' <<<"$URL_DESCARGA")"
comprobar "urlCaducaEn presente" si "$([ -n "$(jq -r '.urlCaducaEn // empty' "$T/exp_lista.b")" ] && echo si || echo no)"
CODIGO_DESCARGA="$(curl -sS -o "$T/descargas/mis-datos-finanzas.zip" -D "$T/descarga.h" -w '%{http_code}' "$URL_DESCARGA" || true)"
comprobar "descarga con la URL firmada" 200 "$CODIGO_DESCARGA"
comprobar "Content-Disposition" 'attachment; filename="mis-datos-finanzas.zip"' "$(cabecera descarga content-disposition)"
"$PYTHON" -I "$T/py/analizar_zip.py" "$T/descargas/mis-datos-finanzas.zip" "$RAIZ" "$SUB_A" > "$T/analisis.txt" || echo "  (el análisis del ZIP falló)"
ANALISIS="$(cat "$T/analisis.txt")"
comprobar "entradas del ZIP" "LEEME.txt,datos.json,transacciones.csv" "$(valor entradas)"
comprobar "datos.json válido contra archivo.v1.json" si "$(valor valido)"
comprobar "recuento de datos.json" "$RECUENTO_A" "$(valor recuento)"
comprobar "transacciones.csv: cabecera" "$CABECERA_CSV" "$(valor cabecera)"
comprobar "transacciones.csv: BOM UTF-8" si "$(valor bom)"
comprobar "transacciones.csv: una fila por transacción" "$N_TX" "$(valor filas_csv)"
comprobar "el sub de A no aparece en ningún byte del ZIP" no "$(valor sub)"
comprobar "presupuestos: ultimoMesAvisado del mes en curso (OCIO)" "OCIO=$MES" "$(valor ultimo_mes_avisado)"

echo "5. Importar en B (vacía)"
comprobar "B parte vacía (transacciones)" "[]" "$(proyeccion_tx "$TOKEN_B" "$MES")"
subir "$TOKEN_B" "$T/descargas/mis-datos-finanzas.zip"
ID_IMP1="$ID_IMP"
RUTA_IMP1="/v1/portabilidad/importaciones/$ID_IMP1"
comprobar "tamaño máximo anunciado" "$TAMANO_MAXIMO" "$(jq -r .tamanoMaximoBytes "$T/url.b")"
comprobar "subida a S3 (presigned POST)" 204 "$CODIGO_S3"
esperar_hasta "importación validada" 90 estado_en "$TOKEN_B" "$RUTA_IMP1" BORRADOR RECHAZADA
comprobar "estado" BORRADOR "$(jq -r .estado "$T/espera.b")"
comprobar "resumen: cuentas iguales a lo sembrado" "$RECUENTO_A" "$(jq -r '.resumen.recuento | "\(.transacciones) \(.plantillas) \(.presupuestos) \(.recurrentes)"' "$T/espera.b")"
comprobar "resumen: primera y última fecha" "$MES_ANT-01 $HOY" "$(jq -r '"\(.resumen.primeraFecha) \(.resumen.ultimaFecha)"' "$T/espera.b")"
comprobar "la subida se borra tras validar" 0 "$(objetos_de "$SUB_B/importaciones/$ID_IMP1/archivo.subida.zip")"
CLAVE_CONF="$(nuevo_uuid)"
pedir_con "$TOKEN_B" conf1 POST "$RUTA_IMP1/confirmar" -H "Idempotency-Key: $CLAVE_CONF"
comprobar "confirmar" 202 "$(estado conf1)"
sleep 1.1
pedir_con "$TOKEN_B" conf2 POST "$RUTA_IMP1/confirmar" -H "Idempotency-Key: $CLAVE_CONF"
comprobar "confirmar otra vez con la misma Idempotency-Key" 202 "$(estado conf2)"
comprobar "misma respuesta" "$(jq -cS . "$T/conf1.b")" "$(jq -cS . "$T/conf2.b")"
esperar_hasta "importación completada" 300 estado_en "$TOKEN_B" "$RUTA_IMP1" COMPLETADA INCOMPLETA CADUCADA
comprobar "estado" COMPLETADA "$(jq -r .estado "$T/espera.b")"
comprobar "resultados (pedidas y ya pedidas | nuevas, ya existían, no importadas por contexto)" \
  "$N_TX 0|2 0 0|2 0 0|1 0 0" \
  "$(jq -r '.resultados | "\(.transacciones.pedidas) \(.transacciones.yaPedidas)|\(.plantillas.nuevas) \(.plantillas.yaExistian) \(.plantillas.noImportadas)|\(.presupuestos.nuevas) \(.presupuestos.yaExistian) \(.presupuestos.noImportadas)|\(.recurrentes.nuevas) \(.recurrentes.yaExistian) \(.recurrentes.noImportadas)"' "$T/espera.b")"
comprobar "resultados: motivos y noImportadas presentes y vacíos (D10)" "0 0|0 0 0" \
  "$(jq -r '.resultados | "\(.transacciones.noImportadas) \(.transacciones.motivos|length)|\(.plantillas.motivos|length) \(.presupuestos.motivos|length) \(.recurrentes.motivos|length)"' "$T/espera.b")"
esperar_hasta "transacciones de B iguales a las de A" 300 b_tiene_las_tx_de_a
comprobar "transacciones de B (los dos meses) iguales a las de A" "$HUELLA_TX_A" "$(todas_las_tx "$TOKEN_B" | huella)"
comprobar "plantillas de B iguales a las de A" "$HUELLA_PL_A" "$(proyeccion_plantillas "$TOKEN_B" | huella)"
comprobar "presupuestos de B iguales a los de A" "$HUELLA_PR_A" "$(proyeccion_presupuestos "$TOKEN_B" | huella)"
comprobar "recurrente de B igual al de A" "$HUELLA_REC_A" "$(proyeccion_recurrentes "$TOKEN_B" | huella)"
esperar_hasta "resúmenes mensuales de B iguales a los de A" 240 b_tiene_los_resumenes_de_a
comprobar "resumen de $MES_ANT: movimientos de B" "$N_ANT" "$(resumen_de "$TOKEN_B" "$MES_ANT" | jq -r .numTransacciones)"
comprobar "resumen de $MES_ANT: B igual a A" "$(resumen_de "$TOKEN_A" "$MES_ANT" | huella)" "$(resumen_de "$TOKEN_B" "$MES_ANT" | huella)"
comprobar "resumen de $MES: movimientos de B" "$N_ACTUAL" "$(resumen_de "$TOKEN_B" "$MES" | jq -r .numTransacciones)"
comprobar "resumen de $MES: B igual a A" "$(resumen_de "$TOKEN_A" "$MES" | huella)" "$(resumen_de "$TOKEN_B" "$MES" | huella)"

echo "6. Aislamiento: cada persona solo ve lo suyo"
pedir_con "$TOKEN_B" b_exporta_de_a GET "$RUTA_EXP"
comprobar "B no ve la exportación de A" 404 "$(estado b_exporta_de_a)"
pedir_con "$TOKEN_A" a_importa_de_b GET "$RUTA_IMP1"
comprobar "A no ve la importación de B" 404 "$(estado a_importa_de_b)"
pedir_con "$TOKEN_A" a_confirma_de_b POST "$RUTA_IMP1/confirmar" -H "Idempotency-Key: $(nuevo_uuid)"
comprobar "A no confirma la importación de B" 404 "$(estado a_confirma_de_b)"

echo "7. Reimportar el mismo ZIP en B no duplica nada"
subir "$TOKEN_B" "$T/descargas/mis-datos-finanzas.zip"
ID_IMP2="$ID_IMP"
RUTA_IMP2="/v1/portabilidad/importaciones/$ID_IMP2"
comprobar "subida a S3" 204 "$CODIGO_S3"
esperar_hasta "reimportación validada" 90 estado_en "$TOKEN_B" "$RUTA_IMP2" BORRADOR RECHAZADA
comprobar "estado" BORRADOR "$(jq -r .estado "$T/espera.b")"
pedir_con "$TOKEN_B" conf3 POST "$RUTA_IMP2/confirmar" -H "Idempotency-Key: $(nuevo_uuid)"
comprobar "confirmar" 202 "$(estado conf3)"
esperar_hasta "reimportación completada" 300 estado_en "$TOKEN_B" "$RUTA_IMP2" COMPLETADA INCOMPLETA CADUCADA
comprobar "estado" COMPLETADA "$(jq -r .estado "$T/espera.b")"
comprobar "resultados: 0 nuevas, todo ya existía o ya pedido" \
  "0 $N_TX|0 2 0|0 2 0|0 1 0" \
  "$(jq -r '.resultados | "\(.transacciones.pedidas) \(.transacciones.yaPedidas)|\(.plantillas.nuevas) \(.plantillas.yaExistian) \(.plantillas.noImportadas)|\(.presupuestos.nuevas) \(.presupuestos.yaExistian) \(.presupuestos.noImportadas)|\(.recurrentes.nuevas) \(.recurrentes.yaExistian) \(.recurrentes.noImportadas)"' "$T/espera.b")"
sleep 30   # por si alguna transacción duplicada llegara por la cola
comprobar "transacciones de B no cambian" "$HUELLA_TX_A" "$(todas_las_tx "$TOKEN_B" | huella)"
comprobar "plantillas de B no cambian" "$HUELLA_PL_A" "$(proyeccion_plantillas "$TOKEN_B" | huella)"
comprobar "presupuestos de B no cambian" "$HUELLA_PR_A" "$(proyeccion_presupuestos "$TOKEN_B" | huella)"
comprobar "recurrentes de B no cambian" "$HUELLA_REC_A" "$(proyeccion_recurrentes "$TOKEN_B" | huella)"
comprobar "resumen de $MES: movimientos de B" "$N_ACTUAL" "$(resumen_de "$TOKEN_B" "$MES" | jq -r .numTransacciones)"
comprobar "resumen de $MES_ANT: movimientos de B" "$N_ANT" "$(resumen_de "$TOKEN_B" "$MES_ANT" | jq -r .numTransacciones)"

echo "8. Archivos que se rechazan"
"$PYTHON" -I "$T/py/fabricar_zips.py" "$T/descargas/mis-datos-finanzas.zip" "$T/descargas" || echo "  (no se pudieron fabricar los ZIP defectuosos)"
reiniciar_cupo_portabilidad "$SUB_B"   # B ya ha gastado 2 de 3 importaciones al día
caso_rechazado "sin datos.json" "$T/descargas/sin-datos.zip" "El ZIP no contiene datos.json."
caso_rechazado "datos.json no es JSON" "$T/descargas/json-invalido.zip" "datos.json no es un JSON válido."
caso_rechazado "campo de más en datos.json" "$T/descargas/campo-de-mas.zip" "El archivo no tiene la estructura de un archivo de finanzas-app."
reiniciar_cupo_portabilidad "$SUB_B"
subir "$TOKEN_B" "$T/descargas/elemento-invalido.zip"
esperar_hasta "elemento inválido: validada" 90 estado_en "$TOKEN_B" "/v1/portabilidad/importaciones/$ID_IMP" RECHAZADA BORRADOR
comprobar "elemento inválido: BORRADOR con el resto y 1 descarte con su motivo (D10)" \
  "BORRADOR|$N_TX|1|datos-no-validos" \
  "$(jq -r '"\(.estado)|\(.resumen.recuento.transacciones)|\(.resumen.descartes.transacciones.noValidos)|\(.resumen.descartes.transacciones.motivos|join(","))"' "$T/espera.b")"
reiniciar_cupo_portabilidad "$SUB_B"
head -c $((TAMANO_MAXIMO + 1)) /dev/zero > "$T/descargas/grande.zip"
subir "$TOKEN_B" "$T/descargas/grande.zip"
case "$CODIGO_S3" in 400|403) RECHAZO_S3=si ;; *) RECHAZO_S3="no (HTTP $CODIGO_S3)" ;; esac
comprobar "S3 rechaza una subida de más de 5 MB (condición del POST)" si "$RECHAZO_S3"
comprobar "no se guardó nada de la subida grande" 0 "$(objetos_de "$SUB_B/importaciones/$ID_IMP/")"
pedir_con "$TOKEN_B" grande GET "/v1/portabilidad/importaciones/$ID_IMP"
comprobar "la importación sigue en ESPERANDO_ARCHIVO (pasa a RECHAZADA a los 30 min)" ESPERANDO_ARCHIVO "$(jq -r .estado "$T/grande.b")"
comprobar "los datos de B no han cambiado tras los rechazos" "$HUELLA_TX_A" "$(todas_las_tx "$TOKEN_B" | huella)"

echo "9. Cupo: la 4.ª exportación del día da 429"
for n in 2 3; do
  ID_X="$(nuevo_uuid)"
  sleep 1.1
  pedir cupo_x POST /v1/portabilidad/exportaciones -H "Idempotency-Key: $(nuevo_uuid)" -d "{\"id\":\"$ID_X\"}"
  comprobar "exportación $n del día" 202 "$(estado cupo_x)"
  # Se espera a que termine, para que no escriba en el bucket cuando ya se esté limpiando.
  esperar_hasta "exportación $n lista" 120 estado_en "$TOKEN_A" "/v1/portabilidad/exportaciones/$ID_X" LISTA FALLIDA
done
sleep 1.1
pedir cupo4 POST /v1/portabilidad/exportaciones -H "Idempotency-Key: $(nuevo_uuid)" -d "{\"id\":\"$(nuevo_uuid)\"}"
comprobar "4.ª exportación del día" 429 "$(estado cupo4)"
comprobar "tipo de problema" si "$(jq -r '(.type | endswith("cupo-agotado")) | if . then "si" else "no" end' "$T/cupo4.b")"
RETRY="$(cabecera cupo4 retry-after)"
comprobar "Retry-After en segundos (1 a 86400)" si "$([ -n "$RETRY" ] && [ "$RETRY" -ge 1 ] 2>/dev/null && [ "$RETRY" -le 86400 ] && echo si || echo no)"
comprobar "el cupo se queda en 3" 3 "$(contador_de_cupo "$SUB_A" exportaciones)"

echo "10. Sin avisos de presupuesto por lo importado (D4) y colas de fallidos vacías"
comprobar "B tiene la marca de aviso de OCIO de este mes (se importó, no se calculó)" 1 "$(items_con_prefijo "$SUB_B" "AVISOPRES#OCIO#$MES")"
comprobar "B no tiene ninguna otra marca de aviso" 1 "$(items_con_prefijo "$SUB_B" "AVISOPRES#")"
sleep 45   # que los proyectores y la Lambda de avisos terminen con todo lo importado
comprobar "avisos de presupuesto enviados desde la siembra de A (sin nuevos por B)" "$AVISOS_ANTES" "$(avisos_en_logs)"
for cola in $COLAS; do
  comprobar "$cola (visibles y en vuelo, sin mensajes nuevos)" "$(grep "^$cola " "$T/colas.antes" | cut -d' ' -f2-)" "$(cola_pendiente "$cola")"
done

echo
echo "Comprobaciones superadas: $((total - fallos))/$total (${SECONDS}s)"
[ "$fallos" -eq 0 ]
