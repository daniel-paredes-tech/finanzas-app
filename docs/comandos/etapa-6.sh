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

# ---------------------------------------------------------------------------
# A2 Alarmas: tema SNS, suscripción y 8 alarmas (ADR 0019)
# ---------------------------------------------------------------------------
# Tema destino de las alarmas: sin cifrado (KMS propio prohibido; con aws/sns CloudWatch no
# podría publicar) y con la política por defecto.
aws sns create-topic --name finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
# Suscripción por email: AWS envía un enlace de confirmación; hasta aceptarlo no llega nada.
aws sns subscribe --topic-arn arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --protocol email --notification-endpoint "<EMAIL_ALARMAS>" --profile finanzas
# Las 8 alarmas. Ejecutado con bash (no zsh): zsh no separa en palabras una variable sin
# comillas, y el primer intento con zsh falló sin crear nada. Por eso aquí van una a una.
# Común: periodo 300 s, 1 periodo, notBreaching, solo AlarmActions, etiquetas obligatorias.
aws cloudwatch put-metric-alarm --alarm-name finanzas-api-trafico --namespace AWS/ApiGateway --metric-name Count --dimensions Name=ApiId,Value=z95mnpns7e --statistic Sum --period 300 --evaluation-periods 1 --threshold 1500 --comparison-operator GreaterThanThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-api-errores --namespace AWS/ApiGateway --metric-name 5xx --dimensions Name=ApiId,Value=z95mnpns7e --statistic Sum --period 300 --evaluation-periods 1 --threshold 5 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-datos-throttling --namespace AWS/DynamoDB --metric-name WriteMaxOnDemandThroughputThrottleEvents --dimensions Name=TableName,Value=finanzas-datos --statistic Sum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-lambda-throttles --namespace AWS/Lambda --metric-name Throttles --statistic Sum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-lambda-errores --namespace AWS/Lambda --metric-name Errors --statistic Sum --period 300 --evaluation-periods 1 --threshold 10 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-publicador-fallidos --namespace AWS/SQS --metric-name ApproximateNumberOfMessagesVisible --dimensions Name=QueueName,Value=finanzas-publicador-fallidos --statistic Maximum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-proyector-resumen-fallidos --namespace AWS/SQS --metric-name ApproximateNumberOfMessagesVisible --dimensions Name=QueueName,Value=finanzas-proyector-resumen-fallidos --statistic Maximum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-proyector-etiquetas-fallidos --namespace AWS/SQS --metric-name ApproximateNumberOfMessagesVisible --dimensions Name=QueueName,Value=finanzas-proyector-etiquetas-fallidos --statistic Maximum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch describe-alarms --alarm-name-prefix finanzas- --profile finanzas --query 'MetricAlarms[].[AlarmName,StateValue]'

# ---------------------------------------------------------------------------
# A3 Cost Anomaly Detection (cada llamada a la API ce cuesta 0,01 $)
# ---------------------------------------------------------------------------
# AWS ya había creado Default-Services-Monitor: se reutiliza.
aws ce get-anomaly-monitors --profile finanzas --query 'AnomalyMonitors[0].MonitorArn' --output text
aws ce create-anomaly-subscription --anomaly-subscription '{"SubscriptionName":"finanzas-anomalias","MonitorArnList":["arn:aws:ce::211107604348:anomalymonitor/7faa5264-a98d-429f-929e-3d41f06d1c05"],"Subscribers":[{"Type":"EMAIL","Address":"<EMAIL_ALARMAS>"}],"Frequency":"DAILY","ThresholdExpression":{"Dimensions":{"Key":"ANOMALY_TOTAL_IMPACT_ABSOLUTE","Values":["1"],"MatchOptions":["GREATER_THAN_OR_EQUAL"]}}}' --resource-tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas

