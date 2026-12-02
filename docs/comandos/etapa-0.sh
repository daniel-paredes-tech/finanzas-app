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

# Comprobación de root: MFA activado (1) y sin claves de acceso (0).
aws iam get-account-summary --profile finanzas --query 'SummaryMap.[AccountMFAEnabled,AccountAccessKeysPresent]'

# Etiquetas obligatorias que faltaban en el usuario (Proyecto ya estaba desde la consola).
aws iam tag-user --user-name finanzas-admin \
  --tags Key=Etapa,Value=0 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli \
  --profile finanzas

# ---------------------------------------------------------------------------
# 3. AWS Budgets
# ---------------------------------------------------------------------------
# Los JSON se generan en un directorio temporal, nunca en el repositorio (avisos.json lleva el email).
TMP=$(mktemp -d)
ID_CUENTA=$(aws sts get-caller-identity --query Account --output text --profile finanzas)

# presupuesto.json: $3/mes, COST, IncludeCredit=false e IncludeRefund=false (gasto bruto).
cat > "$TMP/presupuesto.json" <<'JSON'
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
' > "$TMP/avisos.json"

# Crea el presupuesto con sus avisos y etiquetas (no imprime nada si va bien).
aws budgets create-budget \
  --account-id "$ID_CUENTA" \
  --budget "file://$TMP/presupuesto.json" \
  --notifications-with-subscribers "file://$TMP/avisos.json" \
  --resource-tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=0 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli \
  --profile finanzas

rm -r "$TMP"

# Comprobación del presupuesto.
aws budgets describe-budget --account-id "$ID_CUENTA" --budget-name finanzas-presupuesto-mensual --profile finanzas
aws budgets describe-notifications-for-budget --account-id "$ID_CUENTA" --budget-name finanzas-presupuesto-mensual --profile finanzas

# ---------------------------------------------------------------------------
# 4. Verificación del harness: comandos que el guardián debe BLOQUEAR (no llegan a ejecutarse)
# ---------------------------------------------------------------------------
#   - "aws s3 ls" sin perfil, dentro de $(...) o tras un && válido
#   - --profile finanzas-admin (nombre parecido)
#   - bash -c con un servicio prohibido (Organizations)
#   - cat .env · git add · escribir en .claude/hooks/
# Y el hook de calidad rechaza boto3 en dominio/ y los imports entre contextos.

# ---------------------------------------------------------------------------
# 5. Esqueleto del repositorio
# ---------------------------------------------------------------------------
make instalar
make lint test contratos

# ---------------------------------------------------------------------------
# 6. ADR 0003 (región): datos recogidos, todo de solo lectura
# ---------------------------------------------------------------------------
# Modelos con entrada de imagen por región.
for r in eu-south-2 eu-west-1 eu-central-1 eu-west-3 us-east-1; do aws bedrock list-foundation-models --region "$r" --by-output-modality TEXT --profile finanzas --query "modelSummaries[?contains(inputModalities, 'IMAGE')].[modelId, join(',', inferenceTypesSupported)]" --output text; done

# Perfiles de inferencia y a qué regiones enrutan (eu. = solo UE; global. = cualquier región).
aws bedrock list-inference-profiles --region eu-south-2 --profile finanzas --query "inferenceProfileSummaries[?contains(inferenceProfileId, 'haiku-5-5') || contains(inferenceProfileId, 'nova-2-lite')].[inferenceProfileId, status]" --output text
aws bedrock get-inference-profile --region eu-south-2 --inference-profile-identifier eu.anthropic.claude-haiku-5-5 --profile finanzas --query 'models[].modelArn'

# Servicios disponibles en la región (parámetros públicos de SSM).
aws ssm get-parameters-by-path --path /aws/service/global-infrastructure/regions/eu-south-2/services --region eu-west-1 --profile finanzas --query 'Parameters[].Value' --output text

# Capa gestionada de Powertools para Python 3.13 arm64.
aws ssm get-parameter --region eu-south-2 --name /aws/service/powertools/python/arm64/python3.13/latest --profile finanzas --query Parameter.Value --output text

# Decisión: eu-south-2. Región del perfil de CLI (antes, provisional eu-west-1).
aws configure set region eu-south-2 --profile finanzas

# ---------------------------------------------------------------------------
# Cierre: limpieza de un usuario IAM "Admin" anterior al proyecto (decisión del usuario)
# ---------------------------------------------------------------------------
# Tenía AdministratorAccess (vía el grupo Administrators) y una clave de acceso activa sin usar
# desde el 2026-10-03. Un usuario IAM no se borra mientras tenga algo colgando: de dentro afuera.
CLAVE=$(aws iam list-access-keys --user-name Admin --profile finanzas --query 'AccessKeyMetadata[0].AccessKeyId' --output text)
MFA=$(aws iam list-mfa-devices --user-name Admin --profile finanzas --query 'MFADevices[0].SerialNumber' --output text)
aws iam delete-access-key --user-name Admin --access-key-id "$CLAVE" --profile finanzas
aws iam deactivate-mfa-device --user-name Admin --serial-number "$MFA" --profile finanzas
aws iam delete-virtual-mfa-device --serial-number "$MFA" --profile finanzas
aws iam delete-login-profile --user-name Admin --profile finanzas
aws iam remove-user-from-group --user-name Admin --group-name Administrators --profile finanzas
aws iam detach-user-policy --user-name Admin --policy-arn arn:aws:iam::aws:policy/IAMUserChangePassword --profile finanzas
aws iam delete-user --user-name Admin --profile finanzas

# Restos que quedaron: el grupo Administrators (vacío) y un MFA virtual que nunca se activó.
aws iam detach-group-policy --group-name Administrators --policy-arn arn:aws:iam::aws:policy/AdministratorAccess --profile finanzas
aws iam delete-group --group-name Administrators --profile finanzas
MFA=$(aws iam list-virtual-mfa-devices --assignment-status Unassigned --profile finanzas --query "VirtualMFADevices[?ends_with(SerialNumber, ':mfa/miIphone')].SerialNumber | [0]" --output text)
aws iam delete-virtual-mfa-device --serial-number "$MFA" --profile finanzas
