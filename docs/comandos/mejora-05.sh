#!/usr/bin/env bash
# Mejora 05: exportar e importar los datos de cada persona (plan docs/v2/05-exportar-datos.md,
# ADR 0036). Rama mejoras/05-exportar-datos.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez. Sin secretos.
# El ID de la cuenta aparece como <CUENTA>. Etiquetas en todo lo nuevo:
#   Proyecto=finanzas-app,Etapa=v2-05,Contexto=<contexto>,GestionadoPor=cli
# Orden de despliegue: sección 13.3 del plan (consumidor antes que productor).

# ---------------------------------------------------------------------------
# Fase 1 (21/12/2026): zips, copia de vuelta atrás y consumidor de solicitudes.
# ---------------------------------------------------------------------------
# 1.1 Zips reproducibles (prueba de humo incluida).
for C in transacciones plantillas presupuestos recurrentes plataforma portabilidad; do
  scripts/empaquetar-lambda.sh "${C}"
done

# 1.2 Copia de vuelta atrás de las 11 Lambdas que cambian (dist/ está en .gitignore). Verificado:
#     cada copia coincide con el CodeSha256 desplegado.
for F in finanzas-transacciones-api finanzas-solicitudes-transacciones finanzas-plantillas-api \
  finanzas-contador-usos-plantillas finanzas-presupuestos-api finanzas-alertas-presupuesto \
  finanzas-recurrentes-api finanzas-ejecutor-recurrentes finanzas-publicador-eventos \
  finanzas-pre-registro finanzas-tras-confirmar; do
  curl -s -o "dist/vuelta-atras-05/${F}.zip" \
    "$(aws lambda get-function --function-name "${F}" --profile finanzas --query Code.Location --output text)"
done
# Volver atrás una función: aws lambda update-function-code --function-name <F> \
#   --zip-file fileb://dist/vuelta-atras-05/<F>.zip --profile finanzas

# 1.3 Consumidor antes que productor: solicitudes-transacciones acepta finanzas.portabilidad...
aws lambda update-function-code --function-name finanzas-solicitudes-transacciones \
  --zip-file fileb://dist/transacciones.zip --profile finanzas --query CodeSha256 --output text
aws lambda wait function-updated-v2 --function-name finanzas-solicitudes-transacciones --profile finanzas
# ...y después su regla admite la fuente nueva.
aws events put-rule --name finanzas-solicitudes-transacciones --event-bus-name finanzas-eventos \
  --event-pattern file://infra/eventos/patron-solicitudes.json --profile finanzas

# ---------------------------------------------------------------------------
# Fase 2 (21/12/2026): las 4 Lambdas de portabilidad de cada contexto y sus reglas.
#   <C> = transacciones | plantillas | presupuestos | recurrentes; F = finanzas-<C>-portabilidad.
# ---------------------------------------------------------------------------
# 2.1 Las 7 políticas nuevas, validadas antes de usarlas (0 hallazgos en las 7).
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY \
  --policy-document file://infra/politicas/<ROL>/permisos.json --profile finanzas --query findings
# 2.2 Cola de fallidos (SSE-SQS, 4 días, ADR 0016) con su política (solo su regla).
#     <TEMPORAL>/attrs.json = {"Policy": <cola-fallidos.json como texto>,
#                              "MessageRetentionPeriod": "345600", "SqsManagedSseEnabled": "true"}
aws sqs create-queue --queue-name finanzas-<C>-portabilidad-fallidos --attributes file://<TEMPORAL>/attrs.json \
  --tags Proyecto=finanzas-app,Etapa=v2-05,Contexto=<C>,GestionadoPor=cli --profile finanzas
# 2.3 Rol, política en línea (con el nombre del rol, como los demás) y grupo de logs de 7 días.
aws iam create-role --role-name F --assume-role-policy-document file://infra/politicas/F/confianza.json \
  --description "Lambda F, mejora 05" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=v2-05 \
  Key=Contexto,Value=<C> Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name F --policy-name F --policy-document file://infra/politicas/F/permisos.json --profile finanzas
