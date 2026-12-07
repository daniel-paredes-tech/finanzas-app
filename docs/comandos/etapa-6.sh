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

# ---------------------------------------------------------------------------
# C Contador de usos de las plantillas (ADR 0018). Como los proyectores de la etapa 5.
# ---------------------------------------------------------------------------
# Validación previa (0 hallazgos en las tres).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-contador-usos-plantillas/permisos.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-contador-usos-plantillas/confianza.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas --query 'length(findings)'
# 1-2. Logs (antes que la función), rol y política.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-contador-usos-plantillas --tags Proyecto=finanzas-app,Etapa=6,Contexto=plantillas,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-contador-usos-plantillas --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-contador-usos-plantillas --assume-role-policy-document file://infra/politicas/finanzas-contador-usos-plantillas/confianza.json --description "Rol de ejecucion de la Lambda finanzas-contador-usos-plantillas, etapa 6" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plantillas Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-contador-usos-plantillas --policy-name finanzas-contador-usos-plantillas --policy-document file://infra/politicas/finanzas-contador-usos-plantillas/permisos.json --profile finanzas
# 3. Cola de fallidos. Atributos generados con jq en una carpeta temporal:
#    {MessageRetentionPeriod: "345600", SqsManagedSseEnabled: "true", Policy: <cola-fallidos.json como texto>}
aws sqs create-queue --queue-name finanzas-contador-usos-plantillas-fallidos --attributes "file://<TEMPORAL>/atributos-cola.json" --tags Proyecto=finanzas-app,Etapa=6,Contexto=plantillas,GestionadoPor=cli --profile finanzas
# 4. La función y su prueba de humo (evento sin el source del contrato → EventoNoValido, sin escribir).
scripts/empaquetar-lambda.sh plantillas
aws lambda create-function --function-name finanzas-contador-usos-plantillas --description "Contador de usos de las plantillas, etapa 6, ADR 0018" --runtime python3.13 --architectures arm64 --handler contextos.plantillas.entrada.contador_usos.handler --role arn:aws:iam::211107604348:role/finanzas-contador-usos-plantillas --zip-file fileb://dist/plantillas.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=6,Contexto=plantillas,GestionadoPor=cli --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-contador-usos-plantillas --profile finanzas
aws lambda invoke --function-name finanzas-contador-usos-plantillas --payload fileb://<TEMPORAL>/humo.json --profile finanzas <TEMPORAL>/respuesta.json
# 5-7. Invocación asíncrona, regla, permiso (antes que el destino) y destino.
aws lambda put-function-event-invoke-config --function-name finanzas-contador-usos-plantillas --maximum-retry-attempts 2 --maximum-event-age-in-seconds 3600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-contador-usos-plantillas-fallidos"}}' --profile finanzas
aws events put-rule --name finanzas-contador-usos-plantillas --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/patron-usos-plantillas.json --state ENABLED --description "Altas y bajas de transacciones con origen PLANTILLA hacia el contador de usos, etapa 6" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plantillas Key=GestionadoPor,Value=cli --profile finanzas
aws lambda add-permission --function-name finanzas-contador-usos-plantillas --statement-id eventbridge-finanzas-contador-usos-plantillas --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn arn:aws:events:eu-south-2:211107604348:rule/finanzas-eventos/finanzas-contador-usos-plantillas --source-account 211107604348 --profile finanzas
aws events put-targets --rule finanzas-contador-usos-plantillas --event-bus-name finanzas-eventos --targets '[{"Id":"lambda","Arn":"arn:aws:lambda:eu-south-2:211107604348:function:finanzas-contador-usos-plantillas","RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400},"DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:211107604348:finanzas-contador-usos-plantillas-fallidos"}}]' --profile finanzas
# Comprobación gratuita del patrón: PLANTILLA+Registrada → True; Modificada o MANUAL → False.
aws events test-event-pattern --event-pattern file://infra/eventos/patron-usos-plantillas.json --event "<EVENTO_DE_EJEMPLO>" --profile finanzas
# 8. Alarma de la cola (9.ª de 10 gratuitas).
aws cloudwatch put-metric-alarm --alarm-name finanzas-contador-usos-plantillas-fallidos --namespace AWS/SQS --metric-name ApproximateNumberOfMessagesVisible --dimensions Name=QueueName,Value=finanzas-contador-usos-plantillas-fallidos --statistic Maximum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=plantillas Key=GestionadoPor,Value=cli --profile finanzas
# 9. Corte de Budgets con el rol nuevo.
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets update-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --definition '{"IamActionDefinition":{"PolicyArn":"arn:aws:iam::211107604348:policy/finanzas-cortar-app","Roles":["finanzas-transacciones-api","finanzas-plantillas-api","finanzas-informes-api","finanzas-proyector-resumen","finanzas-proyector-etiquetas","finanzas-publicador-eventos","finanzas-contador-usos-plantillas"]}}' --profile finanzas
# 10. API de plantillas (devuelve usos) y web.
aws lambda update-function-code --function-name finanzas-plantillas-api --zip-file fileb://dist/plantillas.zip --profile finanzas --query CodeSha256 --output text
scripts/deploy-frontend.sh
# 11. Pruebas: probar-usos, probar-api-plantillas, probar-eventos y probar-cupo.
# Incidencia: con muchas pruebas el mismo día, el cupo diario de prueba-a llegó a 300 → 429 en
# todo. Desde entonces, obtener_tokens reinicia el cupo de los dos usuarios de prueba. La
# ejecución fallida de probar-eventos publicó dos eventos sin transacción (su lectura previa dio
# 404), que acabaron en las colas de los proyectores: ahora el script no publica si la lectura falla.
# Vaciado de las dos colas de los proyectores (solo 2 eventos defectuosos de prueba-a, sin
# transacción; con confirmación del usuario). Después, probar-eventos.sh con 0 fallos y las
# alarmas de vuelta en OK.
aws sqs purge-queue --queue-url https://sqs.eu-south-2.amazonaws.com/211107604348/finanzas-proyector-resumen-fallidos --profile finanzas
aws sqs purge-queue --queue-url https://sqs.eu-south-2.amazonaws.com/211107604348/finanzas-proyector-etiquetas-fallidos --profile finanzas

