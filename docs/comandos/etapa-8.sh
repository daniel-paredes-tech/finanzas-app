#!/usr/bin/env bash
# Etapa 8: Tickets con IA.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos ni emails.
# Cada comando va en una sola línea (falsos positivos del guardián con `\`, `;` y paréntesis
# dentro de un texto) y con `--profile finanzas` escrito, nunca en una variable.

# ---------------------------------------------------------------------------
# Paso 1 Comprobaciones de Bedrock (solo lectura y dos invocaciones de prueba), 10/12/2026
# ---------------------------------------------------------------------------
# El registro de invocaciones debe estar desactivado (sin salida = sin configuración).
aws bedrock get-model-invocation-logging-configuration --region eu-south-2 --profile finanzas
# Perfiles de inferencia eu. y sus regiones de destino (van a la política IAM del procesador).
aws bedrock list-inference-profiles --region eu-south-2 --profile finanzas --query "inferenceProfileSummaries[?inferenceProfileId=='eu.anthropic.claude-haiku-5-5' || inferenceProfileId=='eu.amazon.nova-2-lite-v1:0'].{id:inferenceProfileId,estado:status,arn:inferenceProfileArn,destinos:models[].modelArn}" --output json
aws bedrock get-inference-profile --inference-profile-identifier eu.amazon.nova-2-lite-v1:0 --region eu-south-2 --profile finanzas --query "{estado:status,tipo:type,destinos:models[].modelArn}" --output json
# Cuotas: Haiku 5.5 a 0 en esta cuenta (defecto 10 M, L-47520EB7), también tras la verificación
# de la cuenta → D3 = Nova 2 Lite (8 M tokens/min, 200 peticiones/min).
aws service-quotas list-service-quotas --service-code bedrock --region eu-south-2 --profile finanzas --query "Quotas[?(contains(QuotaName,'Haiku 5.5') || contains(QuotaName,'Nova 2 Lite')) && contains(QuotaName,'ross-region')].[QuotaName,Value]" --output text
aws service-quotas list-aws-default-service-quotas --service-code bedrock --region eu-south-2 --profile finanzas --query "Quotas[?contains(QuotaName,'Haiku 5.5') && contains(QuotaName,'ross-region')].[QuotaName,Value,Adjustable,QuotaCode]" --output text
# Invocación de prueba con un ticket inventado (peticion.json, fuera del repositorio, la generó
# un script local con la imagen en base64 y la herramienta forzada). La primera dio "account is
# currently being verified" (verificación de la cuenta en el primer uso de Bedrock); repetida
# después, funcionó. La segunda, con el esquema del contrato (fecha y total tal como están
# impresos). La tercera, con el adaptador real ExtractorBedrock desde Python.
aws bedrock-runtime converse --model-id eu.amazon.nova-2-lite-v1:0 --cli-input-json file://peticion.json --region eu-south-2 --profile finanzas --query "{salida:output.message.content[?toolUse].toolUse.input, parada:stopReason, uso:usage, ms:metrics.latencyMs}" --output json

