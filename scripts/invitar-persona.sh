#!/usr/bin/env bash
# Da de alta a una persona en la app (docs/uso.md, "Invitar a alguien").
#
#   scripts/invitar-persona.sh            pregunta el email (no queda en el historial de zsh)
#   scripts/invitar-persona.sh <email>    también vale, pero queda en ~/.zsh_history
#
# 1. Crea su cuenta en Cognito (auto-registro desactivado: solo así se entra) y Cognito le envía
#    la invitación con una contraseña temporal (3 días). Nadie más la ve: no pasa por aquí.
#    email_verified=true: la contraseña temporal solo llega a ese buzón, así que entrar demuestra
#    que es suyo, y así puede recuperar la contraseña. Por eso se pide confirmar el email: con
#    una errata, un desconocido recibiría una cuenta (vacía).
# 2. La suscribe al tema finanzas-avisos con un filtro por su `sub`: solo recibe sus avisos de
#    presupuesto y su resumen mensual. AWS le envía un email para confirmar la suscripción.
#    Si la cuenta ya existía (p. ej. falló este paso la vez anterior), solo hace este paso.
#
# El email no se escribe en ningún archivo (CloudTrail sí registra las llamadas, dentro de la
# cuenta). Al terminar imprime su `sub`: guárdalo en tus notas privadas, no en el repositorio.
set -euo pipefail

POOL="eu-south-2_EVKzVxutg"
TEMA="arn:aws:sns:eu-south-2:211107604348:finanzas-avisos"
SUB='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'

email="${1:-}"
if [ -z "$email" ]; then
  read -r -p "Email de la persona: " email   # el script es de bash, no de zsh
fi
# Una forma de email sencilla y sin comas, "=" ni espacios (no entra nada raro en los comandos).
if [[ ! "$email" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; then
  echo "Email no válido." >&2
  exit 2
fi
read -r -p "¿Invitar a $email? [s/N] " respuesta
[ "$respuesta" = "s" ] || { echo "No se ha hecho nada."; exit 1; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

if sub="$(aws cognito-idp admin-get-user --user-pool-id "$POOL" --username "$email" --profile finanzas \
  --query 'UserAttributes[?Name==`sub`]|[0].Value' --output text 2>/dev/null)"; then
  echo "La cuenta ya existía: solo se crea la suscripción a los avisos."
else
  jq -n --arg e "$email" '[{Name: "email", Value: $e}, {Name: "email_verified", Value: "true"}]' \
    >"$tmp/atributos-usuario.json"
  sub="$(aws cognito-idp admin-create-user --user-pool-id "$POOL" --username "$email" \
    --user-attributes "file://$tmp/atributos-usuario.json" \
    --desired-delivery-mediums EMAIL --profile finanzas \
    --query 'User.Attributes[?Name==`sub`]|[0].Value' --output text)"
  echo "Cuenta creada (invitación enviada por Cognito)."
fi
if [[ ! "$sub" =~ $SUB ]]; then
  echo "No se ha podido leer el sub de la cuenta: no se crea la suscripción." >&2
  exit 1
fi
echo "sub: $sub"

jq -n --arg sub "$sub" \
  '{FilterPolicy: ({usuarioId: [$sub]} | tojson), FilterPolicyScope: "MessageAttributes"}' \
  >"$tmp/atributos.json"
aws sns subscribe --topic-arn "$TEMA" --protocol email --notification-endpoint "$email" \
  --attributes "file://$tmp/atributos.json" --profile finanzas --output text >/dev/null
echo "Suscripción a los avisos creada: falta que la persona la confirme desde su email."
