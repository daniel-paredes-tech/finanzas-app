#!/usr/bin/env bash
# Mejora 02: CI/CD y staging (ADR 0032 y 0033, plan docs/v2/02-cicd.md). Rama mejoras/02-cicd.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin secretos: ningún workflow usa claves; los roles se asumen por OIDC.

# ---------------------------------------------------------------------------
# 1 Proveedor OIDC de GitHub Actions, 14/12/2026 (no existía ninguno). Sin huella: AWS valida
#   los tokens de GitHub con sus propias autoridades de confianza.
# ---------------------------------------------------------------------------
aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=v2-02 Key=Contexto,Value=web Key=GestionadoPor,Value=cli --profile finanzas

# ---------------------------------------------------------------------------
# 2 Bucket de staging (privado; SSE-S3 por defecto, comprobado: AES256), 14/12/2026
# ---------------------------------------------------------------------------
aws s3api create-bucket --bucket finanzas-web-staging-5edb5483 --region eu-south-2 --create-bucket-configuration LocationConstraint=eu-south-2 --object-ownership BucketOwnerEnforced --profile finanzas
aws s3api put-public-access-block --bucket finanzas-web-staging-5edb5483 --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true --profile finanzas
aws s3api put-bucket-tagging --bucket finanzas-web-staging-5edb5483 --tagging 'TagSet=[{Key=Proyecto,Value=finanzas-app},{Key=Etapa,Value=v2-02},{Key=Contexto,Value=web},{Key=GestionadoPor,Value=cli}]' --profile finanzas
aws s3api get-bucket-encryption --bucket finanzas-web-staging-5edb5483 --profile finanzas

# ---------------------------------------------------------------------------
# 3 OAC de staging (no admite etiquetas) -> E1ZZNW3XYACT6Y, sustituido en distribucion-staging.json
# ---------------------------------------------------------------------------
aws cloudfront create-origin-access-control --origin-access-control-config file://infra/cloudfront/oac-staging.json --profile finanzas

# ---------------------------------------------------------------------------
# 4 Distribución de staging -> E13NVG9NCN8ZIB, ds81h50kdlr13.cloudfront.net. Sustituidos en infra/
#   <ID_DISTRIBUCION_STAGING> y <DOMINIO_STAGING> (este, solo el subdominio).
#   Misma configuración que producción salvo origen y nombres (comparado con jq).
# ---------------------------------------------------------------------------
aws cloudfront create-distribution-with-tags --distribution-config-with-tags file://infra/cloudfront/distribucion-staging.json --profile finanzas
aws cloudfront get-distribution --id E13NVG9NCN8ZIB --profile finanzas --query 'Distribution.Status' --output text

# ---------------------------------------------------------------------------
# 5 Política del bucket de staging (Access Analyzer: sin hallazgos; IsPublic: false)
# ---------------------------------------------------------------------------
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::S3::Bucket --policy-document file://infra/politicas/finanzas-web-staging-bucket/politica.json --region eu-south-2 --profile finanzas
aws s3api put-bucket-policy --bucket finanzas-web-staging-5edb5483 --policy file://infra/politicas/finanzas-web-staging-bucket/politica.json --profile finanzas
aws s3api get-bucket-policy-status --bucket finanzas-web-staging-5edb5483 --profile finanzas

