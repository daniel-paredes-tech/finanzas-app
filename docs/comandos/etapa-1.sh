#!/bin/bash
# Etapa 1: Datos y versionado.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos.
# Cada comando va en una sola línea: el guardián da falsos positivos con `aws` partido con `\`.
echo "Esto es un registro de comandos, no un script ejecutable." >&2
exit 1

# ---------------------------------------------------------------------------
# 0. Comprobaciones previas (solo lectura)
# ---------------------------------------------------------------------------
# La sesión de `aws login` había caducado; al renovarla, el navegador dio un 400
# ("outdated link"). Ver "Lo aprendido" en docs/estado.md.
aws sts get-caller-identity --profile finanzas
aws dynamodb list-tables --profile finanzas   # vacía: no había tablas en eu-south-2

# ---------------------------------------------------------------------------
# 1. Tabla finanzas-datos (ADR 0007)
# ---------------------------------------------------------------------------
# Tabla única con PK/SK genéricas. Solo se declaran los atributos que son claves de la
# tabla o de un índice. GSI1 disperso (solo los recurrentes llevan GSI1PK) con
# proyección ALL. Bajo demanda. Stream NEW_AND_OLD_IMAGES para el outbox (etapa 5).
# Protección contra borrado. Cifrado con la clave propiedad de AWS (por defecto, gratis).
# Sin PITR.
aws dynamodb create-table --table-name finanzas-datos --attribute-definitions AttributeName=PK,AttributeType=S AttributeName=SK,AttributeType=S AttributeName=GSI1PK,AttributeType=S AttributeName=GSI1SK,AttributeType=S --key-schema AttributeName=PK,KeyType=HASH AttributeName=SK,KeyType=RANGE --global-secondary-indexes '[{"IndexName":"GSI1","KeySchema":[{"AttributeName":"GSI1PK","KeyType":"HASH"},{"AttributeName":"GSI1SK","KeyType":"RANGE"}],"Projection":{"ProjectionType":"ALL"}}]' --billing-mode PAY_PER_REQUEST --stream-specification StreamEnabled=true,StreamViewType=NEW_AND_OLD_IMAGES --deletion-protection-enabled --table-class STANDARD --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=1 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas

# create-table no admite TTL: se espera a que la tabla esté ACTIVE y se activa aparte.
# expiraEn debe ser un número (segundos desde epoch); si es texto, DynamoDB lo ignora.
aws dynamodb wait table-exists --table-name finanzas-datos --profile finanzas
aws dynamodb update-time-to-live --table-name finanzas-datos --time-to-live-specification Enabled=true,AttributeName=expiraEn --profile finanzas

# ---------------------------------------------------------------------------
# 2. Tabla finanzas-idempotencia (la gestiona Powertools desde la etapa 2)
# ---------------------------------------------------------------------------
# Clave `id` y TTL en `expiration`: los nombres por defecto de Powertools. Sin stream:
# nadie reacciona a sus cambios.
aws dynamodb create-table --table-name finanzas-idempotencia --attribute-definitions AttributeName=id,AttributeType=S --key-schema AttributeName=id,KeyType=HASH --billing-mode PAY_PER_REQUEST --deletion-protection-enabled --table-class STANDARD --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=1 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws dynamodb wait table-exists --table-name finanzas-idempotencia --profile finanzas
aws dynamodb update-time-to-live --table-name finanzas-idempotencia --time-to-live-specification Enabled=true,AttributeName=expiration --profile finanzas

# ---------------------------------------------------------------------------
# 3. Verificación (solo lectura)
# ---------------------------------------------------------------------------
aws dynamodb describe-table --table-name finanzas-datos --profile finanzas
aws dynamodb describe-table --table-name finanzas-idempotencia --profile finanzas
aws dynamodb describe-continuous-backups --table-name finanzas-datos --profile finanzas   # PITR: DISABLED
# El TTL tarda hasta una hora en pasar de ENABLING a ENABLED (comprobado: ENABLED).
aws dynamodb describe-time-to-live --table-name finanzas-datos --profile finanzas
aws dynamodb describe-time-to-live --table-name finanzas-idempotencia --profile finanzas

# ---------------------------------------------------------------------------
# 4. Prueba de extremo a extremo de las migraciones (criterio de "terminado")
# ---------------------------------------------------------------------------
# migrar.sh fija AWS_PROFILE=finanzas y pasa la región del perfil a Python, que se la da a
# boto3 de forma explícita (boto3 no lee AWS_REGION fuera de Lambda: corregido en el
# cierre de la etapa tras la revisión de seguridad). boto3 usa la sesión de login.
scripts/migrar.sh --simular   # Pendiente 0001 · Ya aplicadas antes: 0 (no escribe)
scripts/migrar.sh             # Aplicada 0001
scripts/migrar.sh             # Nada que aplicar. Ya aplicadas antes: 1.
# Resultado: exactamente CONFIG y MIGRACION#0001, con una sola aplicadaEn.
aws dynamodb query --table-name finanzas-datos --key-condition-expression "PK = :pk" --expression-attribute-values '{":pk":{"S":"SISTEMA"}}' --consistent-read --profile finanzas
