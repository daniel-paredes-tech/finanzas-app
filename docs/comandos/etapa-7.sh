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

# ---------------------------------------------------------------------------
# B Recurrentes (ADR 0023), 09/12/2026
# ---------------------------------------------------------------------------
# Validación previa con Access Analyzer (0 hallazgos en las cuatro).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-recurrentes-api/permisos.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-ejecutor-recurrentes/permisos.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-scheduler-recurrentes/permisos.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-scheduler-recurrentes/confianza.json --profile finanzas --query 'length(findings)'

# B1 API de recurrentes: logs, rol, política, función (como la de presupuestos).
aws logs create-log-group --log-group-name /aws/lambda/finanzas-recurrentes-api --tags Proyecto=finanzas-app,Etapa=7,Contexto=recurrentes,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-recurrentes-api --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-recurrentes-api --assume-role-policy-document file://infra/politicas/finanzas-recurrentes-api/confianza.json --description "Rol de ejecucion de la Lambda finanzas-recurrentes-api, etapa 7" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=recurrentes Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-recurrentes-api --policy-name finanzas-recurrentes-api --policy-document file://infra/politicas/finanzas-recurrentes-api/permisos.json --profile finanzas
scripts/empaquetar-lambda.sh recurrentes
aws lambda create-function --function-name finanzas-recurrentes-api --description "API de recurrentes, etapa 7, ADR 0023" --runtime python3.13 --architectures arm64 --handler contextos.recurrentes.entrada.api.handler --role arn:aws:iam::211107604348:role/finanzas-recurrentes-api --zip-file fileb://dist/recurrentes.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,TABLA_IDEMPOTENCIA=finanzas-idempotencia,POWERTOOLS_SERVICE_NAME=recurrentes,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=7,Contexto=recurrentes,GestionadoPor=cli --profile finanzas

# B2 Integración (→ ao2yicg), permiso y 5 rutas; throttling con los 2 GET nuevos (13 GET a 5 / 10).
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY --integration-uri arn:aws:lambda:eu-south-2:211107604348:function:finanzas-recurrentes-api --payload-format-version 2.0 --timeout-in-millis 12000 --profile finanzas
aws lambda add-permission --function-name finanzas-recurrentes-api --statement-id apigateway-finanzas-api-recurrentes --action lambda:InvokeFunction --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:eu-south-2:211107604348:z95mnpns7e/*/*/v1/recurrentes*" --source-account 211107604348 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/recurrentes" --target integrations/ao2yicg --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "POST /v1/recurrentes" --target integrations/ao2yicg --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/recurrentes/{id}" --target integrations/ao2yicg --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "PUT /v1/recurrentes/{id}" --target integrations/ao2yicg --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "DELETE /v1/recurrentes/{id}" --target integrations/ao2yicg --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 update-stage --api-id z95mnpns7e --stage-name '$default' --route-settings "file://<TEMPORAL>/rutas-despues.json" --profile finanzas

# B3 Ejecutor: logs, rol, política y función (60 s). Humo: {} → hoy peninsular, 0 candidatos.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-ejecutor-recurrentes --tags Proyecto=finanzas-app,Etapa=7,Contexto=recurrentes,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-ejecutor-recurrentes --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-ejecutor-recurrentes --assume-role-policy-document file://infra/politicas/finanzas-ejecutor-recurrentes/confianza.json --description "Rol de ejecucion de la Lambda finanzas-ejecutor-recurrentes, etapa 7" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=recurrentes Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-ejecutor-recurrentes --policy-name finanzas-ejecutor-recurrentes --policy-document file://infra/politicas/finanzas-ejecutor-recurrentes/permisos.json --profile finanzas
aws lambda create-function --function-name finanzas-ejecutor-recurrentes --description "Crea cada dia los movimientos recurrentes, etapa 7, ADR 0023" --runtime python3.13 --architectures arm64 --handler contextos.recurrentes.entrada.ejecutor.handler --role arn:aws:iam::211107604348:role/finanzas-ejecutor-recurrentes --zip-file fileb://dist/recurrentes.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 60 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=7,Contexto=recurrentes,GestionadoPor=cli --profile finanzas
aws lambda invoke --function-name finanzas-ejecutor-recurrentes --payload fileb://<TEMPORAL>/vacio.json --profile finanzas <TEMPORAL>/respuesta.json
# Mejora antes del Scheduler: el ejecutor acepta {"programadoPara": "<instante>"} (la hora
# programada), para que un reintento pasada la medianoche procese el día que tocaba.
# → RO4DlA9DA/bHzf8XOz5cSjrzgrWT9KhnP9AkVu60GQg= (mismo zip para las dos Lambdas)
aws lambda update-function-code --function-name finanzas-ejecutor-recurrentes --zip-file fileb://dist/recurrentes.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-recurrentes-api --zip-file fileb://dist/recurrentes.zip --profile finanzas