# ---------------------------------------------------------------------------
# D Importación de CSV (ADR 0020)
# ---------------------------------------------------------------------------
# D0 Para no pasar de 10 alarmas (gratis), se borra la más redundante (decisión del usuario).
aws cloudwatch delete-alarms --alarm-names finanzas-lambda-throttles --profile finanzas
# D1 Bucket de los CSV (sufijo aleatorio: openssl rand -hex 4).
aws s3api create-bucket --bucket finanzas-importaciones-48109cfd --create-bucket-configuration LocationConstraint=eu-south-2 --profile finanzas
aws s3api put-public-access-block --bucket finanzas-importaciones-48109cfd --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true --profile finanzas
aws s3api put-bucket-encryption --bucket finanzas-importaciones-48109cfd --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"},"BucketKeyEnabled":false}]}' --profile finanzas
aws s3api put-bucket-lifecycle-configuration --bucket finanzas-importaciones-48109cfd --lifecycle-configuration file://infra/s3/importaciones/ciclo-de-vida.json --profile finanzas
aws s3api put-bucket-cors --bucket finanzas-importaciones-48109cfd --cors-configuration file://infra/s3/importaciones/cors.json --profile finanzas
aws s3api put-bucket-policy --bucket finanzas-importaciones-48109cfd --policy file://infra/s3/importaciones/politica.json --profile finanzas
aws s3api put-bucket-tagging --bucket finanzas-importaciones-48109cfd --tagging 'TagSet=[{Key=Proyecto,Value=finanzas-app},{Key=Etapa,Value=6},{Key=Contexto,Value=importacion},{Key=GestionadoPor,Value=cli}]' --profile finanzas
# D2 Colas. Atributos generados con jq (la política como texto); en la de solicitudes, además
#    VisibilityTimeout 180 y RedrivePolicy {deadLetterTargetArn: ...-fallidos, maxReceiveCount: 3}.
aws sqs create-queue --queue-name finanzas-importacion-fallidos --attributes "file://<TEMPORAL>/a1.json" --tags Proyecto=finanzas-app,Etapa=6,Contexto=importacion,GestionadoPor=cli --profile finanzas
aws sqs create-queue --queue-name finanzas-solicitudes-transacciones-fallidos --attributes "file://<TEMPORAL>/a2.json" --tags Proyecto=finanzas-app,Etapa=6,Contexto=transacciones,GestionadoPor=cli --profile finanzas
aws sqs create-queue --queue-name finanzas-solicitudes-transacciones --attributes "file://<TEMPORAL>/a3.json" --tags Proyecto=finanzas-app,Etapa=6,Contexto=transacciones,GestionadoPor=cli --profile finanzas
# D3 Por cada N (importacion-api, procesador-importacion, proyector-huellas-importacion con
#    Contexto=importacion; solicitudes-transacciones con Contexto=transacciones): logs, rol y política.
aws logs create-log-group --log-group-name "/aws/lambda/${N}" --tags "Proyecto=finanzas-app,Etapa=6,Contexto=${CTX},GestionadoPor=cli" --profile finanzas
aws logs put-retention-policy --log-group-name "/aws/lambda/${N}" --retention-in-days 7 --profile finanzas
aws iam create-role --role-name "${N}" --assume-role-policy-document "file://infra/politicas/${N}/confianza.json" --description "Rol de ejecucion de la Lambda ${N}, etapa 6" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value="${CTX}" Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name "${N}" --policy-name "${N}" --policy-document "file://infra/politicas/${N}/permisos.json" --profile finanzas
# D4 Las funciones (create-function con los parámetros del registro; reintentando si el rol aún
#    no se ha propagado) y su prueba de humo con un evento que no cumple el contrato.
scripts/empaquetar-lambda.sh importacion
scripts/empaquetar-lambda.sh transacciones
aws lambda create-function --function-name finanzas-procesador-importacion --description "Procesador de los CSV importados, etapa 6, ADR 0020" --runtime python3.13 --architectures arm64 --handler contextos.importacion.entrada.procesador.handler --role arn:aws:iam::211107604348:role/finanzas-procesador-importacion --zip-file fileb://dist/importacion.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 180 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,BUCKET_IMPORTACIONES=finanzas-importaciones-48109cfd,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=6,Contexto=importacion,GestionadoPor=cli --profile finanzas
# (igual las otras tres; ver el registro para handler, timeout y variables)
aws lambda put-function-event-invoke-config --function-name finanzas-procesador-importacion --maximum-retry-attempts 2 --maximum-event-age-in-seconds 3600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-importacion-fallidos"}}' --profile finanzas
aws lambda put-function-event-invoke-config --function-name finanzas-proyector-huellas-importacion --maximum-retry-attempts 2 --maximum-event-age-in-seconds 3600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-importacion-fallidos"}}' --profile finanzas
# D5 Mapeo de la cola de solicitudes (dosificación, E4).
aws lambda create-event-source-mapping --function-name finanzas-solicitudes-transacciones --event-source-arn arn:aws:sqs:eu-south-2:211107604348:finanzas-solicitudes-transacciones --batch-size 10 --scaling-config MaximumConcurrency=2 --function-response-types ReportBatchItemFailures --tags Proyecto=finanzas-app,Etapa=6,Contexto=transacciones,GestionadoPor=cli --profile finanzas
# → 5477deaa-5c65-4a92-b5d3-8ac17aaae6dd
# D6 Reglas (patrones comprobados con test-event-pattern), permiso y destinos.
aws events put-rule --name finanzas-solicitudes-transacciones --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/patron-solicitudes.json --state ENABLED --description "TransaccionSolicitada hacia la cola de solicitudes de transacciones, etapa 6" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=transacciones Key=GestionadoPor,Value=cli --profile finanzas
aws events put-targets --rule finanzas-solicitudes-transacciones --event-bus-name finanzas-eventos --targets '[{"Id":"cola","Arn":"arn:aws:sqs:eu-south-2:211107604348:finanzas-solicitudes-transacciones","RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400},"DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:211107604348:finanzas-solicitudes-transacciones-fallidos"}}]' --profile finanzas
aws events put-rule --name finanzas-proyector-huellas-importacion --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/patron-huellas-importacion.json --state ENABLED --description "Transacciones no importadas hacia las huellas de importacion, etapa 6" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=importacion Key=GestionadoPor,Value=cli --profile finanzas
aws lambda add-permission --function-name finanzas-proyector-huellas-importacion --statement-id eventbridge-finanzas-proyector-huellas-importacion --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn arn:aws:events:eu-south-2:211107604348:rule/finanzas-eventos/finanzas-proyector-huellas-importacion --source-account 211107604348 --profile finanzas
aws events put-targets --rule finanzas-proyector-huellas-importacion --event-bus-name finanzas-eventos --targets '[{"Id":"lambda","Arn":"arn:aws:lambda:eu-south-2:211107604348:function:finanzas-proyector-huellas-importacion","RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400},"DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:211107604348:finanzas-importacion-fallidos"}}]' --profile finanzas
# D7 API: integración, permiso, rutas y el límite de las 9 rutas GET (5 / 10).
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY --integration-uri arn:aws:lambda:eu-south-2:211107604348:function:finanzas-importacion-api --payload-format-version 2.0 --timeout-in-millis 12000 --profile finanzas
# → f3d7fpp
aws lambda add-permission --function-name finanzas-importacion-api --statement-id apigateway-finanzas-api-importaciones --action lambda:InvokeFunction --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:eu-south-2:211107604348:z95mnpns7e/*/*/v1/importaciones/*" --source-account 211107604348 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "POST /v1/importaciones/url-subida" --target integrations/f3d7fpp --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/importaciones/{id}" --target integrations/f3d7fpp --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 update-stage --api-id z95mnpns7e --stage-name '$default' --route-settings "<LAS 9 RUTAS GET A 5/10, COMO EN EL BLOQUE B + GET /v1/importaciones/{id}>" --profile finanzas
# D8 Notificación de S3 (permiso antes) y las dos alarmas (10 de 10).
aws lambda add-permission --function-name finanzas-procesador-importacion --statement-id s3-finanzas-importaciones --action lambda:InvokeFunction --principal s3.amazonaws.com --source-arn arn:aws:s3:::finanzas-importaciones-48109cfd --source-account 211107604348 --profile finanzas
aws s3api put-bucket-notification-configuration --bucket finanzas-importaciones-48109cfd --notification-configuration file://infra/s3/importaciones/notificacion.json --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-importacion-fallidos --namespace AWS/SQS --metric-name ApproximateNumberOfMessagesVisible --dimensions Name=QueueName,Value=finanzas-importacion-fallidos --statistic Maximum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=importacion Key=GestionadoPor,Value=cli --profile finanzas
aws cloudwatch put-metric-alarm --alarm-name finanzas-solicitudes-transacciones-fallidos --namespace AWS/SQS --metric-name ApproximateNumberOfMessagesVisible --dimensions Name=QueueName,Value=finanzas-solicitudes-transacciones-fallidos --statistic Maximum --period 300 --evaluation-periods 1 --threshold 1 --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching --alarm-actions arn:aws:sns:eu-south-2:211107604348:finanzas-alarmas --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=6 Key=Contexto,Value=transacciones Key=GestionadoPor,Value=cli --profile finanzas
# D9 Publicador: PRIMERO el código con el traductor nuevo y DESPUÉS el filtro (si no, el código
#    viejo recibiría solicitudes sin traductor y las ignoraría).
scripts/empaquetar-lambda.sh plataforma
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
aws lambda update-event-source-mapping --uuid e6df3c79-1d23-482f-83c3-8269770b4fb6 --filter-criteria file://infra/eventos/filtro-publicador.json --profile finanzas
# D10 Transacciones-api (marca de borrado) y la condición ReturnValues en las tres políticas
#     (hallazgo de Access Analyzer: DYNAMODB_ATTRIBUTES_WITHOUT_RETURN_VALUES).
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas
aws iam put-role-policy --role-name finanzas-transacciones-api --policy-name finanzas-transacciones-api --policy-document file://infra/politicas/finanzas-transacciones-api/permisos.json --profile finanzas
aws iam put-role-policy --role-name finanzas-plantillas-api --policy-name finanzas-plantillas-api --policy-document file://infra/politicas/finanzas-plantillas-api/permisos.json --profile finanzas
aws iam put-role-policy --role-name finanzas-informes-api --policy-name finanzas-informes-api --policy-document file://infra/politicas/finanzas-informes-api/permisos.json --profile finanzas
# D11 CSP de CloudFront (con el ETag actual) y corte de Budgets con los 4 roles (11 en total).
aws cloudfront get-response-headers-policy --id 71f2626b-236c-4ed1-8e63-ecca3f37871b --profile finanzas --query ETag --output text
aws cloudfront update-response-headers-policy --id 71f2626b-236c-4ed1-8e63-ecca3f37871b --if-match "<ETAG>" --response-headers-policy-config file://infra/cloudfront/cabeceras-seguridad.json --profile finanzas
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets update-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --definition "<IamActionDefinition CON LOS 11 ROLES DE infra/politicas/finanzas-budgets-accion/permisos.json>" --profile finanzas
scripts/deploy-frontend.sh
# D12 Pruebas: probar-importacion (0 fallos; 500 filas en unos 3 minutos) y las seis regresiones
#     (0 fallos y la tabla a 0 tras añadir IMPHUELLA# a la limpieza común).
scripts/probar-importacion.sh

# D13 Correcciones de la revisión al cerrar la etapa (07/12/2026): A-B1 (guarda TXID#), A-B2
#     (upcasters en los adaptadores nuevos), S-B1 (etag del archivo e If-Match) y las
#     recomendaciones Sec R1, Sec R5, Arch R5 y Arch R8.
#     PRIMERO el código (el viejo usaba ConditionCheckItem) y DESPUÉS los permisos.
for c in transacciones plantillas informes importacion plataforma; do scripts/empaquetar-lambda.sh "$c"; done
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-solicitudes-transacciones --zip-file fileb://dist/transacciones.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-plantillas-api --zip-file fileb://dist/plantillas.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-contador-usos-plantillas --zip-file fileb://dist/plantillas.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-informes-api --zip-file fileb://dist/informes.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-proyector-resumen --zip-file fileb://dist/informes.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-proyector-etiquetas --zip-file fileb://dist/informes.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-importacion-api --zip-file fileb://dist/importacion.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-procesador-importacion --zip-file fileb://dist/importacion.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-proyector-huellas-importacion --zip-file fileb://dist/importacion.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
# Esperar a que las once terminen de actualizarse antes de tocar IAM (una por una).
aws lambda wait function-updated --function-name finanzas-solicitudes-transacciones --profile finanzas
# Solicitudes: solo PutItem (sin ConditionCheckItem).
aws iam put-role-policy --role-name finanzas-solicitudes-transacciones --policy-name finanzas-solicitudes-transacciones --policy-document file://infra/politicas/finanzas-solicitudes-transacciones/permisos.json --profile finanzas
# Corte de Budgets: nueva versión por defecto con sqs:ReceiveMessage (una gestionada admite 5).
aws iam create-policy-version --policy-arn arn:aws:iam::211107604348:policy/finanzas-cortar-app --policy-document file://infra/politicas/finanzas-cortar-app/permisos.json --set-as-default --profile finanzas
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-cortar-app/permisos.json --profile finanzas
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-solicitudes-transacciones/permisos.json --profile finanzas
# D14 Segunda revisión (sin bloqueantes): la guarda TXID# toma la hora de la transacción y el
#     lector de IMPORT# no lleva valores en sus errores. Se redespliegan los dos zips.
scripts/empaquetar-lambda.sh transacciones
scripts/empaquetar-lambda.sh importacion
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-solicitudes-transacciones --zip-file fileb://dist/transacciones.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-importacion-api --zip-file fileb://dist/importacion.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-procesador-importacion --zip-file fileb://dist/importacion.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-proyector-huellas-importacion --zip-file fileb://dist/importacion.zip --profile finanzas
# D15 Tras el cierre (08/12/2026, aprobado por el usuario): s3:ListBucket solo sobre el bucket de
#     importaciones, para que un CSV que no existe dé 404 (rechazada) y no 403 (cola de fallidos).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-procesador-importacion/permisos.json --profile finanzas
aws iam put-role-policy --role-name finanzas-procesador-importacion --policy-name finanzas-procesador-importacion --policy-document file://infra/politicas/finanzas-procesador-importacion/permisos.json --profile finanzas
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-procesador-importacion --action-names s3:ListBucket --resource-arns arn:aws:s3:::finanzas-importaciones-48109cfd --profile finanzas
