#!/bin/bash
# Etapa 2: Transacciones (API, sin login aún).
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos.
# Cada comando va en una sola línea: el guardián da falsos positivos con `aws` partido con `\`.
echo "Esto es un registro de comandos, no un script ejecutable." >&2
exit 1

# ---------------------------------------------------------------------------
# 0. Comprobaciones previas (solo lectura)
# ---------------------------------------------------------------------------
aws sts get-caller-identity --profile finanzas
# ARN de la capa gestionada de Powertools 3.41.0 (la misma versión que pyproject.toml, ADR 0010).
aws ssm get-parameter --name /aws/service/powertools/python/arm64/python3.13/3.41.0 --profile finanzas --query Parameter.Value --output text
# Concurrencia de la cuenta: 10 (y 10 sin reservar). Lambda exige dejar siempre 10 sin
# reservar, así que hoy no se puede reservar concurrencia (afecta a la etapa 8).
aws lambda get-account-settings --profile finanzas

# ---------------------------------------------------------------------------
# 1. Grupo de logs de la Lambda (antes que la función)
# ---------------------------------------------------------------------------
# Si lo creara Lambda, nacería con retención infinita y sin etiquetas; además, el rol no
# tendrá logs:CreateLogGroup. La retención va en una llamada aparte.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-transacciones-api --tags Proyecto=finanzas-app,Etapa=2,Contexto=transacciones,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-transacciones-api --retention-in-days 7 --profile finanzas
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/finanzas-transacciones-api --profile finanzas

# ---------------------------------------------------------------------------
# 2. Rol de ejecución de la Lambda y su política en línea (mínimo privilegio)
# ---------------------------------------------------------------------------
# Las políticas viven en infra/politicas/ (Terraform las leerá con file()). Antes de crear,
# se validan con IAM Access Analyzer (gratis, solo lectura): sin hallazgos.
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-transacciones-api/permisos.json --profile finanzas
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-transacciones-api/confianza.json --profile finanzas
# Descripción sin tildes (IAM solo admite ASCII ahí) ni paréntesis (falso positivo del guardián).
aws iam create-role --role-name finanzas-transacciones-api --assume-role-policy-document file://infra/politicas/finanzas-transacciones-api/confianza.json --description "Rol de ejecucion de la Lambda finanzas-transacciones-api, etapa 2" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=2 Key=Contexto,Value=transacciones Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-transacciones-api --policy-name finanzas-transacciones-api --policy-document file://infra/politicas/finanzas-transacciones-api/permisos.json --profile finanzas
# Verificación: la política guardada en AWS es idéntica al archivo del repositorio.
aws iam get-role-policy --role-name finanzas-transacciones-api --policy-name finanzas-transacciones-api --profile finanzas
aws iam list-attached-role-policies --role-name finanzas-transacciones-api --profile finanzas   # vacía

# ---------------------------------------------------------------------------
# 3. Función Lambda
# ---------------------------------------------------------------------------
# Zip reproducible con solo compartido/ y el contexto (ADR 0010). Imprime el SHA-256 en
# base64, el mismo formato que CodeSha256: así se comprueba qué código hay en AWS.
make empaquetar
# Descripción sin paréntesis (falso positivo del guardián).
aws lambda create-function --function-name finanzas-transacciones-api --description "API HTTP de transacciones, etapa 2" --runtime python3.13 --architectures arm64 --handler contextos.transacciones.entrada.api.handler --role arn:aws:iam::211107604348:role/finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,TABLA_IDEMPOTENCIA=finanzas-idempotencia,POWERTOOLS_SERVICE_NAME=transacciones,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=2,Contexto=transacciones,GestionadoPor=cli --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-transacciones-api --profile finanzas
aws lambda get-function --function-name finanzas-transacciones-api --profile finanzas   # CodeSha256 = el del zip

