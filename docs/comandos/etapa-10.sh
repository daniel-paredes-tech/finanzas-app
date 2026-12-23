#!/usr/bin/env bash
# Etapa 10: Terraform por importación (ADR 0038). Rama etapa/10-terraform.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin secretos.

# ---------------------------------------------------------------------------
# 10.0 Bucket del estado remoto, 23/12/2026. Lo crea la CLI porque Terraform lo
#   necesita antes de poder gestionar nada (guarda en él su estado). No se importa.
# ---------------------------------------------------------------------------
aws login --profile finanzas
B=finanzas-terraform-estado-81810f4e

# Bucket en eu-south-2 (fuera de us-east-1 hay que indicar LocationConstraint).
aws s3api create-bucket --bucket $B --create-bucket-configuration LocationConstraint=eu-south-2 --profile finanzas

# Bloqueo de acceso público: las cuatro opciones.
aws s3api put-public-access-block --bucket $B --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true --profile finanzas

# Versionado: cada escritura del estado guarda la anterior (red de seguridad).
aws s3api put-bucket-versioning --bucket $B --versioning-configuration Status=Enabled --profile finanzas

# Cifrado por defecto SSE-S3 (sin KMS propio: CLAUDE.md, coste).
aws s3api put-bucket-encryption --bucket $B --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}' --profile finanzas

# Política: rechaza cualquier acceso sin TLS.
aws s3api put-bucket-policy --bucket $B --policy file://infra/s3/terraform-estado/politica.json --profile finanzas

# Ciclo de vida: versiones antiguas fuera a los 30 días.
aws s3api put-bucket-lifecycle-configuration --bucket $B --lifecycle-configuration file://infra/s3/terraform-estado/ciclo-de-vida.json --profile finanzas

# Etiquetas obligatorias.
aws s3api put-bucket-tagging --bucket $B --tagging 'TagSet=[{Key=Proyecto,Value=finanzas-app},{Key=Etapa,Value=10},{Key=Contexto,Value=plataforma},{Key=GestionadoPor,Value=cli}]' --profile finanzas
