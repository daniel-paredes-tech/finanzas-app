#!/usr/bin/env bash
# Etapa 7: Presupuestos y recurrentes.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos ni emails.
# Cada comando va en una sola línea (falsos positivos del guardián con `\`, `;` y paréntesis
# dentro de un texto). En zsh, `${A}:rule` con llaves: `$A:r` es un modificador de zsh que quita
# la "extensión" y se comió ":r" en el primer intento de add-permission (sin crear nada).

# ---------------------------------------------------------------------------
# A Presupuestos (ADR 0022), 08/12/2026
# ---------------------------------------------------------------------------
# Validación previa con Access Analyzer (0 hallazgos en las tres).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-presupuestos-api/permisos.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-alertas-presupuesto/permisos.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --policy-document file://infra/politicas/finanzas-alertas-presupuesto/cola-fallidos.json --profile finanzas --query 'length(findings)'

# A1 Tema de los avisos, cifrado con la clave gestionada por AWS (no es un KMS propio).
aws sns create-topic --name finanzas-avisos --attributes KmsMasterKeyId=alias/aws/sns --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=presupuestos Key=GestionadoPor,Value=cli --profile finanzas --output text

# A2 API de presupuestos: logs (antes que la función), rol, política, función.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-presupuestos-api --tags Proyecto=finanzas-app,Etapa=7,Contexto=presupuestos,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-presupuestos-api --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-presupuestos-api --assume-role-policy-document file://infra/politicas/finanzas-presupuestos-api/confianza.json --description "Rol de ejecucion de la Lambda finanzas-presupuestos-api, etapa 7" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=presupuestos Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-presupuestos-api --policy-name finanzas-presupuestos-api --policy-document file://infra/politicas/finanzas-presupuestos-api/permisos.json --profile finanzas
scripts/empaquetar-lambda.sh presupuestos
# → fmhyb6kvb/YQi5wqi685WcGMyb1e666dflULONXzGGc=
aws lambda create-function --function-name finanzas-presupuestos-api --description "API de presupuestos, etapa 7, ADR 0022" --runtime python3.13 --architectures arm64 --handler contextos.presupuestos.entrada.api.handler --role arn:aws:iam::211107604348:role/finanzas-presupuestos-api --zip-file fileb://dist/presupuestos.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,TABLA_IDEMPOTENCIA=finanzas-idempotencia,POWERTOOLS_SERVICE_NAME=presupuestos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=7,Contexto=presupuestos,GestionadoPor=cli --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-presupuestos-api --profile finanzas

# A3 Integración (→ z8llel1), permiso de API Gateway y las 4 rutas con el authorizer JWT.
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY --integration-uri arn:aws:lambda:eu-south-2:211107604348:function:finanzas-presupuestos-api --payload-format-version 2.0 --timeout-in-millis 12000 --profile finanzas
aws lambda add-permission --function-name finanzas-presupuestos-api --statement-id apigateway-finanzas-api-presupuestos --action lambda:InvokeFunction --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:eu-south-2:211107604348:z95mnpns7e/*/*/v1/presupuestos*" --source-account 211107604348 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/presupuestos" --target integrations/z8llel1 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/presupuestos/{categoria}" --target integrations/z8llel1 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "PUT /v1/presupuestos/{categoria}" --target integrations/z8llel1 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "DELETE /v1/presupuestos/{categoria}" --target integrations/z8llel1 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
# Throttling: se leen los RouteSettings actuales, se añaden los 2 GET nuevos a 5 / 10 con jq y se
# envían todos (11 rutas GET). PUT y DELETE quedan con el valor por defecto (1 / 5).
aws apigatewayv2 get-stage --api-id z95mnpns7e --stage-name '$default' --profile finanzas --query RouteSettings --output json
aws apigatewayv2 update-stage --api-id z95mnpns7e --stage-name '$default' --route-settings "file://<TEMPORAL>/rutas-despues.json" --profile finanzas
# Humo: sin token → 401 del authorizer.
curl -s -o /dev/null -w "%{http_code}\n" https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/presupuestos

# A4 Alertas: logs, rol, política y cola de fallidos. Atributos generados con jq:
#    {MessageRetentionPeriod: "345600", SqsManagedSseEnabled: "true", Policy: <cola-fallidos.json como texto>}
aws logs create-log-group --log-group-name /aws/lambda/finanzas-alertas-presupuesto --tags Proyecto=finanzas-app,Etapa=7,Contexto=presupuestos,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-alertas-presupuesto --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-alertas-presupuesto --assume-role-policy-document file://infra/politicas/finanzas-alertas-presupuesto/confianza.json --description "Rol de ejecucion de la Lambda finanzas-alertas-presupuesto, etapa 7" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=presupuestos Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-alertas-presupuesto --policy-name finanzas-alertas-presupuesto --policy-document file://infra/politicas/finanzas-alertas-presupuesto/permisos.json --profile finanzas
aws sqs create-queue --queue-name finanzas-alertas-presupuesto-fallidos --attributes "file://<TEMPORAL>/atributos-cola.json" --tags Proyecto=finanzas-app,Etapa=7,Contexto=presupuestos,GestionadoPor=cli --profile finanzas
# Sin alarma de la cola: ya hay 10 (las gratuitas). Decisión del usuario; la E2E la comprueba.