# ---------------------------------------------------------------------------
# Paso 4, bloque 1 Bucket de las fotos (ADR 0024), 10/12/2026
# ---------------------------------------------------------------------------
# Sufijo aleatorio (openssl rand -hex 4); antes, head-bucket dio 404 (nombre libre).
aws s3api create-bucket --bucket finanzas-tickets-340cec2e --create-bucket-configuration LocationConstraint=eu-south-2 --profile finanzas
# Nada se puede hacer público.
aws s3api put-public-access-block --bucket finanzas-tickets-340cec2e --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true --profile finanzas
# Cifrado en reposo SSE-S3 (gratis; KMS propio está prohibido por coste).
aws s3api put-bucket-encryption --bucket finanzas-tickets-340cec2e --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"},"BucketKeyEnabled":false}]}' --profile finanzas
# Fotos borradas a los 30 días; subidas multiparte a medias, al día.
aws s3api put-bucket-lifecycle-configuration --bucket finanzas-tickets-340cec2e --lifecycle-configuration file://infra/s3/tickets/ciclo-de-vida.json --profile finanzas
# El navegador sube con POST desde la web (y localhost en desarrollo).
aws s3api put-bucket-cors --bucket finanzas-tickets-340cec2e --cors-configuration file://infra/s3/tickets/cors.json --profile finanzas
# Deny a toda petición sin TLS.
aws s3api put-bucket-policy --bucket finanzas-tickets-340cec2e --policy file://infra/s3/tickets/politica.json --profile finanzas
aws s3api put-bucket-tagging --bucket finanzas-tickets-340cec2e --tagging 'TagSet=[{Key=Proyecto,Value=finanzas-app},{Key=Etapa,Value=8},{Key=Contexto,Value=tickets},{Key=GestionadoPor,Value=cli}]' --profile finanzas
# Comprobación (solo lectura): región, bloqueo público, cifrado, ciclo de vida, CORS, que no es
# público, propiedad y etiquetas. La política, comparada con el archivo: idéntica.
aws s3api get-bucket-policy-status --bucket finanzas-tickets-340cec2e --query PolicyStatus.IsPublic --output text --profile finanzas
aws s3api get-bucket-lifecycle-configuration --bucket finanzas-tickets-340cec2e --query 'Rules[0].[ID,Status,Expiration.Days,AbortIncompleteMultipartUpload.DaysAfterInitiation]' --output text --profile finanzas
aws s3api get-bucket-tagging --bucket finanzas-tickets-340cec2e --query 'TagSet[].[Key,Value]' --output text --profile finanzas

# ---------------------------------------------------------------------------
# Paso 4, bloque 2 Cola entre S3 y el procesador (D1, ADR 0025), 10/12/2026
# ---------------------------------------------------------------------------
# Política de la cola: solo el bucket de tickets de esta cuenta envía. Validación general con
# Access Analyzer: 0 hallazgos (no admite AWS::SQS::Queue como tipo de recurso).
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --policy-document file://infra/politicas/finanzas-procesador-tickets/cola.json --query 'findings[].[findingType,issueCode]' --output text --profile finanzas
# Atributos en archivos temporales (no se guardan):
#   a-fallidos.json: {"MessageRetentionPeriod":"345600","SqsManagedSseEnabled":"true"}
#   a-subidos.json: VisibilityTimeout 360, MessageRetentionPeriod 345600, SqsManagedSseEnabled,
#     RedrivePolicy {"deadLetterTargetArn": "...:finanzas-tickets-fallidos", "maxReceiveCount": 3}
#     y Policy = infra/politicas/finanzas-procesador-tickets/cola.json.
# Primero la de fallidos: el redrive de la otra la nombra.
aws sqs create-queue --queue-name finanzas-tickets-fallidos --attributes file://<TEMPORAL>/a-fallidos.json --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --profile finanzas
aws sqs create-queue --queue-name finanzas-tickets-subidos --attributes file://<TEMPORAL>/a-subidos.json --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --profile finanzas
# Al final la notificación: S3 comprueba que puede escribir en la cola (deja un s3:TestEvent).
aws s3api put-bucket-notification-configuration --bucket finanzas-tickets-340cec2e --notification-configuration file://infra/s3/tickets/notificacion.json --profile finanzas
# Comprobación (solo lectura): atributos, política comparada con el archivo (idéntica), etiquetas
# de las dos colas y la notificación.
aws sqs get-queue-attributes --queue-url https://sqs.eu-south-2.amazonaws.com/211107604348/finanzas-tickets-subidos --attribute-names QueueArn VisibilityTimeout MessageRetentionPeriod SqsManagedSseEnabled RedrivePolicy ApproximateNumberOfMessages --query Attributes --profile finanzas
aws s3api get-bucket-notification-configuration --bucket finanzas-tickets-340cec2e --query 'QueueConfigurations[0].[Id,QueueArn,Events[0],Filter.Key.FilterRules[0].Value]' --output text --profile finanzas