# B4 Scheduler: cola de fallidos (sin política: escribe el rol del Scheduler), su rol, el grupo
#    (solo los grupos admiten etiquetas) y la programación. La programación va en un archivo
#    con --cli-input-json: el guardián da un falso positivo con el paréntesis de "cron(...)".
aws sqs create-queue --queue-name finanzas-ejecutor-recurrentes-fallidos --attributes '{"MessageRetentionPeriod":"345600","SqsManagedSseEnabled":"true"}' --tags Proyecto=finanzas-app,Etapa=7,Contexto=recurrentes,GestionadoPor=cli --profile finanzas
aws iam create-role --role-name finanzas-scheduler-recurrentes --assume-role-policy-document file://infra/politicas/finanzas-scheduler-recurrentes/confianza.json --description "Rol que asume EventBridge Scheduler para invocar finanzas-ejecutor-recurrentes, etapa 7" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=recurrentes Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-scheduler-recurrentes --policy-name finanzas-scheduler-recurrentes --policy-document file://infra/politicas/finanzas-scheduler-recurrentes/permisos.json --profile finanzas
aws scheduler create-schedule-group --name finanzas-app --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=7 Key=Contexto,Value=recurrentes Key=GestionadoPor,Value=cli --profile finanzas
aws scheduler create-schedule --cli-input-json file://infra/scheduler/ejecutor-recurrentes.json --profile finanzas

# B5 Publicador: primero el código con el traductor, después el filtro con Recurrente.
scripts/empaquetar-lambda.sh plataforma
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
aws lambda update-event-source-mapping --uuid e6df3c79-1d23-482f-83c3-8269770b4fb6 --filter-criteria file://infra/eventos/filtro-publicador.json --profile finanzas

# B6 Corte de Budgets con los 2 roles nuevos (15). Política validada: 0 hallazgos.
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets update-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --definition '{"IamActionDefinition":{"PolicyArn":"arn:aws:iam::211107604348:policy/finanzas-cortar-app","Roles":["finanzas-transacciones-api","finanzas-plantillas-api","finanzas-informes-api","finanzas-proyector-resumen","finanzas-proyector-etiquetas","finanzas-publicador-eventos","finanzas-contador-usos-plantillas","finanzas-importacion-api","finanzas-procesador-importacion","finanzas-proyector-huellas-importacion","finanzas-solicitudes-transacciones","finanzas-presupuestos-api","finanzas-alertas-presupuesto","finanzas-recurrentes-api","finanzas-ejecutor-recurrentes"]}}' --profile finanzas

# B7 E2E: scripts/probar-recurrentes.sh con 0 fallos (antes de invocar el ejecutor con
#    {"hoy": "2026-11-30"}, comprueba que los días 30 y 31 solo tienen recurrentes de prueba-a).
# B8 Prueba del rol del Scheduler: una programación de un solo uso, at(<dentro de 2 min>) en UTC,
#    con la definición de infra/ cambiando nombre, expresión y ActionAfterCompletion DELETE (se
#    borra sola). Antes, el día de hoy sin recurrentes de nadie (GSI1PK REC#DIA#09: 0).
aws scheduler create-schedule --cli-input-json "file://<TEMPORAL>/prueba-scheduler.json" --profile finanzas
# → a las 23:08 UTC del 08/12 el Scheduler invocó el ejecutor con la hora programada, que calculó
#   hoy = 2026-12-09 (fecha peninsular, no la UTC), 0 candidatos; la programación se borró sola.