# ---------------------------------------------------------------------------
# 6-7 Roles de GitHub (Access Analyzer: SUGGESTION informativa sobre aud en los dos; WARNING por el
#     comodín refs/tags/v* en producción, aceptado en el ADR 0032, D1-C)
# ---------------------------------------------------------------------------
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-github-staging/confianza.json --region eu-south-2 --profile finanzas
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-github-staging/permisos.json --region eu-south-2 --profile finanzas
aws iam create-role --role-name finanzas-github-staging --assume-role-policy-document file://infra/politicas/finanzas-github-staging/confianza.json --max-session-duration 3600 --description "Despliegue de la web de staging desde GitHub Actions por OIDC, ADR 0032" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=v2-02 Key=Contexto,Value=web Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-github-staging --policy-name finanzas-github-staging-despliegue --policy-document file://infra/politicas/finanzas-github-staging/permisos.json --profile finanzas
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-github-produccion/confianza.json --region eu-south-2 --profile finanzas
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-github-produccion/permisos.json --region eu-south-2 --profile finanzas
aws iam create-role --role-name finanzas-github-produccion --assume-role-policy-document file://infra/politicas/finanzas-github-produccion/confianza.json --max-session-duration 3600 --description "Despliegue de la web de produccion desde GitHub Actions por OIDC, ADR 0032" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=v2-02 Key=Contexto,Value=web Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-github-produccion --policy-name finanzas-github-produccion-despliegue --policy-document file://infra/politicas/finanzas-github-produccion/permisos.json --profile finanzas
# Comprobación (en zsh, ${A} con llaves: $A:role aplicaría el modificador :r). Resultado: cada rol
# solo PutObject en su bucket y CreateInvalidation en su distribución; ningún GetObject.
A=arn:aws:iam::211107604348; aws iam simulate-principal-policy --policy-source-arn "${A}:role/finanzas-github-staging" --action-names s3:PutObject s3:GetObject cloudfront:CreateInvalidation --resource-arns arn:aws:s3:::finanzas-web-staging-5edb5483/index.html arn:aws:s3:::finanzas-web-79d2d087/index.html arn:aws:cloudfront::211107604348:distribution/E13NVG9NCN8ZIB arn:aws:cloudfront::211107604348:distribution/E11JG4XWC1ZG0Q --profile finanzas --output json

# ---------------------------------------------------------------------------
# 8-9 CORS: se añade el origen de staging sin perder el resto, 14/12/2026. update-api y
#     put-bucket-cors sustituyen la configuración entera: se envía la completa de infra/, se
#     compara antes (solo cambiaba el origen nuevo) y se vuelve a leer después (igual a infra/).
# ---------------------------------------------------------------------------
aws apigatewayv2 get-api --api-id z95mnpns7e --profile finanzas --query 'CorsConfiguration' --output json
aws apigatewayv2 update-api --api-id z95mnpns7e --cors-configuration file://infra/apigateway/cors.json --profile finanzas
aws s3api get-bucket-cors --bucket finanzas-importaciones-48109cfd --profile finanzas
aws s3api put-bucket-cors --bucket finanzas-importaciones-48109cfd --cors-configuration file://infra/s3/importaciones/cors.json --profile finanzas
aws s3api get-bucket-cors --bucket finanzas-tickets-340cec2e --profile finanzas
aws s3api put-bucket-cors --bucket finanzas-tickets-340cec2e --cors-configuration file://infra/s3/tickets/cors.json --profile finanzas
# Preflight: producción y staging reciben Access-Control-Allow-Origin; un origen ajeno, ninguno.
curl -s -o /dev/null -D - -X OPTIONS https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/transacciones -H "Origin: https://ds81h50kdlr13.cloudfront.net" -H "Access-Control-Request-Method: POST"

# Comprobación del rol de producción (añadida tras la revisión): solo PutObject en finanzas-web-79d2d087
# y CreateInvalidation en E11JG4XWC1ZG0Q; nada de staging; ningún GetObject.
A=arn:aws:iam::211107604348; aws iam simulate-principal-policy --policy-source-arn "${A}:role/finanzas-github-produccion" --action-names s3:PutObject s3:GetObject cloudfront:CreateInvalidation --resource-arns arn:aws:s3:::finanzas-web-staging-5edb5483/index.html arn:aws:s3:::finanzas-web-79d2d087/index.html arn:aws:cloudfront::211107604348:distribution/E13NVG9NCN8ZIB arn:aws:cloudfront::211107604348:distribution/E11JG4XWC1ZG0Q --profile finanzas --output json

# --- Paso 5, E2E parte A (14/12/2026) ---
# Preflight de CORS a los dos buckets: staging recibe POST; un origen ajeno, 403.
curl -s -o /dev/null -D - -X OPTIONS https://finanzas-importaciones-48109cfd.s3.eu-south-2.amazonaws.com/x -H "Origin: https://ds81h50kdlr13.cloudfront.net" -H "Access-Control-Request-Method: POST"
curl -s -o /dev/null -D - -X OPTIONS https://finanzas-tickets-340cec2e.s3.eu-south-2.amazonaws.com/x -H "Origin: https://ds81h50kdlr13.cloudfront.net" -H "Access-Control-Request-Method: POST"