# ---------------------------------------------------------------------------
# Paso 4, bloque 3 Grupos de logs y roles de las tres Lambdas, 10/12/2026
# ---------------------------------------------------------------------------
# Validación previa con Access Analyzer: 0 hallazgos en permisos y confianza de los tres.
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-procesador-tickets/permisos.json --query 'findings[].[findingType,issueCode,findingDetails]' --output text --profile finanzas
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-procesador-tickets/confianza.json --query 'findings[].[findingType,issueCode]' --output text --profile finanzas
# (lo mismo con finanzas-tickets-api y finanzas-tickets-eventos)
# finanzas-tickets-api: grupo de logs (7 días) antes que la Lambda, rol y política en línea.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-tickets-api --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-tickets-api --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-tickets-api --assume-role-policy-document file://infra/politicas/finanzas-tickets-api/confianza.json --description "Rol de ejecucion de la Lambda finanzas-tickets-api, etapa 8" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=8 Key=Contexto,Value=tickets Key=GestionadoPor,Value=cli --query Role.Arn --output text --profile finanzas
aws iam put-role-policy --role-name finanzas-tickets-api --policy-name finanzas-tickets-api --policy-document file://infra/politicas/finanzas-tickets-api/permisos.json --profile finanzas
# finanzas-procesador-tickets: grupo de logs (7 días) antes que la Lambda, rol y política en línea.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-procesador-tickets --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-procesador-tickets --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-procesador-tickets --assume-role-policy-document file://infra/politicas/finanzas-procesador-tickets/confianza.json --description "Rol de ejecucion de la Lambda finanzas-procesador-tickets, etapa 8" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=8 Key=Contexto,Value=tickets Key=GestionadoPor,Value=cli --query Role.Arn --output text --profile finanzas
aws iam put-role-policy --role-name finanzas-procesador-tickets --policy-name finanzas-procesador-tickets --policy-document file://infra/politicas/finanzas-procesador-tickets/permisos.json --profile finanzas
# finanzas-tickets-eventos: grupo de logs (7 días) antes que la Lambda, rol y política en línea.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-tickets-eventos --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-tickets-eventos --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-tickets-eventos --assume-role-policy-document file://infra/politicas/finanzas-tickets-eventos/confianza.json --description "Rol de ejecucion de la Lambda finanzas-tickets-eventos, etapa 8" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=8 Key=Contexto,Value=tickets Key=GestionadoPor,Value=cli --query Role.Arn --output text --profile finanzas
aws iam put-role-policy --role-name finanzas-tickets-eventos --policy-name finanzas-tickets-eventos --policy-document file://infra/politicas/finanzas-tickets-eventos/permisos.json --profile finanzas
# Comprobación: retención, etiquetas y políticas comparadas con los archivos (idénticas).
# Simulador de IAM (con varios recursos, el detalle está en ResourceSpecificResults):
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-procesador-tickets --action-names bedrock:InvokeModel --resource-arns arn:aws:bedrock:eu-south-2:211107604348:inference-profile/eu.amazon.nova-2-lite-v1:0 arn:aws:bedrock:eu-south-2:211107604348:inference-profile/global.amazon.nova-2-lite-v1:0 --query "EvaluationResults[0].ResourceSpecificResults[].[EvalResourceName,EvalResourceDecision]" --output text --profile finanzas
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-procesador-tickets --action-names bedrock:InvokeModel --resource-arns arn:aws:bedrock:eu-west-3::foundation-model/amazon.nova-2-lite-v1:0 arn:aws:bedrock:eu-west-3::foundation-model/anthropic.claude-haiku-5-5 --context-entries "ContextKeyName=bedrock:InferenceProfileArn,ContextKeyValues=arn:aws:bedrock:eu-south-2:211107604348:inference-profile/eu.amazon.nova-2-lite-v1:0,ContextKeyType=string" --query "EvaluationResults[0].ResourceSpecificResults[].[EvalResourceName,EvalResourceDecision]" --output text --profile finanzas
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-procesador-tickets --action-names bedrock:InvokeModel --resource-arns arn:aws:bedrock:eu-west-3::foundation-model/amazon.nova-2-lite-v1:0 arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-2-lite-v1:0 --query "EvaluationResults[0].ResourceSpecificResults[].[EvalResourceName,EvalResourceDecision]" --output text --profile finanzas
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-tickets-api --action-names bedrock:InvokeModel s3:GetObject --resource-arns "*" --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output text --profile finanzas
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-tickets-api --action-names dynamodb:PutItem --resource-arns arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-datos --context-entries "ContextKeyName=dynamodb:LeadingKeys,ContextKeyValues=SISTEMA,ContextKeyType=stringList" --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output text --profile finanzas