# A5 La función y su prueba de humo (evento ajeno al contrato → EventoNoValido, sin leer ni escribir).
aws lambda create-function --function-name finanzas-alertas-presupuesto --description "Avisos de presupuesto superado, etapa 7, ADR 0022" --runtime python3.13 --architectures arm64 --handler contextos.presupuestos.entrada.alertas.handler --role arn:aws:iam::211107604348:role/finanzas-alertas-presupuesto --zip-file fileb://dist/presupuestos.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,ARN_TEMA_AVISOS=arn:aws:sns:eu-south-2:211107604348:finanzas-avisos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=7,Contexto=presupuestos,GestionadoPor=cli --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-alertas-presupuesto --profile finanzas
aws lambda invoke --function-name finanzas-alertas-presupuesto --payload fileb://<TEMPORAL>/humo.json --profile finanzas <TEMPORAL>/respuesta.json

# A6 Invocación asíncrona, regla, permiso (antes que el destino) y destino con DLQ (ADR 0016).
aws lambda put-function-event-invoke-config --function-name finanzas-alertas-presupuesto --maximum-retry-attempts 2 --maximum-event-age-in-seconds 3600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-alertas-presupuesto-fallidos"}}' --profile finanzas
aws events put-rule --name finanzas-alertas-presupuesto --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/patron-alertas-presupuesto.json --state ENABLED --description "ResumenMensualRecalculado hacia las alertas de presupuesto, etapa 7" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=presupuestos Key=GestionadoPor,Value=cli --profile finanzas
aws lambda add-permission --function-name finanzas-alertas-presupuesto --statement-id eventbridge-finanzas-alertas-presupuesto --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn arn:aws:events:eu-south-2:211107604348:rule/finanzas-eventos/finanzas-alertas-presupuesto --source-account 211107604348 --profile finanzas
aws events put-targets --rule finanzas-alertas-presupuesto --event-bus-name finanzas-eventos --targets '[{"Id":"lambda","Arn":"arn:aws:lambda:eu-south-2:211107604348:function:finanzas-alertas-presupuesto","RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400},"DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:211107604348:finanzas-alertas-presupuesto-fallidos"}}]' --profile finanzas

# A7 Corte de Budgets con los 2 roles nuevos (13 en total). Política validada: 0 hallazgos.
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas --query 'length(findings)'
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets update-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --definition '{"IamActionDefinition":{"PolicyArn":"arn:aws:iam::211107604348:policy/finanzas-cortar-app","Roles":["finanzas-transacciones-api","finanzas-plantillas-api","finanzas-informes-api","finanzas-proyector-resumen","finanzas-proyector-etiquetas","finanzas-publicador-eventos","finanzas-contador-usos-plantillas","finanzas-importacion-api","finanzas-procesador-importacion","finanzas-proyector-huellas-importacion","finanzas-solicitudes-transacciones","finanzas-presupuestos-api","finanzas-alertas-presupuesto"]}}' --profile finanzas

# A8 Suscripción de email del propietario, con su filter policy (ADR 0022, D1). El sub sale de
# admin-get-user (solo el atributo sub); el email y los sub no se escriben aquí.
aws cognito-idp admin-get-user --user-pool-id eu-south-2_EVKzVxutg --username "<EMAIL>" --profile finanzas --query "UserAttributes[?Name=='sub'].Value" --output text
aws sns subscribe --topic-arn arn:aws:sns:eu-south-2:211107604348:finanzas-avisos --protocol email --notification-endpoint "<EMAIL>" --attributes "file://<TEMPORAL>/atributos.json" --return-subscription-arn --profile finanzas
#    atributos.json: {"FilterPolicy": "{\"usuarioId\":[\"<SUB_DEL_PROPIETARIO>\"]}", "FilterPolicyScope": "MessageAttributes"}
# → c2db0ddd-60a2-44ff-8531-53abc3a894d1, pendiente hasta que el usuario pulsó el enlace del email.
# Una segunda suscripción del mismo email (para prueba-a) da "Subscription already exists with
# different attributes": en su lugar, el filtro se amplía durante la prueba y se restaura.
aws sns set-subscription-attributes --subscription-arn arn:aws:sns:eu-south-2:211107604348:finanzas-avisos:c2db0ddd-60a2-44ff-8531-53abc3a894d1 --attribute-name FilterPolicy --attribute-value "file://<TEMPORAL>/filtro-ampliado.json" --profile finanzas
#    filtro-ampliado.json: {"usuarioId":["<SUB_DEL_PROPIETARIO>","<SUB_DE_PRUEBA_A>"]}
# Un cambio de filtro tarda hasta 15 minutos en aplicarse: la E2E se lanzó 10 minutos después.
# Resultado de la E2E con el filtro ampliado: 0 fallos, una marca y un aviso en los logs.
# Restauración del filtro (comprobada con get-subscription-attributes: un solo sub).
aws sns set-subscription-attributes --subscription-arn arn:aws:sns:eu-south-2:211107604348:finanzas-avisos:c2db0ddd-60a2-44ff-8531-53abc3a894d1 --attribute-name FilterPolicy --attribute-value "file://<TEMPORAL>/filtro-solo-tu.json" --profile finanzas
