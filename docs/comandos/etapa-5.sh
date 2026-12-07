#!/bin/bash
# Etapa 5: Eventos y resumen mensual.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos.
# Cada comando va en una sola línea: el guardián da falsos positivos con `aws` partido con `\`
# y con `;` o paréntesis dentro de un texto entre comillas.
echo "Esto es un registro de comandos, no un script ejecutable." >&2
exit 1

# ---------------------------------------------------------------------------
# D1 Transacciones guarda el correlationId en cada escritura (ADR 0015)
# ---------------------------------------------------------------------------
# Antes: mzT9iWIgUGjGAriDsDpdjXKlm9aFn6AeziKyCgHlM+s= (etapa 4). Cambio compatible: el ítem
# gana un atributo opcional que la API no devuelve.
scripts/empaquetar-lambda.sh transacciones
# → sha256 (base64) 2saiBFkIywrn42MqIx8tuFuh8uk7Snfd/aWxU7qp+qc=
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas --query CodeSha256 --output text
aws lambda wait function-updated-v2 --function-name finanzas-transacciones-api --profile finanzas
aws lambda get-function --function-name finanzas-transacciones-api --profile finanzas --query '[Configuration.CodeSha256,Configuration.LastUpdateStatus]' --output text

# ---------------------------------------------------------------------------
# D2 Bus de eventos de dominio
# ---------------------------------------------------------------------------
aws events create-event-bus --name finanzas-eventos --description "Bus de eventos de dominio de finanzas-app, etapa 5" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=5 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas --query EventBusArn --output text
# Comprobación: sin política de recursos (Policy null) y con las 4 etiquetas.
aws events describe-event-bus --name finanzas-eventos --profile finanzas --query '{Nombre:Name,Politica:Policy}' --output json
aws events list-tags-for-resource --resource-arn arn:aws:events:eu-south-2:211107604348:event-bus/finanzas-eventos --profile finanzas --query 'Tags[].[Key,Value]' --output text

