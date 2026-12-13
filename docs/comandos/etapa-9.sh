#!/usr/bin/env bash
# Etapa 9: Resumen mensual con IA y borrado de datos.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos ni emails.
# Cada comando va en una sola línea (falsos positivos del guardián con `\`, `;` y paréntesis
# dentro de un texto). <TEMPORAL> es una carpeta de trabajo fuera del repositorio.

# ---------------------------------------------------------------------------
# B1 Copia de los resúmenes para resumen-ia (ADR 0026, D1), 13/12/2026
# ---------------------------------------------------------------------------
# Validación previa con Access Analyzer (0 hallazgos en las dos).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-copia-resumen-ia/permisos.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --policy-document file://infra/politicas/finanzas-copia-resumen-ia/cola-fallidos.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text

# Zip del contexto (reproducible). → baaDDpy5/7ZRhhnLshyareRKGpoh80+80XYWzlT1AiQ=
scripts/empaquetar-lambda.sh resumen_ia

# B1.1 Logs antes que la función (si no, Lambda lo crea sin retención).
aws logs create-log-group --log-group-name /aws/lambda/finanzas-copia-resumen-ia --tags Proyecto=finanzas-app,Etapa=9,Contexto=resumen-ia,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-copia-resumen-ia --retention-in-days 7 --profile finanzas

# B1.2 Rol (solo Lambda lo asume) y su política en línea (solo UpdateItem en USER#*).
aws iam create-role --role-name finanzas-copia-resumen-ia --assume-role-policy-document file://infra/politicas/finanzas-copia-resumen-ia/confianza.json --description "Rol de ejecucion de la Lambda finanzas-copia-resumen-ia, etapa 9" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=9 Key=Contexto,Value=resumen-ia Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-copia-resumen-ia --policy-name finanzas-copia-resumen-ia --policy-document file://infra/politicas/finanzas-copia-resumen-ia/permisos.json --profile finanzas

# B1.3 Cola de fallidos. Atributos generados con jq (4 días, SSE-SQS, la política como texto):
#   jq -n --rawfile p infra/politicas/finanzas-copia-resumen-ia/cola-fallidos.json '{MessageRetentionPeriod:"345600",SqsManagedSseEnabled:"true",Policy:($p|fromjson|tojson)}' > <TEMPORAL>/atributos-cola.json
aws sqs create-queue --queue-name finanzas-copia-resumen-ia-fallidos --attributes "file://<TEMPORAL>/atributos-cola.json" --tags Proyecto=finanzas-app,Etapa=9,Contexto=resumen-ia,GestionadoPor=cli --profile finanzas

# B1.4 Función y prueba de humo: {} → EventoNoValido ("source o detail-type inesperado."), sin escribir nada.
aws lambda create-function --function-name finanzas-copia-resumen-ia --description "Copia de los resumenes mensuales para el resumen con IA, etapa 9, ADR 0026" --runtime python3.13 --architectures arm64 --handler contextos.resumen_ia.entrada.copias.handler --role arn:aws:iam::211107604348:role/finanzas-copia-resumen-ia --zip-file fileb://dist/resumen_ia.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=9,Contexto=resumen-ia,GestionadoPor=cli --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-copia-resumen-ia --profile finanzas
aws lambda invoke --function-name finanzas-copia-resumen-ia --payload '{}' --cli-binary-format raw-in-base64-out --profile finanzas <TEMPORAL>/respuesta.json

# B1.5 Fallos de la función: 2 reintentos, 1 h, a su cola (ADR 0016).
aws lambda put-function-event-invoke-config --function-name finanzas-copia-resumen-ia --maximum-retry-attempts 2 --maximum-event-age-in-seconds 3600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-copia-resumen-ia-fallidos"}}' --profile finanzas

# B1.6 Regla (la última: la función ya está lista), permiso de invocación y destino con DLQ.
aws events put-rule --name finanzas-copia-resumen-ia --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/patron-copia-resumen-ia.json --state ENABLED --description "ResumenMensualRecalculado hacia la copia de resumen-ia, etapa 9" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=9 Key=Contexto,Value=resumen-ia Key=GestionadoPor,Value=cli --profile finanzas
aws lambda add-permission --function-name finanzas-copia-resumen-ia --statement-id eventbridge-finanzas-copia-resumen-ia --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn arn:aws:events:eu-south-2:211107604348:rule/finanzas-eventos/finanzas-copia-resumen-ia --source-account 211107604348 --profile finanzas
aws events put-targets --rule finanzas-copia-resumen-ia --event-bus-name finanzas-eventos --targets '[{"Id":"lambda","Arn":"arn:aws:lambda:eu-south-2:211107604348:function:finanzas-copia-resumen-ia","RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400},"DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:211107604348:finanzas-copia-resumen-ia-fallidos"}}]' --profile finanzas
# Comprobado: list-targets-by-rule (185 / 86400 / DLQ) y describe-rule (ENABLED). Etiquetas: las 4 en logs, rol, cola, función y regla.