aws logs create-log-group --log-group-name /aws/lambda/F --tags Proyecto=finanzas-app,Etapa=v2-05,Contexto=<C>,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/F --retention-in-days 7 --profile finanzas
# 2.4 La función (capa gestionada de Powertools 44, arm64, X-Ray).
aws lambda create-function --function-name F --description "Exportar e importar la parte de <C>, mejora 05" \
  --runtime python3.13 --architectures arm64 --handler contextos.<C>.entrada.portabilidad.handler \
  --role arn:aws:iam::<CUENTA>:role/F --zip-file fileb://dist/<C>.zip \
  --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 \
  --memory-size 256 --timeout 60 --tracing-config Mode=Active \
  --environment "Variables={TABLA_DATOS=finanzas-datos,BUCKET_PORTABILIDAD=finanzas-portabilidad-5b8e2c71,POWERTOOLS_SERVICE_NAME=<C>-portabilidad,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" \
  --tags Proyecto=finanzas-app,Etapa=v2-05,Contexto=<C>,GestionadoPor=cli --profile finanzas
# 2.5 Invocación asíncrona: 2 reintentos, 1 h, fallidos a su cola.
aws lambda put-function-event-invoke-config --function-name F --maximum-retry-attempts 2 \
  --maximum-event-age-in-seconds 3600 \
  --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:<CUENTA>:F-fallidos"}}' --profile finanzas
# 2.6 Regla (transacciones: patron-portabilidad-transacciones.json; el resto: patron-portabilidad-contextos.json),
#     permiso de invocación y destino con su DLQ (misma RetryPolicy que las reglas existentes).
aws events put-rule --name F --event-bus-name finanzas-eventos --event-pattern file://infra/eventos/<PATRON>.json \
  --description "Portabilidad de <C>, mejora 05" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=v2-05 \
  Key=Contexto,Value=<C> Key=GestionadoPor,Value=cli --profile finanzas
aws lambda add-permission --function-name F --statement-id eventbridge-F --action lambda:InvokeFunction \
  --principal events.amazonaws.com --source-arn arn:aws:events:eu-south-2:<CUENTA>:rule/finanzas-eventos/F --profile finanzas
aws events put-targets --rule F --event-bus-name finanzas-eventos --profile finanzas --targets \
  '[{"Id":"lambda","Arn":"arn:aws:lambda:eu-south-2:<CUENTA>:function:F","DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:<CUENTA>:F-fallidos"},"RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400}}]'

# ---------------------------------------------------------------------------
# Fase 3 (21/12/2026): bucket, cola compartida, Lambdas de archivos y de eventos, regla y notificaciones.
# ---------------------------------------------------------------------------
B=finanzas-portabilidad-5b8e2c71
aws s3api create-bucket --bucket "${B}" --region eu-south-2 \
  --create-bucket-configuration LocationConstraint=eu-south-2 --profile finanzas
aws s3api put-bucket-tagging --bucket "${B}" --profile finanzas --tagging \
  'TagSet=[{Key=Proyecto,Value=finanzas-app},{Key=Etapa,Value=v2-05},{Key=Contexto,Value=portabilidad},{Key=GestionadoPor,Value=cli}]'
aws s3api put-public-access-block --bucket "${B}" --public-access-block-configuration file://infra/s3/portabilidad/bloqueo-publico.json --profile finanzas
aws s3api put-bucket-encryption --bucket "${B}" --server-side-encryption-configuration file://infra/s3/portabilidad/cifrado.json --profile finanzas
aws s3api put-bucket-ownership-controls --bucket "${B}" --ownership-controls 'Rules=[{ObjectOwnership=BucketOwnerEnforced}]' --profile finanzas
aws s3api put-bucket-policy --bucket "${B}" --policy file://infra/s3/portabilidad/politica.json --profile finanzas
aws s3api put-bucket-lifecycle-configuration --bucket "${B}" --lifecycle-configuration file://infra/s3/portabilidad/ciclo-de-vida.json --profile finanzas
aws s3api put-bucket-cors --bucket "${B}" --cors-configuration file://infra/s3/portabilidad/cors.json --profile finanzas