# ---------------------------------------------------------------------------
# D3 Proyectores de informes (resumen y etiquetas). N = finanzas-proyector-resumen y
# finanzas-proyector-etiquetas; mismos comandos para los dos. En zsh, las variables seguidas de
# ":" van con llaves (${N}): "$C:table" aplicaría el modificador :t y rompería el ARN.
# ---------------------------------------------------------------------------
# a. Validación previa de las políticas (sin hallazgos). Las de SQS no las admite el validador.
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/${N}/permisos.json --profile finanzas --query 'findings' --output json
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/${N}/confianza.json --profile finanzas --query 'findings' --output json
# b. Grupo de logs (antes que la función), rol y política en línea.
aws logs create-log-group --log-group-name "/aws/lambda/${N}" --tags Proyecto=finanzas-app,Etapa=5,Contexto=informes,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name "/aws/lambda/${N}" --retention-in-days 7 --profile finanzas
aws iam create-role --role-name "${N}" --assume-role-policy-document "file://infra/politicas/${N}/confianza.json" --description "Rol de ejecucion de la Lambda ${N}, etapa 5" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=5 Key=Contexto,Value=informes Key=GestionadoPor,Value=cli --profile finanzas --query 'Role.Arn' --output text
aws iam put-role-policy --role-name "${N}" --policy-name "${N}" --policy-document "file://infra/politicas/${N}/permisos.json" --profile finanzas
# Comprobado: política idéntica al archivo (diff de jq -S), sin gestionadas. Simulador:
# resumen PutItem/Query USER# → allowed; SISTEMA, DeleteItem, Scan, la otra cola → implicitDeny.
# etiquetas PutItem USER# → allowed; Query, GetItem, SISTEMA → implicitDeny.
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-proyector-resumen --action-names dynamodb:PutItem --resource-arns arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-datos --context-entries "ContextKeyName=dynamodb:LeadingKeys,ContextKeyValues=SISTEMA,ContextKeyType=stringList" --profile finanzas --query 'EvaluationResults[0].EvalDecision' --output text
# c. Cola de fallidos: SSE-SQS, 4 días y su política (los atributos se generan con jq en una
#    carpeta temporal, con la política como texto: {MessageRetentionPeriod, SqsManagedSseEnabled, Policy}).
aws sqs create-queue --queue-name "${N}-fallidos" --attributes "file://<TEMPORAL>/atributos-${N}.json" --tags Proyecto=finanzas-app,Etapa=5,Contexto=informes,GestionadoPor=cli --profile finanzas --query QueueUrl --output text
# d. Lambda (zip de informes, Q1/y9lH/2LWsNkHQhTJPa052KKaykAYfZb7s15eHI+U=). HANDLER =
#    proyector_resumen o proyector_etiquetas. Prueba de humo: un evento que no cumple el contrato
#    → EventoNoValido "source inesperado." (no escribe nada).
scripts/empaquetar-lambda.sh informes
aws lambda create-function --function-name "${N}" --description "Proyector de informes, etapa 5" --runtime python3.13 --architectures arm64 --handler "contextos.informes.entrada.${HANDLER}.handler" --role "arn:aws:iam::211107604348:role/${N}" --zip-file fileb://dist/informes.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=5,Contexto=informes,GestionadoPor=cli --profile finanzas --query '[FunctionArn,CodeSha256]' --output text
aws lambda wait function-active-v2 --function-name "${N}" --profile finanzas
aws lambda invoke --function-name "${N}" --payload fileb://<TEMPORAL>/evento-humo.json --profile finanzas <TEMPORAL>/respuesta.json --query '[StatusCode,FunctionError]' --output text
# e. Invocación asíncrona, regla, permiso (antes que el destino) y destino.
aws lambda put-function-event-invoke-config --function-name "${N}" --maximum-retry-attempts 2 --maximum-event-age-in-seconds 3600 --destination-config "{\"OnFailure\":{\"Destination\":\"arn:aws:sqs:eu-south-2:211107604348:${N}-fallidos\"}}" --profile finanzas
aws events put-rule --name "${N}" --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/patron-transacciones.json --state ENABLED --description "Eventos de transaccion hacia ${N}, etapa 5" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=5 Key=Contexto,Value=informes Key=GestionadoPor,Value=cli --profile finanzas --query RuleArn --output text
aws lambda add-permission --function-name "${N}" --statement-id "eventbridge-${N}" --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn "arn:aws:events:eu-south-2:211107604348:rule/finanzas-eventos/${N}" --source-account 211107604348 --profile finanzas
aws events put-targets --rule "${N}" --event-bus-name finanzas-eventos --targets "[{\"Id\":\"lambda\",\"Arn\":\"arn:aws:lambda:eu-south-2:211107604348:function:${N}\",\"RetryPolicy\":{\"MaximumRetryAttempts\":185,\"MaximumEventAgeInSeconds\":86400},\"DeadLetterConfig\":{\"Arn\":\"arn:aws:sqs:eu-south-2:211107604348:${N}-fallidos\"}}]" --profile finanzas --query FailedEntryCount --output text
# Comprobación: regla ENABLED con el patrón, destino con DLQ, permiso con SourceArn y SourceAccount.
aws events list-targets-by-rule --rule "${N}" --event-bus-name finanzas-eventos --profile finanzas --query 'Targets[].[Arn,RetryPolicy.MaximumEventAgeInSeconds,DeadLetterConfig.Arn]' --output text
aws lambda get-policy --function-name "${N}" --profile finanzas --query Policy --output text

