#!/usr/bin/env bash
# Comprueba la deriva de código de las Lambdas (mejora 04, H-04; ADR 0035, §8): que cada una
# ejecuta exactamente el código del repositorio.
#
#   scripts/comprobar-deriva.sh                  empaqueta los 10 zips y compara (29 Lambdas)
#   scripts/comprobar-deriva.sh --sin-empaquetar compara con los zips que ya hay en dist/
#
# Cómo: el zip de cada contexto es reproducible (scripts/empaquetar-lambda.sh, ADR 0010), así que
# su SHA-256 en base64 debe ser igual al CodeSha256 que Lambda guarda de lo desplegado. Un valor
# distinto es deriva: lo desplegado no es lo que hay en la rama actual (pasó en la etapa 9 con el
# publicador y en la auditoría de la mejora 04 con 19 Lambdas).
#
# Solo lee AWS (list-functions y get-function-configuration); escribe solo en dist/. También
# avisa si hay una Lambda finanzas-* que no está en la tabla de abajo o si falta alguna.
# Necesita la AWS CLI con sesión vigente (aws login --profile finanzas) y openssl.
# Termina con error si hay deriva o si la tabla no coincide con las Lambdas de la cuenta.
set -euo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$raiz"

# Cada Lambda con el zip que ejecuta (docs/arquitectura.md). El de plataforma lleva el
# publicador y los dos triggers de Cognito del alta (ADR 0015 y 0030).
FUNCIONES=(
  finanzas-transacciones-api:transacciones
  finanzas-solicitudes-transacciones:transacciones
  finanzas-informes-api:informes
  finanzas-proyector-resumen:informes
  finanzas-proyector-etiquetas:informes
  finanzas-plantillas-api:plantillas
  finanzas-contador-usos-plantillas:plantillas
  finanzas-importacion-api:importacion
  finanzas-procesador-importacion:importacion
  finanzas-proyector-huellas-importacion:importacion
  finanzas-presupuestos-api:presupuestos
  finanzas-alertas-presupuesto:presupuestos
  finanzas-recurrentes-api:recurrentes
  finanzas-ejecutor-recurrentes:recurrentes
  finanzas-tickets-api:tickets
  finanzas-procesador-tickets:tickets
  finanzas-tickets-eventos:tickets
  finanzas-copia-resumen-ia:resumen_ia
  finanzas-generador-resumen-ia:resumen_ia
  finanzas-publicador-eventos:plataforma
  finanzas-pre-registro:plataforma
  finanzas-tras-confirmar:plataforma
  finanzas-portabilidad-api:portabilidad
  finanzas-portabilidad-archivos:portabilidad
  finanzas-portabilidad-eventos:portabilidad
  finanzas-transacciones-portabilidad:transacciones
  finanzas-plantillas-portabilidad:plantillas
  finanzas-presupuestos-portabilidad:presupuestos
  finanzas-recurrentes-portabilidad:recurrentes
)
CONTEXTOS=(transacciones informes plantillas importacion presupuestos recurrentes tickets resumen_ia portabilidad plataforma)

if [ "${1:-}" != "--sin-empaquetar" ]; then
  echo "Empaquetando los ${#CONTEXTOS[@]} zips (reproducibles, con prueba de humo)..."
  for contexto in "${CONTEXTOS[@]}"; do
    scripts/empaquetar-lambda.sh "$contexto" >/dev/null
  done
fi

problemas=0

# La tabla de arriba frente a las Lambdas finanzas-* que hay de verdad en la cuenta.
reales=$(aws lambda list-functions --profile finanzas --query "Functions[].FunctionName" --output text \
  | tr '\t' '\n' | grep '^finanzas-' | sort) || true
if [ -z "$reales" ]; then
  echo "No he podido listar las Lambdas finanzas-* (¿sesión caducada? aws login --profile finanzas)." >&2
  exit 1
fi
esperadas=$(printf '%s\n' "${FUNCIONES[@]}" | cut -d: -f1 | sort)
while IFS= read -r nombre; do
  [ -n "$nombre" ] || continue
  echo "  AVISO  $nombre está en la cuenta pero no en este script"; problemas=$((problemas + 1))
done < <(comm -23 <(printf '%s\n' "$reales") <(printf '%s\n' "$esperadas"))
while IFS= read -r nombre; do
  [ -n "$nombre" ] || continue
  echo "  AVISO  $nombre está en este script pero no en la cuenta"; problemas=$((problemas + 1))
done < <(comm -13 <(printf '%s\n' "$reales") <(printf '%s\n' "$esperadas"))

iguales=0
for par in "${FUNCIONES[@]}"; do
  funcion="${par%%:*}"
  contexto="${par##*:}"
  zip="dist/${contexto}.zip"
  if [ ! -f "$zip" ]; then
    echo "  FALTA  $zip (ejecuta sin --sin-empaquetar)"; problemas=$((problemas + 1)); continue
  fi
  local_sha=$(openssl dgst -sha256 -binary "$zip" | base64)
  desplegado=$(aws lambda get-function-configuration --function-name "$funcion" --profile finanzas \
    --query CodeSha256 --output text 2>/dev/null || echo "?")
  if [ "$local_sha" = "$desplegado" ]; then
    iguales=$((iguales + 1))
  else
    echo "  DERIVA $funcion: desplegado $desplegado, repositorio $local_sha ($contexto)"
    problemas=$((problemas + 1))
  fi
done

echo
echo "Coinciden con el repositorio: $iguales de ${#FUNCIONES[@]}"
[ "$problemas" -eq 0 ] || { echo "Hay $problemas problema(s): revisa la lista de arriba." >&2; exit 1; }