# Cola compartida por archivos, eventos y la regla de portabilidad-eventos (política: solo esa regla).
aws sqs create-queue --queue-name finanzas-portabilidad-fallidos --attributes file://<TEMPORAL>/attrs.json \
  --tags Proyecto=finanzas-app,Etapa=v2-05,Contexto=portabilidad,GestionadoPor=cli --profile finanzas

# Roles, política en línea y logs de 7 días de R = finanzas-portabilidad-{archivos,eventos,api}
# (el de la API se crea aquí; su función, en la fase 5). Mismos comandos que en 2.3, Contexto=portabilidad.

# Funciones: archivos (512 MB, 60 s) y eventos (256 MB, 900 s: 5.000 transacciones a 10/s).
aws lambda create-function --function-name finanzas-portabilidad-<N> --description "<DESCRIPCION>" \
  --runtime python3.13 --architectures arm64 --handler contextos.portabilidad.entrada.<N>.handler \
  --role arn:aws:iam::<CUENTA>:role/finanzas-portabilidad-<N> --zip-file fileb://dist/portabilidad.zip \
  --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 \
  --memory-size <MB> --timeout <S> --tracing-config Mode=Active \
  --environment "Variables={TABLA_DATOS=finanzas-datos,BUCKET_PORTABILIDAD=finanzas-portabilidad-5b8e2c71,POWERTOOLS_SERVICE_NAME=portabilidad-<N>,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" \
  --tags Proyecto=finanzas-app,Etapa=v2-05,Contexto=portabilidad,GestionadoPor=cli --profile finanzas
aws lambda put-function-event-invoke-config --function-name finanzas-portabilidad-<N> --maximum-retry-attempts 2 \
  --maximum-event-age-in-seconds 3600 \
  --destination-config '{"OnFailure":{"Destination":"arn:aws:sqs:eu-south-2:<CUENTA>:finanzas-portabilidad-fallidos"}}' --profile finanzas

# Regla de ImportacionConfirmada, con su permiso y su destino (como en 2.6).
aws events put-rule --name finanzas-portabilidad-eventos --event-bus-name finanzas-eventos \
  --event-pattern file://infra/eventos/patron-portabilidad-eventos.json --description "Importación confirmada, mejora 05" \
  --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=v2-05 Key=Contexto,Value=portabilidad Key=GestionadoPor,Value=cli --profile finanzas
aws lambda add-permission --function-name finanzas-portabilidad-eventos --statement-id eventbridge-finanzas-portabilidad-eventos \
  --action lambda:InvokeFunction --principal events.amazonaws.com \
  --source-arn arn:aws:events:eu-south-2:<CUENTA>:rule/finanzas-eventos/finanzas-portabilidad-eventos --profile finanzas
aws events put-targets --rule finanzas-portabilidad-eventos --event-bus-name finanzas-eventos --profile finanzas --targets \
  '[{"Id":"lambda","Arn":"arn:aws:lambda:eu-south-2:<CUENTA>:function:finanzas-portabilidad-eventos","DeadLetterConfig":{"Arn":"arn:aws:sqs:eu-south-2:<CUENTA>:finanzas-portabilidad-fallidos"},"RetryPolicy":{"MaximumRetryAttempts":185,"MaximumEventAgeInSeconds":86400}}]'

# Permiso de S3 y, después, las 3 notificaciones (.parte.json, .subida.zip, .resultado.json).
aws lambda add-permission --function-name finanzas-portabilidad-archivos --statement-id s3-finanzas-portabilidad \
  --action lambda:InvokeFunction --principal s3.amazonaws.com --source-arn "arn:aws:s3:::${B}" \
  --source-account <CUENTA> --profile finanzas