# ---------------------------------------------------------------------------
# Paso 4, bloque 4 Las Lambdas y sus conexiones, 10/12/2026
# ---------------------------------------------------------------------------
# Validaciones previas: la política de fallidos (0 hallazgos) y el patrón de la regla.
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --policy-document file://infra/politicas/finanzas-tickets-eventos/cola-fallidos.json --query 'findings[].[findingType,issueCode]' --output text --profile finanzas
aws events test-event-pattern --event-pattern file://infra/eventos/patron-tickets-confirmados.json --event '{"id":"1","account":"211107604348","source":"finanzas.transacciones","time":"2026-12-10T10:00:00Z","region":"eu-south-2","resources":[],"detail-type":"TransaccionRegistrada","detail":{"transaccion":{"origen":"TICKET"}}}' --profile finanzas
scripts/empaquetar-lambda.sh tickets
scripts/empaquetar-lambda.sh transacciones

# 4a Transacciones admite origen TICKET (mismo zip para sus dos Lambdas).
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --query "[FunctionName,CodeSha256]" --output text --profile finanzas
aws lambda update-function-code --function-name finanzas-solicitudes-transacciones --zip-file fileb://dist/transacciones.zip --query "[FunctionName,CodeSha256]" --output text --profile finanzas
aws lambda wait function-updated --function-name finanzas-transacciones-api --profile finanzas
aws lambda wait function-updated --function-name finanzas-solicitudes-transacciones --profile finanzas

# 4b API de tickets: función, integración, permiso, 4 rutas con JWT y throttling.
aws lambda create-function --function-name finanzas-tickets-api --description "API HTTP de tickets, etapa 8, ADR 0024" --runtime python3.13 --architectures arm64 --handler contextos.tickets.entrada.api.handler --role arn:aws:iam::211107604348:role/finanzas-tickets-api --zip-file fileb://dist/tickets.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,TABLA_IDEMPOTENCIA=finanzas-idempotencia,BUCKET_TICKETS=finanzas-tickets-340cec2e,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --query "[FunctionArn,CodeSha256]" --output text --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-tickets-api --profile finanzas
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY --integration-uri arn:aws:lambda:eu-south-2:211107604348:function:finanzas-tickets-api --payload-format-version 2.0 --timeout-in-millis 12000 --query IntegrationId --output text --profile finanzas
aws lambda add-permission --function-name finanzas-tickets-api --statement-id apigateway-finanzas-api-tickets --action lambda:InvokeFunction --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:eu-south-2:211107604348:z95mnpns7e/*/*/v1/tickets*" --source-account 211107604348 --query Statement --output text --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "POST /v1/tickets/url-subida" --target integrations/r9php1s --authorization-type JWT --authorizer-id o3q6si --query RouteId --output text --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/tickets" --target integrations/r9php1s --authorization-type JWT --authorizer-id o3q6si --query RouteId --output text --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/tickets/{id}" --target integrations/r9php1s --authorization-type JWT --authorizer-id o3q6si --query RouteId --output text --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "DELETE /v1/tickets/{id}" --target integrations/r9php1s --authorization-type JWT --authorizer-id o3q6si --query RouteId --output text --profile finanzas
# --route-settings reemplaza el mapa: rutas.json (temporal) lleva las 15 GET a 5 rps / ráfaga 10
# (las 13 que había, desde get-stage, + GET /v1/tickets y GET /v1/tickets/{id}).
aws apigatewayv2 update-stage --api-id z95mnpns7e --stage-name '$default' --route-settings file://<TEMPORAL>/rutas.json --query StageName --output text --profile finanzas

