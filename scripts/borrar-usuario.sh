#!/usr/bin/env bash
# Borra todo lo de una persona (derecho al borrado, ADR 0027; docs/producto.md, "Privacidad").
#
#   scripts/borrar-usuario.sh <sub>               SIMULA: lista lo que hay, no borra nada
#   scripts/borrar-usuario.sh <sub> --confirmar   lo lista, pide escribir BORRAR y lo borra
#
# Qué borra, en este orden: desactiva su cuenta de Cognito y cierra sus sesiones; da de baja su
# suscripción de email a finanzas-avisos (la de filtro exacto con su sub); borra sus fotos de
# tickets, sus CSV y sus archivos de portabilidad (<sub>/ en los tres buckets, mejora 05); borra
# sus ítems USER#<sub> por rondas, hasta ver
# la tabla vacía dos veces (los proyectores escriben después de cada borrado); espera 5 minutos y
# vuelve a mirar ítems y archivos (los reintentos llegan tarde), y si aparece algo lo borra; y
# por último borra la cuenta. Avisa de lo que no puede borrar por persona: colas del proyecto
# con mensajes (de trabajo y de fallidos) y suscripciones compartidas, sin filtro, no estándar
# o pendientes. finanzas-idempotencia caduca sola (24 h).
#
# El <sub> es el de Cognito (UUID). Para encontrarlo a partir del email:
#   aws cognito-idp list-users --user-pool-id <pool> --filter 'email = "<email>"' --query 'Users[].Attributes[?Name==`sub`].Value' --output text --profile finanzas
#
# Variables: CUENTA_AWS_ESPERADA (el ID de la cuenta del proyecto), definida en tu terminal,
# como en scripts/apagar-app.sh. No es un secreto (aparece en los ARN de abajo y en infra/), pero
# exigir que la definas tú impide lanzar el borrado contra otra cuenta por error: si la sesión
# es de otra cuenta, no hace nada.
#
# Al terminar, el informe dice a qué hora repetir la simulación (1 h y 24 h después): cuando
# caduca el último token de la persona y cuando acaban los reintentos de EventBridge.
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
export BUCKET_PORTABILIDAD="${BUCKET_PORTABILIDAD:-finanzas-portabilidad-5b8e2c71}"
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
