#!/bin/bash
# Etapa 0 — Preparación y harness.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos: solo marcadores.
echo "Esto es un registro de comandos, no un script ejecutable." >&2
exit 1

# ---------------------------------------------------------------------------
# 1. Herramientas
# ---------------------------------------------------------------------------
git init -b main
brew install awscli python@3.13
brew tap hashicorp/tap && brew install hashicorp/tap/terraform

# ---------------------------------------------------------------------------
# 2. Identidad (arranque de la cuenta)
# ---------------------------------------------------------------------------
# 2.1 y 2.2 se hicieron en la CONSOLA como root (excepción a "nada desde la consola":
# todavía no existía ninguna identidad para usar la CLI y root no debe tener claves).
#   - Root: MFA activado; sin claves de acceso.
#   - Account > "IAM user and role access to Billing information" > Activate.
#   - IAM > Users > Create user "finanzas-admin", acceso a consola, AdministratorAccess.
#   - Política en línea "finanzas-denegar-pago" (JSON abajo).
#   - Como finanzas-admin: MFA virtual "finanzas-app-admin".
#
# Equivalente por CLI (referencia para replicar en otra cuenta, NO se ejecutó así):
#   aws iam create-user --user-name finanzas-admin --profile finanzas
#   aws iam create-login-profile --user-name finanzas-admin --password "$CONTRASENA_CONSOLA" --profile finanzas
#   aws iam attach-user-policy --user-name finanzas-admin \
#     --policy-arn arn:aws:iam::aws:policy/AdministratorAccess --profile finanzas
#   aws iam put-user-policy --user-name finanzas-admin --policy-name finanzas-denegar-pago \
#     --policy-document '{
#       "Version": "2012-10-17",
#       "Statement": [{
#         "Sid": "DenegarServiciosQueSacanDelPlanGratuito",
#         "Effect": "Deny",
#         "Action": ["organizations:*", "controltower:*", "sso:*"],
#         "Resource": "*"
#       }]
#     }' --profile finanzas

# Perfil de CLI con credenciales temporales a partir del inicio de sesión de consola (con MFA).
# Región provisional eu-west-1 hasta cerrar el ADR 0003.
aws login --profile finanzas

# Comprobación: el ARN debe terminar en :user/finanzas-admin, nunca en :root.
aws sts get-caller-identity --profile finanzas

# Etiquetas obligatorias que faltaban en el usuario (Proyecto ya estaba desde la consola).
aws iam tag-user --user-name finanzas-admin \
  --tags Key=Etapa,Value=0 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli \
  --profile finanzas

# ---------------------------------------------------------------------------
# 3. AWS Budgets
# ---------------------------------------------------------------------------
# presupuesto.json: $3/mes, COST, IncludeCredit=false e IncludeRefund=false (gasto bruto).
cat > presupuesto.json <<'JSON'
{
  "BudgetName": "finanzas-presupuesto-mensual",
  "BudgetType": "COST",
  "TimeUnit": "MONTHLY",
  "BudgetLimit": { "Amount": "3", "Unit": "USD" },
  "CostTypes": {
    "IncludeCredit": false, "IncludeRefund": false, "IncludeTax": true,
    "IncludeSubscription": true, "IncludeSupport": true, "IncludeUpfront": true,
    "IncludeRecurring": true, "IncludeOtherSubscription": true, "IncludeDiscount": true,
    "UseBlended": false, "UseAmortized": false
  }
}
JSON

# avisos.json: tres avisos por email. El email viene de una variable (dato personal, no se guarda aquí).
export EMAIL_AVISOS="<TU_EMAIL>"
jq -n --arg email "$EMAIL_AVISOS" '
  def aviso(tipo; umbral): {
    Notification: { NotificationType: tipo, ComparisonOperator: "GREATER_THAN",
                    Threshold: umbral, ThresholdType: "ABSOLUTE_VALUE" },
    Subscribers: [ { SubscriptionType: "EMAIL", Address: $email } ]
  };
  [ aviso("ACTUAL"; 1), aviso("ACTUAL"; 3), aviso("FORECASTED"; 3) ]
' > avisos.json

# Crea el presupuesto con sus avisos y etiquetas (no imprime nada si va bien).
aws budgets create-budget \
  --account-id 211107604348 \
  --budget file://presupuesto.json \
  --notifications-with-subscribers file://avisos.json \
  --resource-tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=0 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli \
  --profile finanzas

# Comprobación.
aws budgets describe-budget --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --profile finanzas
aws budgets describe-notifications-for-budget --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --profile finanzas