# ---------------------------------------------------------------------------
# D4 Publicador de eventos (outbox por Streams, ADR 0015)
# ---------------------------------------------------------------------------
# a. Logs, rol y política. Simulador: GetRecords en el stream de finanzas-datos → allowed; en el
#    de otra tabla, GetItem y PutItem en la tabla, PutEvents al bus default y otra cola → implicitDeny.
aws logs create-log-group --log-group-name /aws/lambda/finanzas-publicador-eventos --tags Proyecto=finanzas-app,Etapa=5,Contexto=plataforma,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-publicador-eventos --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-publicador-eventos --assume-role-policy-document file://infra/politicas/finanzas-publicador-eventos/confianza.json --description "Rol de ejecucion de la Lambda finanzas-publicador-eventos, etapa 5" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=5 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas --query 'Role.Arn' --output text
aws iam put-role-policy --role-name finanzas-publicador-eventos --policy-name finanzas-publicador-eventos --policy-document file://infra/politicas/finanzas-publicador-eventos/permisos.json --profile finanzas
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-publicador-eventos --action-names events:PutEvents --resource-arns arn:aws:events:eu-south-2:211107604348:event-bus/default --profile finanzas --query 'EvaluationResults[0].EvalDecision' --output text
# b. Cola de fallidos del mapeo: solo metadatos, 14 días, SSE-SQS, sin política de cola.
aws sqs create-queue --queue-name finanzas-publicador-fallidos --attributes MessageRetentionPeriod=1209600,SqsManagedSseEnabled=true --tags Proyecto=finanzas-app,Etapa=5,Contexto=plataforma,GestionadoPor=cli --profile finanzas --query QueueUrl --output text
# c. Lambda. Sin paréntesis en --description: el guardián corta el comando en ellos.
#    Prueba de humo: {"Records":[]} → {"batchItemFailures": []}.
scripts/empaquetar-lambda.sh plataforma
# → sha256 (base64) h/J1Z1EMtuS/89KkuXBMRIhvn9c0I9O6JnAt5PjUubI=
aws lambda create-function --function-name finanzas-publicador-eventos --description "Publicador de eventos de dominio, outbox por Streams, etapa 5" --runtime python3.13 --architectures arm64 --handler plataforma.publicador.entrada.handler.handler --role arn:aws:iam::211107604348:role/finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 30 --tracing-config Mode=Active --environment "Variables={BUS_EVENTOS=finanzas-eventos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=5,Contexto=plataforma,GestionadoPor=cli --profile finanzas --query '[FunctionArn,CodeSha256]' --output text
aws lambda wait function-active-v2 --function-name finanzas-publicador-eventos --profile finanzas
aws lambda invoke --function-name finanzas-publicador-eventos --payload fileb://<TEMPORAL>/lote-vacio.json --profile finanzas <TEMPORAL>/respuesta.json --query '[StatusCode,FunctionError]' --output text
# d. Mapeo de Streams: se crea el último, cuando ya existen los consumidores (D3).
aws dynamodb describe-table --table-name finanzas-datos --profile finanzas --query Table.LatestStreamArn --output text
aws lambda create-event-source-mapping --function-name finanzas-publicador-eventos --event-source-arn arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-datos/stream/2026-12-02T22:46:20.377 --starting-position LATEST --batch-size 100 --maximum-batching-window-in-seconds 1 --parallelization-factor 1 --maximum-retry-attempts 3 --maximum-record-age-in-seconds 3600 --bisect-batch-on-function-error --function-response-types ReportBatchItemFailures --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:211107604348:finanzas-publicador-fallidos"}}' --filter-criteria file://infra/eventos/filtro-publicador.json --metrics-config Metrics=EventCount --tags Proyecto=finanzas-app,Etapa=5,Contexto=plataforma,GestionadoPor=cli --profile finanzas --query '[UUID,State]' --output text
# → UUID e6df3c79-1d23-482f-83c3-8269770b4fb6; Enabled tras unos segundos.
aws lambda get-event-source-mapping --uuid e6df3c79-1d23-482f-83c3-8269770b4fb6 --profile finanzas --query '[State,LastProcessingResult]' --output text