# 4c Procesador y su mapeo con concurrencia máxima 2 (D1).
aws lambda create-function --function-name finanzas-procesador-tickets --description "Lee las fotos de tickets con Bedrock, etapa 8, ADR 0025" --runtime python3.13 --architectures arm64 --handler contextos.tickets.entrada.procesador.handler --role arn:aws:iam::211107604348:role/finanzas-procesador-tickets --zip-file fileb://dist/tickets.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 60 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,BUCKET_TICKETS=finanzas-tickets-340cec2e,ID_MODELO=eu.amazon.nova-2-lite-v1:0,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --query "[FunctionArn,CodeSha256]" --output text --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-procesador-tickets --profile finanzas
aws lambda create-event-source-mapping --function-name finanzas-procesador-tickets --event-source-arn arn:aws:sqs:eu-south-2:211107604348:finanzas-tickets-subidos --batch-size 1 --scaling-config MaximumConcurrency=2 --function-response-types ReportBatchItemFailures --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --query "[UUID,EventSourceMappingArn,State]" --output text --profile finanzas

# 4d Consumidor de TransaccionRegistrada: función, invocación asíncrona, política de fallidos
#    (a-politica-fallidos.json, temporal: {"Policy": <cola-fallidos.json como texto>}), regla,
#    permiso y destino con DLQ.
aws lambda create-function --function-name finanzas-tickets-eventos --description "Confirma el ticket de una TransaccionRegistrada, etapa 8, ADR 0024" --runtime python3.13 --architectures arm64 --handler contextos.tickets.entrada.confirmaciones.handler --role arn:aws:iam::211107604348:role/finanzas-tickets-eventos --zip-file fileb://dist/tickets.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=8,Contexto=tickets,GestionadoPor=cli --query "[FunctionArn,CodeSha256]" --output text --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-tickets-eventos --profile finanzas
aws lambda put-function-event-invoke-config --function-name finanzas-tickets-eventos --maximum-retry-attempts 2 --maximum-event-age-in-seconds 3600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-tickets-fallidos"}}' --query "DestinationConfig.OnFailure.Destination" --output text --profile finanzas
aws sqs set-queue-attributes --queue-url https://sqs.eu-south-2.amazonaws.com/211107604348/finanzas-tickets-fallidos --attributes file://<TEMPORAL>/a-politica-fallidos.json --profile finanzas
aws events put-rule --name finanzas-tickets-eventos --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/patron-tickets-confirmados.json --state ENABLED --description "TransaccionRegistrada con origen TICKET hacia la confirmacion del ticket, etapa 8" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=8 Key=Contexto,Value=tickets Key=GestionadoPor,Value=cli --query RuleArn --output text --profile finanzas
aws lambda add-permission --function-name finanzas-tickets-eventos --statement-id eventbridge-finanzas-tickets-eventos --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn arn:aws:events:eu-south-2:211107604348:rule/finanzas-eventos/finanzas-tickets-eventos --source-account 211107604348 --query Statement --output text --profile finanzas
aws events put-targets --rule finanzas-tickets-eventos --event-bus-name finanzas-eventos --targets '[{"Id":"lambda","Arn":"arn:aws:lambda:eu-south-2:211107604348:function:finanzas-tickets-eventos","RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400},"DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:211107604348:finanzas-tickets-fallidos"}}]' --profile finanzas

# Comprobación: Lambdas activas con el hash del zip, mapeo (Enabled, 1, 2, ReportBatchItemFailures),
# rutas con JWT, throttling (15 GET), destino de la regla, etiquetas; sin token, 401; el
# procesador consumió el s3:TestEvent ("Mensaje sin fotos: se ignora").
aws lambda get-event-source-mapping --uuid b928500d-f7e4-43db-b2dc-2376d6ea3a2f --query "[State,BatchSize,ScalingConfig.MaximumConcurrency,FunctionResponseTypes[0]]" --output text --profile finanzas
curl -s -o /dev/null -w "%{http_code}\n" https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/tickets