# ---------------------------------------------------------------------------
# B2 Generador, programación mensual y corte de Budgets (ADR 0026, D3 a D5), 13/12/2026
# ---------------------------------------------------------------------------
# Validación previa con Access Analyzer (0 hallazgos en las cinco).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-generador-resumen-ia/permisos.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-scheduler-resumen-ia/permisos.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-scheduler-resumen-ia/confianza.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-generador-resumen-ia/confianza.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text

# B2.1 Logs, rol con su política y cola de fallidos (sin política de cola: escriben los roles).
aws logs create-log-group --log-group-name /aws/lambda/finanzas-generador-resumen-ia --tags Proyecto=finanzas-app,Etapa=9,Contexto=resumen-ia,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-generador-resumen-ia --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-generador-resumen-ia --assume-role-policy-document file://infra/politicas/finanzas-generador-resumen-ia/confianza.json --description "Rol de ejecucion de la Lambda finanzas-generador-resumen-ia, etapa 9" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=9 Key=Contexto,Value=resumen-ia Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-generador-resumen-ia --policy-name finanzas-generador-resumen-ia --policy-document file://infra/politicas/finanzas-generador-resumen-ia/permisos.json --profile finanzas
aws sqs create-queue --queue-name finanzas-generador-resumen-ia-fallidos --attributes '{"MessageRetentionPeriod":"345600","SqsManagedSseEnabled":"true"}' --tags Proyecto=finanzas-app,Etapa=9,Contexto=resumen-ia,GestionadoPor=cli --profile finanzas

# B2.2 Función y humo: un mes sin copias → {"enviados": 0, ...} (el rol consulta el GSI; ni Bedrock ni SNS).
aws lambda create-function --function-name finanzas-generador-resumen-ia --description "Resumen mensual con IA por email, etapa 9, ADR 0026" --runtime python3.13 --architectures arm64 --handler contextos.resumen_ia.entrada.generador.handler --role arn:aws:iam::211107604348:role/finanzas-generador-resumen-ia --zip-file fileb://dist/resumen_ia.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 300 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,ARN_TEMA_AVISOS=arn:aws:sns:eu-south-2:211107604348:finanzas-avisos,ID_MODELO=eu.amazon.nova-2-lite-v1:0,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=9,Contexto=resumen-ia,GestionadoPor=cli --profile finanzas
aws lambda wait function-active-v2 --function-name finanzas-generador-resumen-ia --profile finanzas
aws lambda invoke --function-name finanzas-generador-resumen-ia --payload '{"mes":"2099-01"}' --cli-binary-format raw-in-base64-out --profile finanzas <TEMPORAL>/respuesta-gen.json

# B2.3 Reintentos de la función (el Scheduler invoca de forma asíncrona).
aws lambda put-function-event-invoke-config --function-name finanzas-generador-resumen-ia --maximum-retry-attempts 2 --maximum-event-age-in-seconds 21600 --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-generador-resumen-ia-fallidos"}}' --profile finanzas

# B2.4 Rol del Scheduler.
aws iam create-role --role-name finanzas-scheduler-resumen-ia --assume-role-policy-document file://infra/politicas/finanzas-scheduler-resumen-ia/confianza.json --description "Rol que asume EventBridge Scheduler para invocar finanzas-generador-resumen-ia, etapa 9" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=9 Key=Contexto,Value=resumen-ia Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-scheduler-resumen-ia --policy-name finanzas-scheduler-resumen-ia --policy-document file://infra/politicas/finanzas-scheduler-resumen-ia/permisos.json --profile finanzas

# B2.5 Primer intento de la programación: FALLÓ (dos veces, la segunda pasado más de un minuto).
#   ValidationException: "The execution role you provide must allow AWS EventBridge Scheduler to assume the role."
#   Causa: la confianza exigía aws:SourceArn = el ARN del schedule. La documentación de AWS
#   (cross-service-confused-deputy-prevention) exige el ARN del GRUPO de programaciones.
#   El mismo error estaba en finanzas-scheduler-recurrentes desde el 09/12 (corrección de la
#   etapa 7): desde entonces, InvocationDroppedCount = 5 y la DLQ tampoco recibía nada.
aws cloudwatch get-metric-statistics --namespace AWS/Scheduler --metric-name InvocationDroppedCount --start-time 2026-12-07T00:00:00Z --end-time 2026-12-13T23:59:00Z --period 604800 --statistics Sum --profile finanzas --query 'Datapoints[].Sum' --output text