aws s3api put-bucket-notification-configuration --bucket "${B}" \
  --notification-configuration file://infra/s3/portabilidad/notificacion.json --profile finanzas

# ---------------------------------------------------------------------------
# Fase 4 (21/12/2026): publicador (traductores de portabilidad) y, después, su filtro de 4 patrones.
#   La política del publicador no limita la fuente de los eventos: sin cambios en IAM.
# ---------------------------------------------------------------------------
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name finanzas-publicador-eventos --profile finanzas
aws lambda list-event-source-mappings --function-name finanzas-publicador-eventos --profile finanzas --query 'EventSourceMappings[].UUID'
aws lambda update-event-source-mapping --uuid <UUID_DEL_MAPEO> --filter-criteria file://infra/eventos/filtro-publicador.json --profile finanzas
# Comprobado: State Enabled, 4 filtros, LastProcessingResult OK y 0 errores del publicador.

# ---------------------------------------------------------------------------
# Fase 5 (21/12/2026): la API. Desde aquí la función es accesible.
#   Tiempo de la Lambda 10 s e integración 12 s, como las otras 7 APIs (el plan decía 29 s: no hace
#   falta, la API solo escribe un ítem o firma una URL).
# ---------------------------------------------------------------------------
aws lambda create-function --function-name finanzas-portabilidad-api --description "API HTTP de portabilidad, exportar e importar, mejora 05" \
  --runtime python3.13 --architectures arm64 --handler contextos.portabilidad.entrada.api.handler \
  --role arn:aws:iam::<CUENTA>:role/finanzas-portabilidad-api --zip-file fileb://dist/portabilidad.zip \
  --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 \
  --memory-size 256 --timeout 10 --tracing-config Mode=Active \
  --environment "Variables={TABLA_DATOS=finanzas-datos,TABLA_IDEMPOTENCIA=finanzas-idempotencia,BUCKET_PORTABILIDAD=finanzas-portabilidad-5b8e2c71,POWERTOOLS_SERVICE_NAME=portabilidad-api,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" \
  --tags Proyecto=finanzas-app,Etapa=v2-05,Contexto=portabilidad,GestionadoPor=cli --profile finanzas
aws lambda add-permission --function-name finanzas-portabilidad-api --statement-id apigateway-finanzas-api-portabilidad \
  --action lambda:InvokeFunction --principal apigateway.amazonaws.com \
  --source-arn "arn:aws:execute-api:eu-south-2:<CUENTA>:z95mnpns7e/*/*/v1/portabilidad/*" --profile finanzas
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY \
  --integration-uri arn:aws:lambda:eu-south-2:<CUENTA>:function:finanzas-portabilidad-api \
  --payload-format-version 2.0 --timeout-in-millis 12000 --profile finanzas      # ix8cn6g
# Las 5 rutas, con el authorizer finanzas-cognito (o3q6si):
#   POST /v1/portabilidad/exportaciones · GET /v1/portabilidad/exportaciones/{id}
#   POST /v1/portabilidad/importaciones/url-subida · GET /v1/portabilidad/importaciones/{id}
#   POST /v1/portabilidad/importaciones/{id}/confirmar
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "<RUTA>" --authorization-type JWT \
  --authorizer-id o3q6si --target integrations/ix8cn6g --profile finanzas
# Límites de los 2 GET (5/10) desde infra/apigateway/stage.json; después, stage real = repositorio (diff vacío).
aws apigatewayv2 update-stage --api-id z95mnpns7e --stage-name '$default' --route-settings file://<TEMPORAL>/rutas.json --profile finanzas
# Prueba de humo: POST /v1/portabilidad/exportaciones sin token = 401.

