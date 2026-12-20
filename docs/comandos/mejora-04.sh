#!/usr/bin/env bash
# Mejora 04: actualización v2.1 (auditoría con pruebas, fitness functions y correcciones; plan
# docs/v2/04-actualizacion-v2.1.md, informe docs/v2/04-auditoria.md, ADR 0035).
# Rama mejoras/04-actualizacion-v2.1.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez. Sin secretos.
# Los comandos de solo lectura de la auditoría (17/12/2026) están en la sección 6 del plan.

# ---------------------------------------------------------------------------
# 1 (H-16) infra/apigateway/stage.json: copia de la configuración real del stage (solo lectura).
#   La guarda el implementador tal cual; FF-25 la compara con openapi.yaml y el ADR 0019.
# ---------------------------------------------------------------------------
aws apigatewayv2 get-stage --api-id z95mnpns7e --stage-name '$default' --profile finanzas \
  --query "{DefaultRouteSettings:DefaultRouteSettings,RouteSettings:RouteSettings,AccessLogSettings:AccessLogSettings}" \
  --output json | jq -S . > infra/apigateway/stage.json

# ---------------------------------------------------------------------------
# 2 (H-01) CORS de la API con if-none-match, 20/12/2026. HTTP API lo aplica sin desplegar el stage.
# ---------------------------------------------------------------------------
aws apigatewayv2 update-api --api-id z95mnpns7e --cors-configuration file://infra/apigateway/cors.json --profile finanzas
# Comprobación: el preflight del navegador debe devolver access-control-allow-headers con if-none-match.
curl -s -o /dev/null -D - -X OPTIONS "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/presupuestos/comida" \
  -H "Origin: https://d2p2v3xreq3qqe.cloudfront.net" -H "Access-Control-Request-Method: PUT" \
  -H "Access-Control-Request-Headers: authorization,content-type,if-none-match"

# ---------------------------------------------------------------------------
# 3 (H-23) Bloqueo de acceso público de S3 en toda la cuenta, 20/12/2026.
# ---------------------------------------------------------------------------
CUENTA=$(aws sts get-caller-identity --profile finanzas --query Account --output text)
aws s3control put-public-access-block --account-id "${CUENTA}" \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true \
  --profile finanzas
aws s3control get-public-access-block --account-id "${CUENTA}" --profile finanzas

# ---------------------------------------------------------------------------
# 4 (H-24, D5) Analizador de acceso externo de IAM Access Analyzer, 20/12/2026. Crea además el rol
#   vinculado AWSServiceRoleForAccessAnalyzer. Hallazgos esperados: los dos roles de GitHub (OIDC).
# ---------------------------------------------------------------------------
aws accessanalyzer create-analyzer --analyzer-name finanzas-acceso-externo --type ACCOUNT \
  --tags Proyecto=finanzas-app,Etapa=v2-04,Contexto=plataforma,GestionadoPor=cli --profile finanzas
aws accessanalyzer list-findings-v2 --analyzer-arn "<ARN_DEL_ANALIZADOR>" --profile finanzas \
  --query "findings[].[resourceType,resource,status]" --output text
#   Regla de archivo (revisión final): archiva los dos hallazgos esperados de GitHub (OIDC).
#   <TEMPORAL>/regla.json: {"analyzerName":"finanzas-acceso-externo","ruleName":"github-oidc-esperado",
#     "filter":{"resource":{"contains":["role/finanzas-github-"]},"resourceType":{"eq":["AWS::IAM::Role"]}}}
aws accessanalyzer create-archive-rule --cli-input-json file://<TEMPORAL>/regla.json --profile finanzas
aws accessanalyzer apply-archive-rule --analyzer-arn "<ARN_DEL_ANALIZADOR>" --rule-name github-oidc-esperado --profile finanzas

# ---------------------------------------------------------------------------
# 5 (H-04 y correcciones de la v2.1) Redespliegue de las 22 Lambdas, 20/12/2026.
#   5.1 Copia de vuelta atrás de lo desplegado (dist/ está en .gitignore). Verificado: cada
#       copia coincide con el CodeSha256 desplegado.
# ---------------------------------------------------------------------------
curl -s -o dist/vuelta-atras/<contexto>.zip "$(aws lambda get-function --function-name <funcion> --profile finanzas --query Code.Location --output text)"
#   5.2 Zips reproducibles con prueba de humo (uno por contexto y el de plataforma).
for C in transacciones informes plantillas importacion presupuestos recurrentes tickets resumen_ia plataforma; do
  scripts/empaquetar-lambda.sh "${C}"
done
#   5.3 Por función (eventos y crons, después las 7 APIs y al final los triggers de Cognito):
aws lambda update-function-code --function-name <funcion> --zip-file fileb://dist/<contexto>.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name <funcion> --profile finanzas
#   5.4 Deriva de código: CodeSha256 de las 22 = sha256 en base64 de su zip local. Resultado: 22 de 22.
#       Desde la revisión final, en un script de solo lectura (ADR 0035, §8). Probado con una
#       mutación (zip de informes alterado: 3 DERIVA y salida 1; reconstruido: 22 de 22 y salida 0).
scripts/comprobar-deriva.sh

# ---------------------------------------------------------------------------
# 6 Pruebas de extremo a extremo contra producción, 20/12/2026. Las cuentas de prueba se borraron
#   en el mantenimiento 02 (C2): se recrean solo para estas pruebas, sin email (SUPPRESS), y se
#   borran al terminar con scripts/borrar-usuario.sh. La contraseña la pone cada script, aleatoria
#   y solo en una variable.
# ---------------------------------------------------------------------------
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-a@example.com \
  --user-attributes Name=email,Value=prueba-a@example.com --message-action SUPPRESS --profile finanzas
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-b@example.com \
  --user-attributes Name=email,Value=prueba-b@example.com --message-action SUPPRESS --profile finanzas
export AWS_PROFILE=finanzas API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com \
  COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk
scripts/probar-api-transacciones.sh   # 48/48 (idempotencia, 412, aislamiento, CORS con if-none-match)
scripts/probar-presupuestos.sh        # 32/32 (crear con If-None-Match: *, un solo aviso)
scripts/probar-recurrentes.sh         # 28/28 (ejecutor dos veces el mismo día, calendario en el dominio)
scripts/probar-cupo.sh                # 14/14 (429 y configuración restaurada)
# La métrica nueva (H-17), con la dimensión tipo y sin el sub:
aws cloudwatch list-metrics --namespace finanzas --metric-name CupoAgotado --profile finanzas
# Simulación del borrado (no borra nada): 0 ítems, 0 archivos y 0 suscripciones en las dos.
scripts/borrar-usuario.sh <sub-de-prueba-a>
scripts/borrar-usuario.sh <sub-de-prueba-b>
# Borrado de las dos cuentas (lo ejecuta el usuario: pide escribir BORRAR).
scripts/borrar-usuario.sh <sub-de-prueba-a> --confirmar
scripts/borrar-usuario.sh <sub-de-prueba-b> --confirmar
