#!/usr/bin/env bash
# Reconcilia informes con transacciones (mantenimiento 02; ADR 0017, "Reconciliación").
#
#   scripts/reconciliar-informes.sh             simula: cuenta lo que sobra y lo que falta
#   scripts/reconciliar-informes.sh --aplicar   lo muestra, pide [s/N] y lo corrige
#
# Cuándo: si la cola finanzas-publicador-fallidos recibe un mensaje, si se sospecha que un
# informe no cuadra con los movimientos, o tras restaurar una copia de la tabla. Se puede
# ejecutar tantas veces como haga falta: lo que ya está bien no cambia.
#
# Variables: TABLA_DATOS (por defecto, finanzas-datos) y CUENTA_AWS_ESPERADA (en tu terminal,
# nunca en el repositorio), como scripts/migrar.sh.
set -euo pipefail

# Siempre el perfil del proyecto. El guardián exige --profile finanzas en cada comando aws,
# pero no ve lo que hace Python por dentro: aquí se fija para boto3.
export AWS_PROFILE=finanzas
# Variables que harían que boto3 usara otra identidad, otra cuenta u otro destino sin que
# la comprobación de la CLI lo notara: las claves sueltas ganan al perfil, un rol por web
# identity también, y un endpoint propio (p. ej. un DynamoDB Local olvidado) desvía las
# llamadas.
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN \
  AWS_ROLE_ARN AWS_WEB_IDENTITY_TOKEN_FILE AWS_ROLE_SESSION_NAME \
  AWS_ENDPOINT_URL AWS_ENDPOINT_URL_DYNAMODB AWS_ENDPOINT_URL_STS
export TABLA_DATOS="${TABLA_DATOS:-finanzas-datos}"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python="$raiz/backend/.venv/bin/python"
[ -x "$python" ] || { echo "Falta backend/.venv: ejecuta 'make instalar'." >&2; exit 1; }

# La región sale del perfil (ADR 0003), no de lo que haya en el entorno. Python la recibe
# en AWS_REGION y se la pasa a boto3 de forma explícita (boto3 no lee AWS_REGION fuera de
# Lambda). AWS_DEFAULT_REGION se fija igual por si algo usa boto3 sin pasarle la región.
AWS_REGION="$(aws configure get region --profile finanzas)" || true
[ -n "$AWS_REGION" ] || { echo "El perfil finanzas no tiene región configurada." >&2; exit 1; }
export AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION"

if ! identidad="$(aws sts get-caller-identity --profile finanzas --query Arn --output text 2>/dev/null)"; then
  echo "La sesión ha caducado o no hay credenciales: ejecuta 'aws login --profile finanzas'." >&2
  exit 1
fi

# La cuenta y la región que se van a usar las imprime Python, con la sesión de boto3 real.
echo "Identidad: ${identidad##*/}"
cd "$raiz/backend"
exec "$python" -m migraciones.reconciliar_informes "$@"
