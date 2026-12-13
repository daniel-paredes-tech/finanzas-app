#!/usr/bin/env bash
# Borra todo lo de una persona (derecho al borrado, ADR 0027; docs/producto.md, "Privacidad").
#
#   scripts/borrar-usuario.sh <sub>               SIMULA: lista lo que hay, no borra nada
#   scripts/borrar-usuario.sh <sub> --confirmar   lo lista, pide escribir BORRAR y lo borra
#
# Qué borra, en este orden: desactiva su cuenta de Cognito y cierra sus sesiones; da de baja su
# suscripción de email a finanzas-avisos (la de filtro exacto con su sub); borra sus fotos de
# tickets y sus CSV (<sub>/ en los dos buckets); borra sus ítems USER#<sub> por rondas, hasta ver
# la tabla vacía dos veces (los proyectores escriben después de cada borrado); y borra la cuenta.
# Avisa de lo que no puede borrar por persona: colas de fallidos con mensajes y suscripciones
# compartidas, sin filtro o pendientes. finanzas-idempotencia caduca sola (24 h).
#
# El <sub> es el de Cognito (UUID). Para encontrarlo a partir del email:
#   aws cognito-idp list-users --user-pool-id <pool> --filter 'email = "<email>"' --query 'Users[].Attributes[?Name==`sub`].Value' --output text --profile finanzas
#
# Variables: CUENTA_AWS_ESPERADA (el ID de la cuenta del proyecto), definida en tu terminal y
# nunca en el repositorio, como en scripts/apagar-app.sh. Si la sesión es de otra cuenta, no
# hace nada.
set -euo pipefail

# Siempre el perfil del proyecto, también para boto3 (el guardián no ve lo que hace Python).
export AWS_PROFILE=finanzas
# Variables que harían que boto3 usara otra identidad u otro destino (ver scripts/migrar.sh).
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN \
  AWS_ROLE_ARN AWS_WEB_IDENTITY_TOKEN_FILE AWS_ROLE_SESSION_NAME \
  AWS_ENDPOINT_URL AWS_ENDPOINT_URL_DYNAMODB AWS_ENDPOINT_URL_S3 AWS_ENDPOINT_URL_SNS \
  AWS_ENDPOINT_URL_SQS AWS_ENDPOINT_URL_COGNITO_IDENTITY_PROVIDER AWS_ENDPOINT_URL_STS

# Los recursos del proyecto (docs/registro-recursos.md). Se pueden cambiar desde el entorno.
export TABLA_DATOS="${TABLA_DATOS:-finanzas-datos}"
export BUCKET_TICKETS="${BUCKET_TICKETS:-finanzas-tickets-340cec2e}"
export BUCKET_IMPORTACIONES="${BUCKET_IMPORTACIONES:-finanzas-importaciones-48109cfd}"
export ARN_TEMA_AVISOS="${ARN_TEMA_AVISOS:-arn:aws:sns:eu-south-2:211107604348:finanzas-avisos}"
export USER_POOL_ID="${USER_POOL_ID:-eu-south-2_EVKzVxutg}"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python="$raiz/backend/.venv/bin/python"
[ -x "$python" ] || { echo "Falta backend/.venv: ejecuta 'make instalar'." >&2; exit 1; }

# La región sale del perfil (ADR 0003); Python la recibe en AWS_REGION.
AWS_REGION="$(aws configure get region --profile finanzas)" || true
[ -n "$AWS_REGION" ] || { echo "El perfil finanzas no tiene región configurada." >&2; exit 1; }
export AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION"

esperada="${CUENTA_AWS_ESPERADA:?Define CUENTA_AWS_ESPERADA con el ID de la cuenta del proyecto}"
if ! cuenta="$(aws sts get-caller-identity --profile finanzas --query Account --output text 2>/dev/null)"; then
  echo "La sesión ha caducado o no hay credenciales: ejecuta 'aws login --profile finanzas'." >&2
  exit 1
fi
[ "$cuenta" = "$esperada" ] || { echo "La sesión es de la cuenta $cuenta, no de $esperada: no se hace nada." >&2; exit 1; }

cd "$raiz/backend"
exec "$python" -m plataforma.borrado "$@"