# ---------------------------------------------------------------------------
# Fase 6 (21/12/2026): CSP, corte de Budgets, resto de redespliegues y deriva.
# ---------------------------------------------------------------------------
# 6.1 CSP: connect-src con el bucket nuevo. Antes, la política real = repositorio anterior (salvo el
#     XSSProtection vacío que añade AWS). Afecta a producción y a staging (comparten la política).
aws cloudfront get-response-headers-policy --id 71f2626b-236c-4ed1-8e63-ecca3f37871b --profile finanzas --query ETag --output text
aws cloudfront update-response-headers-policy --id 71f2626b-236c-4ed1-8e63-ecca3f37871b --if-match <ETAG> \
  --response-headers-policy-config file://infra/cloudfront/cabeceras-seguridad.json --profile finanzas

# 6.2 Corte de Budgets (ADR 0019): política del rol con los 7 ARN nuevos y la acción con 29 roles
#     (sigue en STANDBY). <TEMPORAL>/definicion.json = {"IamActionDefinition":{"PolicyArn":
#     "arn:aws:iam::<CUENTA>:policy/finanzas-cortar-app","Roles":[<los 29 roles de permisos.json>]}}
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion \
  --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets update-budget-action --account-id <CUENTA> --budget-name finanzas-presupuesto-mensual \
  --action-id 8ef11919-e472-45cf-b308-6960641734da --definition file://<TEMPORAL>/definicion.json --profile finanzas

# 6.3 Las otras 9 Lambdas que cambian (eventos y cron, después las APIs y al final Cognito).
#     finanzas-ejecutor-recurrentes, finanzas-contador-usos-plantillas, finanzas-alertas-presupuesto,
#     finanzas-transacciones-api, finanzas-plantillas-api, finanzas-presupuestos-api,
#     finanzas-recurrentes-api, finanzas-pre-registro, finanzas-tras-confirmar.
aws lambda update-function-code --function-name <F> --zip-file fileb://dist/<contexto>.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name <F> --profile finanzas

# 6.4 Deriva: 18 de 29. Las 11 Lambdas de informes, importacion, tickets y resumen_ia difieren solo en
#     compartido/partes_portables.py (archivo nuevo que no importan), comprobado con unzip y diff -rq.
scripts/comprobar-deriva.sh

# 6.5 Con la aprobación del usuario: copia de vuelta atrás de esas 11 (verificada con CodeSha256, como
#     en 1.2) y redespliegue (eventos y procesadores primero, las APIs al final).
#     finanzas-proyector-resumen, finanzas-proyector-etiquetas, finanzas-procesador-importacion,
#     finanzas-proyector-huellas-importacion, finanzas-procesador-tickets, finanzas-tickets-eventos,
#     finanzas-copia-resumen-ia, finanzas-generador-resumen-ia, finanzas-informes-api,
#     finanzas-importacion-api, finanzas-tickets-api.
for C in informes importacion tickets resumen_ia; do scripts/empaquetar-lambda.sh "${C}"; done
aws lambda update-function-code --function-name <F> --zip-file fileb://dist/<contexto>.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name <F> --profile finanzas
scripts/comprobar-deriva.sh      # 29 de 29. Alarma finanzas-lambda-errores en OK.

# ---------------------------------------------------------------------------
# Paso 5 (21/12/2026): prueba de extremo a extremo contra producción. Cuentas de prueba solo para
#   esta prueba, sin email (SUPPRESS); ocupan las plazas 7 y 8 del tope (ADR 0030) hasta borrarlas.
#   La contraseña la pone la librería de pruebas, aleatoria y solo en una variable.
# ---------------------------------------------------------------------------
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-a@example.com \
  --user-attributes Name=email,Value=prueba-a@example.com Name=email_verified,Value=true \
  --message-action SUPPRESS --profile finanzas
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-b@example.com \
  --user-attributes Name=email,Value=prueba-b@example.com Name=email_verified,Value=true \
  --message-action SUPPRESS --profile finanzas

