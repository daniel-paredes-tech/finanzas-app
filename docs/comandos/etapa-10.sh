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

# ---------------------------------------------------------------------------
# 10.0 Primer init con backend (lo escribió el usuario), plan vacío y apply vacío,
#   que escribe el primer estado en produccion/ (versionado; el .tflock se borra al acabar).
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform init -backend-config=entornos/produccion.backend.hcl
terraform -chdir=infra/terraform plan
terraform -chdir=infra/terraform apply

# ---------------------------------------------------------------------------
# 10.1 Ronda 1, DynamoDB, 23/12/2026: finanzas-datos y finanzas-idempotencia.
#   Flujo: bloques import en importar.tf -> borrador generado -> datos.tf limpio
#   -> "2 to import, 0 to add, 0 to change, 0 to destroy" -> apply (solo escribe
#   el estado) -> borrar importar.tf -> plan sin cambios (exit 0).
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform plan -generate-config-out=generado.tf
terraform -chdir=infra/terraform apply
terraform -chdir=infra/terraform plan -detailed-exitcode
terraform -chdir=infra/terraform state list

# ---------------------------------------------------------------------------
# 10.1 Ronda 2, SQS, 23/12/2026: 18 colas (16 de fallidos y 2 de trabajo) y 15 políticas.
#   for_each sobre mapas en colas.tf; bloques import con for_each. Dos hallazgos:
#   - "Self-referential block": la cola de trabajo apuntaba a su DLQ dentro del mismo
#     recurso; se separaron aws_sqs_queue.fallidos y aws_sqs_queue.trabajo.
#   - max_message_size: SQS usa 1 MiB por defecto desde 2025 y el proveedor asume 256 KiB;
#     sin declararlo, el apply habría reducido el límite de las 18 colas.
#   "33 to import, 0 to add, 0 to change, 0 to destroy" -> apply -> plan sin cambios.
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform plan
terraform -chdir=infra/terraform apply
terraform -chdir=infra/terraform plan -detailed-exitcode

# ---------------------------------------------------------------------------
# 10.1 Ronda 3, S3 y SNS, 23/12/2026: 5 buckets (bucket, bloqueo público, propiedad,
#   cifrado), 3 políticas solo TLS, 3 ciclos de vida, 3 CORS, 2 políticas de la web,
#   bloqueo público de la cuenta y 2 temas. Borrador generado solo para lo irregular
#   (ciclos de vida, CORS, políticas de la web) y pasado a for_each. Hallazgo: un
#   "filter {}" vacío no es igual a "sin filtro" para el plan; se quita.
#   Fuera de Terraform: las 4 suscripciones de email (datos personales) y el bucket
#   tf-lab-website-15bc8625 (no es del proyecto).
#   "34 to import, 0 to add, 0 to change, 0 to destroy" -> apply -> plan sin cambios.
#   Estado: 69 recursos + data.aws_caller_identity.
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform plan -generate-config-out=generado.tf
terraform -chdir=infra/terraform apply
terraform -chdir=infra/terraform plan -detailed-exitcode

# ---------------------------------------------------------------------------
# 10.2 Lambdas e IAM, 24/12/2026: modulo propio modules/lambda (rol, politica en
#   linea, logs, funcion, invocacion asincrona) llamado 29 veces con for_each, y
#   los 3 mapeos de eventos (stream del outbox y las 2 colas de trabajo).
#   Sin borrador generado: -generate-config-out no funciona dentro de modulos.
#   La tabla de locals.lambdas y las 29 plantillas politicas/lambda/*.json.tftpl
#   se generaron con jq y sed desde get-function, list-roles, get-role-policy y
#   get-function-event-invoke-config (sustituyendo cuenta, region, pool y buckets).
#   Nuevo proveedor hashicorp/archive (zip provisional): init de nuevo.
#   Primer plan: 1 cambio en el mapeo del stream (etiquetas, metrics_config y el
#   orden de claves de jsonencode en dos filtros); corregido en el codigo.
#   "135 to import, 0 to add, 0 to change, 0 to destroy" -> apply -> plan sin cambios.
#   Estado: 204 recursos.
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform init -backend-config=entornos/produccion.backend.hcl
terraform -chdir=infra/terraform plan
terraform -chdir=infra/terraform apply
terraform -chdir=infra/terraform plan -detailed-exitcode