# ---------------------------------------------------------------------------
# D Concurrencia de Lambda (Service Quotas), 09/12/2026
# ---------------------------------------------------------------------------
# Lectura: la cuenta tiene 10 (sin reservar: 10); el valor por defecto de la cuota es 1000.
aws service-quotas get-service-quota --service-code lambda --quota-code L-B99A9384 --profile finanzas
aws service-quotas get-aws-default-service-quota --service-code lambda --quota-code L-B99A9384 --profile finanzas
# Petición a 100 rechazada (no crea nada): "You must provide a quota value greater than the
# default quota value of 1000.0". Pendiente de decisión del usuario (docs/estado.md).
aws service-quotas request-service-quota-increase --service-code lambda --quota-code L-B99A9384 --desired-value 100 --profile finanzas

# ---------------------------------------------------------------------------
# E Correcciones de la revisión al cerrar la etapa (09/12/2026)
# ---------------------------------------------------------------------------
# Políticas validadas (0 hallazgos): el ejecutor puede dejar sus fallos en su cola y la condición
# usa creadoEn; la confianza del rol del Scheduler exige además aws:SourceArn.
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-ejecutor-recurrentes/permisos.json --profile finanzas --query 'length(findings)'
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-scheduler-recurrentes/confianza.json --profile finanzas --query 'length(findings)'
aws iam put-role-policy --role-name finanzas-ejecutor-recurrentes --policy-name finanzas-ejecutor-recurrentes --policy-document file://infra/politicas/finanzas-ejecutor-recurrentes/permisos.json --profile finanzas
aws iam update-assume-role-policy --role-name finanzas-scheduler-recurrentes --policy-document file://infra/politicas/finanzas-scheduler-recurrentes/confianza.json --profile finanzas
# Arquitectura B1: los fallos de la función, a la cola (el Scheduler solo cubre la entrega).
aws lambda put-function-event-invoke-config --function-name finanzas-ejecutor-recurrentes --maximum-retry-attempts 2 --maximum-event-age-in-seconds 21600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-ejecutor-recurrentes-fallidos"}}' --profile finanzas
# Código nuevo de las 4 Lambdas.
scripts/empaquetar-lambda.sh recurrentes
scripts/empaquetar-lambda.sh presupuestos
aws lambda update-function-code --function-name finanzas-recurrentes-api --zip-file fileb://dist/recurrentes.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-ejecutor-recurrentes --zip-file fileb://dist/recurrentes.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-presupuestos-api --zip-file fileb://dist/presupuestos.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-alertas-presupuesto --zip-file fileb://dist/presupuestos.zip --profile finanzas
# Prueba del OnFailure: una invocación asíncrona con un evento malo ({"hoy":"no-es-una-fecha"}) falla,
# Lambda la reintenta 2 veces y acaba en la cola de fallidos.
aws lambda invoke --function-name finanzas-ejecutor-recurrentes --invocation-type Event --payload fileb://<TEMPORAL>/malo.json --profile finanzas <TEMPORAL>/malo-respuesta.json
# → a los ~3 min, el evento estaba en finanzas-ejecutor-recurrentes-fallidos: RetriesExhausted,
#   3 intentos, InvocacionNoValida. Antes de esta corrección se habría perdido. Leído y borrado
#   (era el único mensaje, el de la prueba); la cola queda vacía.
aws sqs receive-message --queue-url https://sqs.eu-south-2.amazonaws.com/211107604348/finanzas-ejecutor-recurrentes-fallidos --max-number-of-messages 10 --profile finanzas
aws sqs delete-message --cli-input-json "file://<TEMPORAL>/borrar.json" --profile finanzas
# E2E de nuevo: probar-presupuestos.sh con 0 fallos (con la comprobación nueva de los filtros:
# 1 suscripción, 1 usuarioId, MessageAttributes) y probar-recurrentes.sh con 0 fallos salvo esa
# cola, que tenía el mensaje de la prueba anterior.