# 5.1 Primera pasada: 93/110 (868 s). Exportar, transacciones, 401, aislamiento, rechazos y cupo, bien.
#     Fallo: importar plantillas, presupuestos y recurrentes da AccessDenied en dynamodb:GetItem
#     (sus políticas solo daban Query y PutItem; moto no evalúa IAM). Los datos de A y B se vaciaron.
export AWS_PROFILE=finanzas API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com \
  COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk
bash scripts/probar-portabilidad.sh

# 5.2 Corrección (con confirmación del usuario): GetItem en los 3 roles de contexto y s3:DeleteObject de
#     *.import.json en finanzas-portabilidad-eventos (fallo oculto: solo salta si la parte de
#     transacciones llega la última). Validadas (0 hallazgos) y aplicadas; real = repositorio.
aws iam put-role-policy --role-name <R> --policy-name <R> --policy-document file://infra/politicas/<R>/permisos.json --profile finanzas
#     Las 3 colas de fallidos de plantillas, presupuestos y recurrentes vaciadas (2 mensajes cada una,
#     solo identificadores de las cuentas de prueba).
aws sqs purge-queue --queue-url https://sqs.eu-south-2.amazonaws.com/<CUENTA>/finanzas-<C>-portabilidad-fallidos --profile finanzas
#     La segunda pasada de la prueba queda pendiente (decisión del usuario, 21/12/2026).

# 6.6 (21/12/2026) Correcciones tras la revisión y D10 (plan 18): redespliegue de 15 Lambdas.
#     Cambian los zips de portabilidad, plantillas, presupuestos y recurrentes, y el de plataforma
#     (lleva el dominio y la infraestructura de todos los contextos). Sin cambios de IAM, colas,
#     reglas ni rutas. Copia de vuelta atrás verificada con CodeSha256 (15 de 15):
for F in finanzas-portabilidad-api finanzas-portabilidad-archivos finanzas-portabilidad-eventos \
  finanzas-plantillas-api finanzas-contador-usos-plantillas finanzas-plantillas-portabilidad \
  finanzas-presupuestos-api finanzas-alertas-presupuesto finanzas-presupuestos-portabilidad \
  finanzas-recurrentes-api finanzas-ejecutor-recurrentes finanzas-recurrentes-portabilidad \
  finanzas-publicador-eventos finanzas-pre-registro finanzas-tras-confirmar; do
  curl -s -o "dist/vuelta-atras-05b/${F}.zip" \
    "$(aws lambda get-function --function-name "${F}" --profile finanzas --query Code.Location --output text)"
done
# Despliegue (eventos y procesadores primero, las APIs al final), cada una seguida de
# `aws lambda wait function-updated --function-name <F> --profile finanzas`:
aws lambda update-function-code --function-name <F> --zip-file fileb://dist/<contexto>.zip --profile finanzas
# Volver atrás: --zip-file fileb://dist/vuelta-atras-05b/<F>.zip
# Resultado: scripts/comprobar-deriva.sh 29 de 29; alarma finanzas-lambda-errores en OK.

# 5.3 (21/12/2026) Segunda pasada, tras la corrección de IAM, D10 y el redespliegue de 6.6, con dos
#     comprobaciones nuevas de D10 (un movimiento inválido deja BORRADOR con 1 descarte
#     datos-no-validos; los resultados traen motivos y noImportadas): 111/111 (209 s), limpieza
#     completa. En los 7 grupos de logs de portabilidad: 0 AccessDenied, 0 avisos del 403, 0 ERROR.
export AWS_PROFILE=finanzas API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com \
  COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk
bash scripts/probar-portabilidad.sh
aws logs filter-log-events --log-group-name /aws/lambda/<F> --start-time <ms> --filter-pattern '?AccessDenied ?"no accesible" ?ERROR' --query 'length(events)' --profile finanzas