# ---------------------------------------------------------------------------
# A5 Acción de Budgets: corte automático a 10 $ reales (último recurso)
# ---------------------------------------------------------------------------
# Validación gratuita de las políticas antes de crearlas (sin hallazgos).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-cortar-app/permisos.json --profile finanzas
# Sin paréntesis en las descripciones: el guardián los toma por subexpresiones.
aws iam create-policy --policy-name finanzas-cortar-app --description "Corte de emergencia del gasto, Deny para las Lambdas, ADR 0019" --policy-document file://infra/politicas/finanzas-cortar-app/permisos.json --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws iam create-role --role-name finanzas-budgets-accion --description "Lo asume AWS Budgets para adjuntar finanzas-cortar-app, ADR 0019" --assume-role-policy-document file://infra/politicas/finanzas-budgets-accion/confianza.json --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets create-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --notification-type ACTUAL --action-type APPLY_IAM_POLICY --action-threshold ActionThresholdValue=10,ActionThresholdType=ABSOLUTE_VALUE --definition '{"IamActionDefinition":{"PolicyArn":"arn:aws:iam::211107604348:policy/finanzas-cortar-app","Roles":["finanzas-transacciones-api","finanzas-plantillas-api","finanzas-informes-api","finanzas-proyector-resumen","finanzas-proyector-etiquetas","finanzas-publicador-eventos"]}}' --execution-role-arn arn:aws:iam::211107604348:role/finanzas-budgets-accion --approval-model AUTOMATIC --subscribers SubscriptionType=EMAIL,Address="<EMAIL_ALARMAS>" --profile finanzas
# → ActionId 8ef11919-e472-45cf-b308-6960641734da, estado STANDBY.
aws budgets describe-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --profile finanzas --query 'Action.Status'
# Si llega a actuar, NO se deshace sola. Tras resolver la causa:
# aws budgets execute-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --execution-type REVERSE_BUDGET_ACTION --profile finanzas

# ---------------------------------------------------------------------------
# A4 Prueba del corte manual (la ejecutó el usuario: el clasificador del modo automático no
#    deja a Claude apagar la app)
# ---------------------------------------------------------------------------
export CUENTA_AWS_ESPERADA=211107604348
scripts/apagar-app.sh
for i in $(seq 50); do curl -s -o /dev/null -w '%{http_code}\n' https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/informes/resumen; done | sort | uniq -c
# → 50 × 404. Sin logs de acceso ni datos de Count entre las 12:05 y las 12:35 UTC.
scripts/encender-app.sh
# → sin token, 401 otra vez; scripts/probar-cupo.sh con 0 fallos; sus peticiones sí aparecen en los logs.

# ---------------------------------------------------------------------------
# B Proyección y comparativa (ADR 0021)
# ---------------------------------------------------------------------------
# Dos rutas más con la integración y el authorizer existentes. El permiso de invocación de la
# etapa 5 ya cubre GET /v1/informes/*.
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/informes/proyeccion" --target integrations/tcl6f1r --authorization-type JWT --authorizer-id o3q6si --profile finanzas
# → h0vcc91
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/informes/comparativa" --target integrations/tcl6f1r --authorization-type JWT --authorizer-id o3q6si --profile finanzas
# → e7glzb0
# Su límite de lectura (5 / 10). Se envían las 8 rutas GET: la documentación no deja claro si
# --route-settings añade o reemplaza, y así el resultado es el mismo en los dos casos.
aws apigatewayv2 update-stage --api-id z95mnpns7e --stage-name '$default' --route-settings '{"GET /v1/transacciones":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/transacciones/{fecha}/{id}":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/plantillas":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/plantillas/{id}":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/informes/resumen":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/informes/evolucion":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/informes/proyeccion":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10},"GET /v1/informes/comparativa":{"ThrottlingRateLimit":5,"ThrottlingBurstLimit":10}}' --profile finanzas
# Las tres Lambdas de informes comparten zip: se despliegan juntas.
scripts/empaquetar-lambda.sh informes
aws lambda update-function-code --function-name finanzas-informes-api --zip-file fileb://dist/informes.zip --profile finanzas --query CodeSha256 --output text
aws lambda update-function-code --function-name finanzas-proyector-resumen --zip-file fileb://dist/informes.zip --profile finanzas --query CodeSha256 --output text
aws lambda update-function-code --function-name finanzas-proyector-etiquetas --zip-file fileb://dist/informes.zip --profile finanzas --query CodeSha256 --output text
# → dPKkbZFwqz0HdBbr5eVXxweBIzx/7vP82ml1Ent4rVc= en las tres
scripts/deploy-frontend.sh
# Pruebas: 0 fallos en las dos (y ninguna alarma disparada).
scripts/probar-proyeccion.sh
scripts/probar-eventos.sh