# ---------------------------------------------------------------------------
# Paso 4, bloque 5 El corte automático de Budgets cubre los roles de tickets, 10/12/2026
# ---------------------------------------------------------------------------
# Primero la política (Budgets comprueba que su rol puede adjuntar a cada rol de la lista).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --query 'findings[].[findingType,issueCode]' --output text --profile finanzas
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
# definicion-accion.json (temporal): {"IamActionDefinition": {"PolicyArn": ".../finanzas-cortar-app",
# "Roles": [los 18 roles de Lambda, los de la política anterior]}}.
aws budgets update-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --definition file://<TEMPORAL>/definicion-accion.json --query "NewAction.[Status,ActionThreshold.ActionThresholdValue,ActionThreshold.ActionThresholdType]" --output text --profile finanzas
aws budgets describe-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --query "Action.Definition.IamActionDefinition.Roles" --output text --profile finanzas
# scripts/apagar-app.sh y scripts/encender-app.sh paran y reactivan también el mapeo de la cola
# de fotos (b928500d-...). La notificación del bucket de tickets se queda (ver el script).

# ---------------------------------------------------------------------------
# Paso 5 La web: CSP con el bucket de tickets y despliegue, 10/12/2026
# ---------------------------------------------------------------------------
# El archivo coincidía con lo desplegado (get-response-headers-policy-config, salvo XSSProtection
# vacío que añade AWS). --if-match: el ETag leído (bloqueo optimista de CloudFront).
aws cloudfront get-response-headers-policy --id 71f2626b-236c-4ed1-8e63-ecca3f37871b --profile finanzas --query ETag --output text
aws cloudfront update-response-headers-policy --id 71f2626b-236c-4ed1-8e63-ecca3f37871b --if-match "<ETAG>" --response-headers-policy-config file://infra/cloudfront/cabeceras-seguridad.json --profile finanzas
scripts/deploy-frontend.sh
# Comprobación: la CSP servida incluye el bucket y el JS servido trae la pantalla de tickets.
curl -sI https://d2p2v3xreq3qqe.cloudfront.net/

# ---------------------------------------------------------------------------
# Paso 7 Prueba de extremo a extremo, 10/12/2026: 0 fallos (dos llamadas reales a Bedrock)
# ---------------------------------------------------------------------------
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-tickets.sh
# Comprobación de la limpieza: bucket sin objetos y usuarios de prueba desactivados.
aws s3api list-objects-v2 --bucket finanzas-tickets-340cec2e --query 'KeyCount' --output text --profile finanzas
aws cognito-idp admin-get-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-a@example.com --query Enabled --output text --profile finanzas

# ---------------------------------------------------------------------------
# Cierre: correcciones de las revisiones, 10/12/2026 y 13/12/2026
# ---------------------------------------------------------------------------
scripts/empaquetar-lambda.sh transacciones
scripts/empaquetar-lambda.sh tickets
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --query "[FunctionName,CodeSha256]" --output text --profile finanzas
aws lambda update-function-code --function-name finanzas-solicitudes-transacciones --zip-file fileb://dist/transacciones.zip --query "[FunctionName,CodeSha256]" --output text --profile finanzas
aws lambda update-function-code --function-name finanzas-tickets-api --zip-file fileb://dist/tickets.zip --query "[FunctionName,CodeSha256]" --output text --profile finanzas
aws lambda update-function-code --function-name finanzas-procesador-tickets --zip-file fileb://dist/tickets.zip --query "[FunctionName,CodeSha256]" --output text --profile finanzas
aws lambda update-function-code --function-name finanzas-tickets-eventos --zip-file fileb://dist/tickets.zip --query "[FunctionName,CodeSha256]" --output text --profile finanzas
# El rol de transacciones ya puede escribir la guarda (PutItem en USER#*).
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-transacciones-api --action-names dynamodb:PutItem dynamodb:GetItem --resource-arns arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-datos --context-entries "ContextKeyName=dynamodb:LeadingKeys,ContextKeyValues=USER#abc,ContextKeyType=stringList" --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output text --profile finanzas
# E2E repetida (0 fallos) y, el 13/12, la mejora de transacciones desplegada; sin token, 401.