# Primer despliegue de staging, desde el equipo con finanzas-admin (invalidación IEMQHVOZTDGW1B6VDAI9OPZC7Y).
WEB_BUCKET=finanzas-web-staging-5edb5483 WEB_DISTRIBUCION=E13NVG9NCN8ZIB scripts/deploy-frontend.sh

# Cabeceras de seguridad de staging, idénticas a las de producción.
curl -sI https://ds81h50kdlr13.cloudfront.net/

# Ensayo de cors-desarrollo.sh: activar añade localhost en los tres sitios; desactivar deja
# exactamente infra/ (producción y staging). Ojo: la relectura de get-bucket-cors justo después de
# put-bucket-cors puede devolver todavía la configuración anterior (la de los buckets es de
# consistencia eventual); unos segundos después ya es la nueva.
scripts/cors-desarrollo.sh activar
scripts/cors-desarrollo.sh desactivar
aws s3api get-bucket-cors --bucket finanzas-importaciones-48109cfd --profile finanzas

# --- Paso 9, E2E parte B (14/12/2026) ---
# cd-staging falló en desplegar: CloudTrail mostró AccessDenied en AssumeRoleWithWebIdentity porque
# GitHub envía el sub con los ID inmutables de la cuenta y del repositorio:
#   repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/heads/main
aws cloudtrail lookup-events --region eu-south-2 --lookup-attributes AttributeKey=EventName,AttributeValue=AssumeRoleWithWebIdentity --start-time 2026-12-14T20:40:00Z --max-results 20 --query 'Events[].[EventTime,EventName,Username]' --output text --profile finanzas
# Confianza de los dos roles con el sub nuevo (solo cambia esa condición; aud y permisos, igual).
aws iam update-assume-role-policy --role-name finanzas-github-staging --policy-document file://infra/politicas/finanzas-github-staging/confianza.json --profile finanzas
aws iam update-assume-role-policy --role-name finanzas-github-produccion --policy-document file://infra/politicas/finanzas-github-produccion/confianza.json --profile finanzas
# Segundo fallo: la variable WEB_BUCKET_STAGING terminaba en un salto de línea y deploy-frontend.sh
# la rechazó (código 2) antes de llamar a AWS. Corregida en GitHub, el reintento desplegó staging:
# AssumeRoleWithWebIdentity y CreateInvalidation con finanzas-github-staging (invalidación IAL4I77BH4Y333TJIOGYJO4MF9).
aws cloudtrail lookup-events --region us-east-1 --lookup-attributes AttributeKey=EventName,AttributeValue=CreateInvalidation --start-time 2026-12-14T21:40:00Z --max-results 20 --query 'Events[].[EventTime,EventName,Username]' --output text --profile finanzas
aws s3api list-objects-v2 --bucket finanzas-web-staging-5edb5483 --query 'Contents[].[Key,LastModified]' --output text --profile finanzas
# Relectura: la confianza real de los dos roles queda igual que infra/ (comparada con jq -S y diff).
aws iam get-role --role-name finanzas-github-staging --query Role.AssumeRolePolicyDocument --output json --profile finanzas
aws iam get-role --role-name finanzas-github-produccion --query Role.AssumeRolePolicyDocument --output json --profile finanzas

# Barreras de OIDC: rama temporal prueba/oidc (no fusionada) con un workflow que intenta asumir los dos
# roles sin comprobar la ref. CloudTrail, 22:13:36 UTC: dos AccessDenied con el sub
# repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/heads/prueba/oidc.
aws cloudtrail lookup-events --region eu-south-2 --lookup-attributes AttributeKey=EventName,AttributeValue=AssumeRoleWithWebIdentity --start-time 2026-12-14T22:10:00Z --max-results 20 --query 'Events[].[EventTime,EventName,Username]' --output text --profile finanzas

# v1.0.0 (etiqueta del usuario sobre b18a1fb): cd-produccion asumió finanzas-github-produccion con
# ...:ref:refs/tags/v1.0.0 (22:23:23 UTC) e invalidó E11JG4XWC1ZG0Q (I9QZ8RYLE0OV61ENGKBAIIWXL2).
aws s3api list-objects-v2 --bucket finanzas-web-79d2d087 --query 'Contents[].[Key,LastModified]' --output text --profile finanzas
curl -s -o /dev/null -w '%{http_code}\n' https://d2p2v3xreq3qqe.cloudfront.net/ejemplo-importacion.csv
