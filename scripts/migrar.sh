#!/usr/bin/env bash
# Aplica las migraciones pendientes de la tabla de datos (CLAUDE.md 3.4, ADR 0006).
#
#   scripts/migrar.sh             aplica las pendientes, en orden
#   scripts/migrar.sh --simular   solo las lista
#
# Variables: TABLA_DATOS (por defecto, finanzas-datos).
set -euo pipefail

# Siempre el perfil del proyecto. El guardián exige --profile finanzas en cada comando aws,
# pero no ve lo que hace Python por dentro: aquí se fija para boto3.
export AWS_PROFILE=finanzas
# En boto3, las claves en variables de entorno ganan al perfil: se quitan para que no
# se cuele otra identidad (u otra cuenta) sin avisar.
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
export TABLA_DATOS="${TABLA_DATOS:-finanzas-datos}"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python="$raiz/backend/.venv/bin/python"
[ -x "$python" ] || { echo "Falta backend/.venv: ejecuta 'make instalar'." >&2; exit 1; }

# La región sale del perfil (ADR 0003), no de lo que haya en el entorno.
AWS_REGION="$(aws configure get region --profile finanzas)" || true
[ -n "$AWS_REGION" ] || { echo "El perfil finanzas no tiene región configurada." >&2; exit 1; }
export AWS_REGION

if ! identidad="$(aws sts get-caller-identity --profile finanzas --query Arn --output text 2>/dev/null)"; then
  echo "La sesión ha caducado o no hay credenciales: ejecuta 'aws login --profile finanzas'." >&2
  exit 1
fi

echo "Identidad: ${identidad##*/} · Región: $AWS_REGION · Tabla: $TABLA_DATOS"
cd "$raiz/backend"
exec "$python" -m migraciones "$@"