# ---------------------------------------------------------------------------
# 10.3 API Gateway y Cognito, 24/12/2026: borrador con -generate-config-out solo
#   para las piezas sueltas (API, autorizador, stage, una integracion, un permiso,
#   pool y clientes); rutas, integraciones y permisos pasados a for_each (las 34
#   rutas, generadas desde get-routes). Primer plan: ciclo pool <-> triggers (el
#   pool referenciaba module.lambda y las Lambdas el ID del pool); se rompe con los
#   ARNs de lambda_config construidos como texto. El parametro SSM del hash del
#   codigo de invitacion queda fuera (ADR 0038).
#   "59 to import, 0 to add, 0 to change, 0 to destroy" -> apply -> plan sin cambios.
#   Estado: 263 recursos.
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform plan -generate-config-out=generado.tf
terraform -chdir=infra/terraform apply
terraform -chdir=infra/terraform plan -detailed-exitcode

# ---------------------------------------------------------------------------
# 10.4 Eventos, 24/12/2026: bus, 13 reglas, 13 destinos y 12 permisos (eventos.tf),
#   grupo y 2 programaciones del Scheduler con sus 2 roles (programaciones.tf), y
#   3 notificaciones de S3 con 2 permisos (notificaciones.tf). Escrito a mano desde
#   describe-rule, list-targets-by-rule, get-schedule, get-role-policy y
#   get-bucket-notification-configuration. Primer plan: 1 cambio de orden en la
#   notificacion de portabilidad (dynamic sobre un mapa); corregido con una lista.
#   "51 to import, 0 to add, 0 to change, 0 to destroy" -> apply -> plan sin cambios.
#   Estado: 314 recursos.
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform plan
terraform -chdir=infra/terraform apply
terraform -chdir=infra/terraform plan -detailed-exitcode

# ---------------------------------------------------------------------------
# 10.5 Web y coste, 25/12/2026: borrador con -generate-config-out de las 27 piezas
#   sueltas y pasado a for_each (distribuciones, OAC, roles de GitHub, alarmas de
#   fallidos). Segundo ciclo API <-> CloudFront <-> CSP: URL de la API literal en
#   la CSP. Emails de los avisos en el archivo local avisos.auto (lo crea el
#   usuario; Git lo ignora): plan de prueba con -var y un email de ejemplo.
#   "27 to import, 0 to add, 2 to change": etiquetas nuevas en la accion de corte
#   y marca de sensible (sin cambio de valores, comprobado con show -json).
#   Cruce resourcegroupstaggingapi / show -json: faltaba la suscripcion de
#   anomalias de coste -> 1 import. Estado: 342 recursos; plan de toda la cuenta = 0.
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform plan -generate-config-out=generado.tf
terraform -chdir=infra/terraform plan -out=plan-10-5.plan
terraform -chdir=infra/terraform show -json plan-10-5.plan | jq '.resource_changes[] | select(.change.actions != ["no-op"])'
terraform -chdir=infra/terraform apply
aws resourcegroupstaggingapi get-resources --tag-filters Key=Proyecto,Values=finanzas-app --profile finanzas --query 'ResourceTagMappingList[].ResourceARN' --output text
terraform -chdir=infra/terraform plan -detailed-exitcode