# B2.6 Corrección de las dos confianzas: aws:SourceArn = schedule-group/finanzas-app (ArnEquals).
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-scheduler-recurrentes/confianza.json --profile finanzas --query 'findings[].[findingType,issueCode]' --output text
aws iam update-assume-role-policy --role-name finanzas-scheduler-resumen-ia --policy-document file://infra/politicas/finanzas-scheduler-resumen-ia/confianza.json --profile finanzas
aws iam update-assume-role-policy --role-name finanzas-scheduler-recurrentes --policy-document file://infra/politicas/finanzas-scheduler-recurrentes/confianza.json --profile finanzas

# B2.7 Prueba del camino Scheduler → rol → Lambda: una programación de un solo uso sobre el
# ejecutor de recurrentes (at(<dentro de 3 min>) en UTC, sin reintentos, ActionAfterCompletion
# DELETE), generada con jq en <TEMPORAL>/prueba-scheduler.json.
aws scheduler create-schedule --cli-input-json "file://<TEMPORAL>/prueba-scheduler.json" --profile finanzas
# → a las 10:48 UTC del 13/12 el Scheduler invocó el ejecutor con su rol (logs: "Recurrentes del día")
#   y borró la programación. La validación de create-schedule ya había pasado con la confianza nueva.

# B2.8 Programación mensual del generador (ahora sí).
aws scheduler create-schedule --cli-input-json file://infra/scheduler/generador-resumen-ia.json --profile finanzas

# B2.9 Corte de Budgets: primero la política (20 roles) y luego la acción, con la definición
# generada desde la política:
#   jq '{IamActionDefinition:{PolicyArn:"arn:aws:iam::211107604348:policy/finanzas-cortar-app",Roles:[.Statement[0].Resource[] | split("/")[-1]]}}' infra/politicas/finanzas-budgets-accion/permisos.json > <TEMPORAL>/definicion-accion.json
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets update-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --definition file://<TEMPORAL>/definicion-accion.json --query "NewAction.[Status,ActionThreshold.ActionThresholdValue,ActionThreshold.ActionThresholdType]" --output text --profile finanzas

# ---------------------------------------------------------------------------
# B3 Prueba de extremo a extremo del resumen con IA, 13/12/2026
# ---------------------------------------------------------------------------
# B3.1 Suscripción de email de prueba (la ejecutó el usuario; la dirección solo en su terminal).
read -r "EMAIL_PRUEBA?Email de prueba (alias +prueba): "
aws sns subscribe --topic-arn arn:aws:sns:eu-south-2:211107604348:finanzas-avisos --protocol email --notification-endpoint "$EMAIL_PRUEBA" --attributes '{"FilterPolicy":"{\"usuarioId\":[\"7d907754-d0c1-70df-8e10-74d30a4b8f93\"]}","FilterPolicyScope":"MessageAttributes"}' --profile finanzas
unset EMAIL_PRUEBA
# → confirmada por el usuario: 49739562-15ac-4c66-8141-ff1e16409bf7.

# B3.2 La prueba: 0 fallos. Generador dos veces con {"mes":"2020-02"}: enviados 1, luego
# yaEnviados 1; una marca; sinComentario 0; sub fuera de los logs; colas vacías; 0 ítems al final.
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-resumen-ia.sh

# ---------------------------------------------------------------------------
# B4 Prueba de extremo a extremo del borrado (ADR 0027), 13/12/2026
# ---------------------------------------------------------------------------
# Crea un usuario temporal (prueba-borrado@example.com, admin-create-user con SUPPRESS) con
# datos de casi todos los contextos, simula, confirma con BORRAR y comprueba que no queda nada.
# El usuario no se registra en docs/registro-recursos.md: lo crea y lo borra la propia prueba.
# Primera ejecución: 1 fallo de la COMPROBACIÓN (buscaba "^Borrado terminado", y la pregunta de
# input() queda en la misma línea); el borrado fue completo. Corregida, segunda ejecución:
# 0 fallos. 24 ítems al simular, 34 borrados en 2 rondas (10 los escribieron los proyectores
# tras la primera), 0 objetos, cuenta borrada, 0 ítems pasados 30 s, prueba-a sin cambios.
# Informativo: el access token de antes del borrado sigue dando 200 hasta que caduca.
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk CUENTA_AWS_ESPERADA=<id-de-la-cuenta> scripts/probar-borrado.sh

# ---------------------------------------------------------------------------
# B5 Correcciones de la revisión del cierre, 13/12/2026
# ---------------------------------------------------------------------------
# Código nuevo de las dos Lambdas (zip el1Ra3X/pj2+VwpsxFEMrXfU9Sc+e3iFnu6tUyajwUc=). Sin E2E después (decisión del usuario).
scripts/empaquetar-lambda.sh resumen_ia
aws lambda update-function-code --function-name finanzas-copia-resumen-ia --zip-file fileb://dist/resumen_ia.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-generador-resumen-ia --zip-file fileb://dist/resumen_ia.zip --profile finanzas
# La programación pasa la hora programada (revisión de arquitectura, R2).
aws scheduler update-schedule --cli-input-json file://infra/scheduler/generador-resumen-ia.json --profile finanzas