# Prueba directa, sin API: un GET del mes con un usuario ficticio (no escribe). El evento
# (HTTP API 2.0) se genera con tests/integracion/transacciones/eventos_http.py.
# Resultado: 200 con {"mes":"2026-12","transacciones":[]}. Los JSON se escribieron en una
# carpeta temporal (nunca en el repositorio: con datos reales llevarían importes); además,
# .gitignore excluye evento-*.json y respuesta-*.json desde la revisión de la etapa 2.
aws lambda invoke --function-name finanzas-transacciones-api --payload fileb://evento-get.json --profile finanzas respuesta-get.json
# Log de arranque en frío: boto3 y botocore 1.42.97 en el runtime, Powertools 3.41.0.
aws logs filter-log-events --log-group-name /aws/lambda/finanzas-transacciones-api --filter-pattern '"Arranque"' --profile finanzas

# ---------------------------------------------------------------------------
# 4. HTTP API (ADR 0008)
# ---------------------------------------------------------------------------
# a. La API, con CORS. ExposeHeaders: sin etag y location, el navegador no deja leerlas.
aws apigatewayv2 create-api --name finanzas-api --protocol-type HTTP --description "API HTTP de finanzas-app" --cors-configuration '{"AllowOrigins":["http://localhost:5173"],"AllowMethods":["GET","POST","PUT","DELETE"],"AllowHeaders":["content-type","idempotency-key","if-match","x-usuario-prueba"],"ExposeHeaders":["etag","location"],"MaxAge":300}' --tags Proyecto=finanzas-app,Etapa=2,Contexto=plataforma,GestionadoPor=cli --profile finanzas
# → ApiId z95mnpns7e

# f. Grupo de logs de acceso (antes que el stage que lo usa), 7 días.
aws logs create-log-group --log-group-name /aws/apigateway/finanzas-api --tags Proyecto=finanzas-app,Etapa=2,Contexto=plataforma,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/apigateway/finanzas-api --retention-in-days 7 --profile finanzas

# b. Integración con la Lambda: payload 2.0, 12 s (algo más que los 10 s de la Lambda).
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY --integration-uri arn:aws:lambda:eu-south-2:211107604348:function:finanzas-transacciones-api --payload-format-version 2.0 --timeout-in-millis 12000 --description "Lambda finanzas-transacciones-api" --profile finanzas
# → IntegrationId 4cu74w1

# c. Las 5 rutas, explícitas (sin $default: lo demás da 404 sin invocar la Lambda).
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/transacciones" --target integrations/4cu74w1 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "POST /v1/transacciones" --target integrations/4cu74w1 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/transacciones/{fecha}/{id}" --target integrations/4cu74w1 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "PUT /v1/transacciones/{fecha}/{id}" --target integrations/4cu74w1 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "DELETE /v1/transacciones/{fecha}/{id}" --target integrations/4cu74w1 --profile finanzas

# d. Stage $default: despliegue automático, throttling 5/s (ráfaga 10) y logs de acceso
#    en JSON sin IP ni cabeceras. $context... va entre comillas simples: la shell no lo toca.
aws apigatewayv2 create-stage --api-id z95mnpns7e --stage-name '$default' --auto-deploy --default-route-settings ThrottlingBurstLimit=10,ThrottlingRateLimit=5 --access-log-settings '{"DestinationArn":"arn:aws:logs:eu-south-2:211107604348:log-group:/aws/apigateway/finanzas-api","Format":"{\"requestId\":\"$context.requestId\",\"time\":\"$context.requestTime\",\"routeKey\":\"$context.routeKey\",\"status\":\"$context.status\",\"latencyMs\":\"$context.responseLatency\",\"integrationStatus\":\"$context.integrationStatus\",\"integrationLatencyMs\":\"$context.integrationLatency\",\"integrationError\":\"$context.integrationErrorMessage\",\"error\":\"$context.error.message\"}"}' --tags Proyecto=finanzas-app,Etapa=2,Contexto=plataforma,GestionadoPor=cli --profile finanzas
# El rol vinculado AWSServiceRoleForAPIGateway ya existía (2026-10-01): no es del proyecto.
aws iam get-role --role-name AWSServiceRoleForAPIGateway --profile finanzas

# e. Permiso para que esta API (y solo esta, y solo sus rutas de transacciones) invoque la Lambda.
aws lambda add-permission --function-name finanzas-transacciones-api --statement-id apigateway-finanzas-api-transacciones --action lambda:InvokeFunction --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:eu-south-2:211107604348:z95mnpns7e/*/*/v1/transacciones*" --source-account 211107604348 --profile finanzas