# ---------------------------------------------------------------------------
# 10.6 Etiquetas, 25/12/2026: default_tags GestionadoPor = "terraform" (providers.tf)
#   y "publish" en el ignore_changes del modulo lambda. Plan guardado y analizado:
#   159 update, solo tags/tags_all, unico valor nuevo GestionadoPor=terraform.
#   "0 to add, 159 to change, 0 to destroy" -> apply -> plan sin cambios.
#   Quedan en cli: el bucket del estado y el parametro SSM (fuera de Terraform).
# ---------------------------------------------------------------------------
terraform -chdir=infra/terraform plan -out=plan-10-6.plan
terraform -chdir=infra/terraform show -json plan-10-6.plan | jq -r '.resource_changes[] | select(.change.actions != ["no-op"]) | [(.change.actions | join(",")), ([.change.before as $b | .change.after | to_entries[] | select($b[.key] != .value) | .key] | join(","))] | @tsv' | sort | uniq -c
terraform -chdir=infra/terraform apply
terraform -chdir=infra/terraform plan -detailed-exitcode
aws resourcegroupstaggingapi get-resources --tag-filters Key=GestionadoPor,Values=cli --profile finanzas --query 'ResourceTagMappingList[].ResourceARN' --output text

# ---------------------------------------------------------------------------
# 10.7 Replica, 25/12/2026 (ADR 0039). Entorno por workspace (entorno.tf).
# ---------------------------------------------------------------------------
# Produccion tras el refactor: solo 10 moved (recursos de cuenta con count), 0 cambios.
terraform -chdir=infra/terraform plan -out=p107.plan
terraform -chdir=infra/terraform apply p107.plan            # 0 added, 0 changed (solo estado)
# Replica: mismo backend, otro estado (env:/replica/...).
terraform -chdir=infra/terraform workspace new replica
terraform -chdir=infra/terraform plan -out=r1.plan          # 328 to add
terraform -chdir=infra/terraform apply r1.plan              # cortado: CreateUserPool sin sms_message
terraform -chdir=infra/terraform plan -out=r2.plan          # 226 to add, 1 to change (CSP con la API)
terraform -chdir=infra/terraform apply r2.plan
# Codigo y web de la replica (las 29 Lambdas con su zip, tabla de comprobar-deriva.sh).
aws lambda update-function-code --function-name <LAMBDA> --zip-file fileb://dist/<CONTEXTO>.zip --region eu-west-1 --profile finanzas
AWS_REGION=eu-west-1 scripts/comprobar-deriva.sh --sin-empaquetar   # 29 de 29
VITE_API_URL=<API_REPLICA> VITE_COGNITO_USER_POOL_ID=<POOL_REPLICA> VITE_COGNITO_CLIENTE_ID=<CLIENTE_WEB_REPLICA> npm --prefix frontend run build
aws s3 sync frontend/dist s3://finanzas-replica-web-79d2d087 --region eu-west-1 --profile finanzas
aws cloudfront create-invalidation --distribution-id <DISTRIBUCION_REPLICA> --paths "/*" --profile finanzas
# E2E con dos cuentas sin email en el pool de la replica (contraseña: la pone cada script).
aws cognito-idp admin-create-user --user-pool-id <POOL_REPLICA> --username prueba-a@example.com \
  --user-attributes Name=email,Value=prueba-a@example.com --message-action SUPPRESS --region eu-west-1 --profile finanzas
AWS_PROFILE=finanzas AWS_REGION=eu-west-1 API_URL=<API_REPLICA> COGNITO_USER_POOL_ID=<POOL_REPLICA> \
  COGNITO_CLIENTE_PRUEBAS_ID=<CLIENTE_PRUEBAS_REPLICA> WEB_ORIGEN=<WEB_REPLICA> scripts/probar-api-transacciones.sh
# Destruir y comprobar que no queda nada.
terraform -chdir=infra/terraform plan -destroy -out=rd.plan  # 328 to destroy, todo en eu-west-1
terraform -chdir=infra/terraform apply rd.plan
aws lambda list-functions --region eu-west-1 --profile finanzas --query 'length(Functions)'   # 0
aws iam list-roles --profile finanzas --query 'Roles[?starts_with(RoleName, `finanzas-replica`)].RoleName'
terraform -chdir=infra/terraform workspace select default
terraform -chdir=infra/terraform workspace delete replica
# Produccion: sms_message de la invitacion (1 change) y plan final sin cambios.
terraform -chdir=infra/terraform apply p-sms.plan
terraform -chdir=infra/terraform plan -detailed-exitcode     # 0
