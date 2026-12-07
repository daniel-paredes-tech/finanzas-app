#!/bin/bash
# Etapa 6: Proyección, comparativa e importación. Bloque A: protección frente a abuso y coste
# (ADR 0019).
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos.
# Cada comando va en una sola línea: el guardián da falsos positivos con `aws` partido con `\`
# y con `;` o paréntesis dentro de un texto entre comillas.
echo "Esto es un registro de comandos, no un script ejecutable." >&2
exit 1

# ---------------------------------------------------------------------------
# A0 Comprobaciones previas (solo lectura, 07/12/2026)
# ---------------------------------------------------------------------------
aws apigatewayv2 get-stage --api-id z95mnpns7e --stage-name '$default' --profile finanzas --query '{d:DefaultRouteSettings,r:RouteSettings}'
# → DefaultRouteSettings 5 rps / ráfaga 10, sin RouteSettings: el límite es POR RUTA (12 rutas).
aws dynamodb describe-table --table-name finanzas-datos --profile finanzas --query 'Table.OnDemandThroughput'
# → 50 lecturas / 25 escrituras por segundo. finanzas-idempotencia: 25 / 25.
# Experimento: 360 peticiones SIN token (hasta 100 a la vez) contra una ruta de 5 rps.
seq 300 | xargs -P 100 -I{} curl -s -o /dev/null -w '%{http_code}\n' https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/informes/resumen | sort | uniq -c
# → 300 × 401 y ningún 429: el throttling por ruta no frena a quien no tiene token. Las
#   peticiones sí aparecen en los logs de acceso y en las métricas Count y 4xx (sin dimensión Stage).

# ---------------------------------------------------------------------------
# A4 Cupo diario por persona: permisos, variable y despliegue
# ---------------------------------------------------------------------------
# Nueva regla CupoDiarioSoloSusContadores en las tres políticas (infra/politicas/*/permisos.json).
aws iam put-role-policy --role-name finanzas-transacciones-api --policy-name finanzas-transacciones-api --policy-document file://infra/politicas/finanzas-transacciones-api/permisos.json --profile finanzas
aws iam put-role-policy --role-name finanzas-plantillas-api --policy-name finanzas-plantillas-api --policy-document file://infra/politicas/finanzas-plantillas-api/permisos.json --profile finanzas
aws iam put-role-policy --role-name finanzas-informes-api --policy-name finanzas-informes-api --policy-document file://infra/politicas/finanzas-informes-api/permisos.json --profile finanzas
# --environment REEMPLAZA todas las variables: se leyeron antes y se envían todas.
aws lambda get-function-configuration --function-name finanzas-informes-api --profile finanzas --query 'Environment.Variables'
aws lambda update-function-configuration --function-name finanzas-informes-api --environment 'Variables={POWERTOOLS_LOG_LEVEL=INFO,POWERTOOLS_METRICS_NAMESPACE=finanzas,TABLA_DATOS=finanzas-datos,TABLA_IDEMPOTENCIA=finanzas-idempotencia}' --profile finanzas
aws lambda wait function-updated --function-name finanzas-informes-api --profile finanzas
scripts/empaquetar-lambda.sh transacciones
scripts/empaquetar-lambda.sh plantillas
scripts/empaquetar-lambda.sh informes
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas --query CodeSha256 --output text
# → GkBWn/9ywd/+HZlV6uc0tnppYzR9INjLKWJ9gbO+xzU=
aws lambda update-function-code --function-name finanzas-plantillas-api --zip-file fileb://dist/plantillas.zip --profile finanzas --query CodeSha256 --output text
# → QCbgG7HDGrpnw5gpfE2pr8yT0kZpY+DHy5fnp2IHTnk=
aws lambda update-function-code --function-name finanzas-informes-api --zip-file fileb://dist/informes.zip --profile finanzas --query CodeSha256 --output text
# → lKdsJ87+rIKUapk4zLuys3TZEBGxr3mZjnsmrN0V+ls=

# Prueba de extremo a extremo (0 fallos) y regresión de las etapas 2 a 5 (0 fallos cada una).
# Las variables API_URL, COGNITO_USER_POOL_ID y COGNITO_CLIENTE_PRUEBAS_ID: ver registro-recursos.md.
scripts/probar-cupo.sh
scripts/probar-api-transacciones.sh
scripts/probar-api-plantillas.sh
scripts/probar-eventos.sh

# ---------------------------------------------------------------------------
# A1 Throttling por ruta (lo ejecutó el usuario, 07/12/2026)
# ---------------------------------------------------------------------------
# Lo estricto por defecto (escrituras y rutas nuevas); las 6 rutas GET, a 5 / 10.
aws apigatewayv2 update-stage --api-id z95mnpns7e --stage-name '$default' --default-route-settings ThrottlingRateLimit=1,ThrottlingBurstLimit=5 --route-settings '{"GET /v1/transacciones":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/transacciones/{fecha}/{id}":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/plantillas":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/plantillas/{id}":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/informes/resumen":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/informes/evolucion":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10}}' --profile finanzas
aws apigatewayv2 get-stage --api-id z95mnpns7e --stage-name '$default' --profile finanzas --query '{porDefecto:DefaultRouteSettings,rutas:RouteSettings}'
# Medición (script temporal, no guardado): 20 PUT seguidos → 8 pasan y 12 dan 429 de API
# Gateway; 30 GET seguidos → 30 pasan. 15 peticiones simultáneas → 503 (concurrencia de Lambda
# de la cuenta, 10). Detalle en el ADR 0019, "Lo medido".
# Regresión con el límite activo (0 fallos en las cuatro):
scripts/probar-cupo.sh
scripts/probar-api-transacciones.sh
scripts/probar-api-plantillas.sh
scripts/probar-eventos.sh