# ---------------------------------------------------------------------------
# D5 API de informes (solo lectura)
# ---------------------------------------------------------------------------
aws logs create-log-group --log-group-name /aws/lambda/finanzas-informes-api --tags Proyecto=finanzas-app,Etapa=5,Contexto=informes,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-informes-api --retention-in-days 7 --profile finanzas
aws iam create-role --role-name finanzas-informes-api --assume-role-policy-document file://infra/politicas/finanzas-informes-api/confianza.json --description "Rol de ejecucion de la Lambda finanzas-informes-api, etapa 5" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=5 Key=Contexto,Value=informes Key=GestionadoPor,Value=cli --profile finanzas --query 'Role.Arn' --output text
aws iam put-role-policy --role-name finanzas-informes-api --policy-name finanzas-informes-api --policy-document file://infra/politicas/finanzas-informes-api/permisos.json --profile finanzas
# Simulador: GetItem y Query USER# → allowed; PutItem, SISTEMA y Scan → implicitDeny.
aws lambda create-function --function-name finanzas-informes-api --description "API HTTP de informes, solo lectura, etapa 5" --runtime python3.13 --architectures arm64 --handler contextos.informes.entrada.api.handler --role arn:aws:iam::211107604348:role/finanzas-informes-api --zip-file fileb://dist/informes.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=5,Contexto=informes,GestionadoPor=cli --profile finanzas --query '[FunctionArn,CodeSha256]' --output text
aws lambda wait function-active-v2 --function-name finanzas-informes-api --profile finanzas
# Prueba directa: GET /v1/informes/resumen?mes=2026-12 de un usuario ficticio (evento generado
# con tests/integracion/eventos_http.py en una carpeta temporal) → 200, mes a cero, sin escribir.
aws lambda invoke --function-name finanzas-informes-api --payload fileb://<TEMPORAL>/evento-get-resumen.json --profile finanzas <TEMPORAL>/respuesta.json --query '[StatusCode,FunctionError]' --output text
# Integración, permiso (solo GET /v1/informes/*) y rutas con el authorizer desde su creación.
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY --integration-uri arn:aws:lambda:eu-south-2:211107604348:function:finanzas-informes-api --payload-format-version 2.0 --timeout-in-millis 12000 --description "Lambda finanzas-informes-api" --profile finanzas --query IntegrationId --output text
# → IntegrationId tcl6f1r
aws lambda add-permission --function-name finanzas-informes-api --statement-id apigateway-finanzas-api-informes --action lambda:InvokeFunction --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:eu-south-2:211107604348:z95mnpns7e/*/GET/v1/informes/*" --source-account 211107604348 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/informes/resumen" --target integrations/tcl6f1r --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/informes/evolucion" --target integrations/tcl6f1r --authorization-type JWT --authorizer-id o3q6si --profile finanzas
# → RouteId pokxtr4 y eb9i84n. Sin token: 401 en las dos; /v1/informes/otra: 404.
curl -sS -o /dev/null -w '%{http_code}\n' "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/informes/resumen?mes=2026-12"

# ---------------------------------------------------------------------------
# D6 Migración 0002: relleno de informes (la ejecuta el usuario, con confirmación [s/N])
# ---------------------------------------------------------------------------
# La tabla no tenía transacciones: la migración solo quedó registrada (2026-12-06T23:21:15Z).
scripts/migrar.sh --simular
scripts/migrar.sh
aws dynamodb get-item --table-name finanzas-datos --key '{"PK":{"S":"SISTEMA"},"SK":{"S":"MIGRACION#0002"}}' --profile finanzas --query 'Item.[aplicadaEn.S,descripcion.S]' --output text

# ---------------------------------------------------------------------------
# D7 Web con la pantalla Resumen (sin recursos nuevos)
# ---------------------------------------------------------------------------
scripts/deploy-frontend.sh
# → index-BYzzuxu-.js, invalidación I92XMKZXSZ1V3AJL8SL3WDCI6V. Comprobado: index.html apunta al
#   asset nuevo y este contiene la ruta de informes.
curl -sS https://d2p2v3xreq3qqe.cloudfront.net/ | grep -o 'assets/index-[^"]*'

# ---------------------------------------------------------------------------
# D8 Pruebas de extremo a extremo (sin recursos nuevos)
# ---------------------------------------------------------------------------
# Eventos y resumen: 0 fallos. Registrar, editar (y 412 con If-Match antiguo), mover de mes y
# borrar actualizan el resumen en 0 a 6 s; reenviar dos veces el mismo TransaccionRegistrada con
# put-events deja el resumen idéntico (también recalculadoEn: no se reescribe); colas de fallidos
# vacías; FilteredOutEventCount > 0 en el mapeo (INFTX# y TAG# no invocan al publicador); el
# importe de prueba no aparece en los logs de ninguna de las 5 Lambdas.
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-eventos.sh
# Regresión: transacciones (0 fallos) y plantillas (0 fallos). Desde esta etapa, cada
# transacción deja ítems de informes: scripts/lib/pruebas-e2e.sh los borra al terminar
# (limpiar_informes). Tras las tres pruebas, en la tabla solo quedan los ítems SISTEMA.
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk WEB_ORIGEN=https://d2p2v3xreq3qqe.cloudfront.net scripts/probar-api-transacciones.sh
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-api-plantillas.sh
aws dynamodb scan --table-name finanzas-datos --projection-expression 'PK,SK' --profile finanzas --output text --query 'Items[].[PK.S,SK.S]'

# ---------------------------------------------------------------------------
# Cierre: código final tras las revisiones de arquitectura y seguridad
# ---------------------------------------------------------------------------
# Validación de usuarioId e idEvento en el borde, antes/despues del mismo movimiento, hasta
# imposible → 400, envoltura protegida en el publicador. Mismos comandos para las cinco.
scripts/empaquetar-lambda.sh informes
scripts/empaquetar-lambda.sh plataforma
scripts/empaquetar-lambda.sh transacciones
# → informes aXbMdCKOv4m8H9w6533jHFimWXsSiJ6JKwJIvkUwHiA=, plataforma
#   WR99e0ZC9ES+ZIQnKgxuTxNW/wlGFbdDhHR9nVptFGA=, transacciones d4fIsBQ9YDgoY8CN+jXjOKP0tcssWs6TulLZ5PHfbZo=
#   (en transacciones solo cambió un comentario de compartido/mes.py).
aws lambda update-function-code --function-name finanzas-proyector-resumen --zip-file fileb://dist/informes.zip --profile finanzas --query CodeSha256 --output text
aws lambda update-function-code --function-name finanzas-proyector-etiquetas --zip-file fileb://dist/informes.zip --profile finanzas --query CodeSha256 --output text
aws lambda update-function-code --function-name finanzas-informes-api --zip-file fileb://dist/informes.zip --profile finanzas --query CodeSha256 --output text
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas --query CodeSha256 --output text
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas --query CodeSha256 --output text
# E2E de nuevo: 0 fallos, con los logs revisados también para el importe editado, la etiqueta y el sub.