# Comprobación rápida: GET del mes (200, lista vacía) y una ruta que no existe (404).
curl -i "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/transacciones?mes=2026-12" -H "x-usuario-prueba: 00000000-0000-4000-8000-000000000001"
curl -i "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/otra-cosa"

# ---------------------------------------------------------------------------
# 5. Prueba de extremo a extremo (criterio de "terminado" de la etapa 2)
# ---------------------------------------------------------------------------
# Antes: el código desplegado es el del repositorio (mismo CodeSha256 que make empaquetar).
aws lambda get-function --function-name finanzas-transacciones-api --profile finanzas --query Configuration.CodeSha256
# 29 comprobaciones con curl, datos ficticios y un usuario nuevo; borra lo que crea.
# Resultado (2026-12-03): 29/29. Crear, repetir con la misma clave (no duplica), misma clave y
# otro cuerpo (422), mismo id y otra clave (409), If-Match viejo (412), sin If-Match (428),
# If-Match * (400), mover de fecha (Location nueva, 404 en la vieja, fuera del mes viejo),
# validación (400 problem+json), sin usuario (401), CORS y DELETE (412, 204, 404).
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com scripts/probar-api-transacciones.sh
# Después (solo lectura): 0 ítems del usuario de prueba, métrica TransaccionesRegistradas
# publicada, ni la nota ni el importe en los logs de la Lambda, y los logs de acceso sin IP
# (llegan con unos minutos de retraso).
aws cloudwatch list-metrics --namespace finanzas --profile finanzas
aws logs filter-log-events --log-group-name /aws/lambda/finanzas-transacciones-api --filter-pattern '"Dato ficticio"' --profile finanzas
aws logs filter-log-events --log-group-name /aws/apigateway/finanzas-api --limit 1 --profile finanzas

# ---------------------------------------------------------------------------
# 6. Correcciones de la revisión de cierre (revisores de arquitectura y seguridad)
# ---------------------------------------------------------------------------
# a. Código nuevo: reintentos de boto3, conflictos de transacción, límites en el borde,
#    decoded_body, prefijo fijo de idempotencia... CodeSha256 comprobado igual al zip.
make empaquetar
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name finanzas-transacciones-api --profile finanzas
# b. Idempotencia solo con su prefijo (LeadingKeys transacciones-api.*), después del código
#    que lo usa. Validada antes con Access Analyzer; idéntica al archivo tras aplicarla.
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-transacciones-api/permisos.json --profile finanzas
aws iam put-role-policy --role-name finanzas-transacciones-api --policy-name finanzas-transacciones-api --policy-document file://infra/politicas/finanzas-transacciones-api/permisos.json --profile finanzas
# Simulador de IAM (solo lectura): su prefijo → allowed; el de otra Lambda, el antiguo de
# Powertools o la PK SISTEMA de finanzas-datos → implicitDeny.
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-transacciones-api --action-names dynamodb:PutItem --resource-arns arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-idempotencia --context-entries "ContextKeyName=dynamodb:LeadingKeys,ContextKeyValues=plantillas-api.registrar#abc123,ContextKeyType=stringList" --profile finanzas
# c. Techos de capacidad bajo demanda (gratis): acotan el coste de un abuso.
aws dynamodb update-table --table-name finanzas-datos --on-demand-throughput MaxReadRequestUnits=50,MaxWriteRequestUnits=25 --profile finanzas
aws dynamodb wait table-exists --table-name finanzas-datos --profile finanzas
aws dynamodb update-table --table-name finanzas-datos --global-secondary-index-updates '[{"Update":{"IndexName":"GSI1","OnDemandThroughput":{"MaxReadRequestUnits":25,"MaxWriteRequestUnits":25}}}]' --profile finanzas
aws dynamodb update-table --table-name finanzas-idempotencia --on-demand-throughput MaxReadRequestUnits=25,MaxWriteRequestUnits=25 --profile finanzas
aws dynamodb describe-table --table-name finanzas-datos --profile finanzas --query 'Table.{Techo:OnDemandThroughput,GSI:GlobalSecondaryIndexes[].OnDemandThroughput}'
# d. Prueba de extremo a extremo de nuevo, con todo aplicado: 29/29.
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com scripts/probar-api-transacciones.sh
