#!/bin/bash
# Etapa 4: Frontend y registro en 5 segundos.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos.
# Cada comando va en una sola línea: el guardián da falsos positivos con `aws` partido con `\`
# y con `;` o paréntesis dentro de un texto entre comillas.
echo "Esto es un registro de comandos, no un script ejecutable." >&2
exit 1

# ---------------------------------------------------------------------------
# 4.0 Comprobaciones previas (solo lectura)
# ---------------------------------------------------------------------------
# Código de transacciones en AWS (etapa 3) frente al zip actual: distintos, hay que desplegar.
aws lambda get-function --function-name finanzas-transacciones-api --profile finanzas --query '{Sha:Configuration.CodeSha256,Capa:Configuration.Layers[0].Arn}' --output json
aws apigatewayv2 get-routes --api-id z95mnpns7e --profile finanzas --query 'Items[].[RouteKey,AuthorizationType,AuthorizerId]' --output text

# ---------------------------------------------------------------------------
# 4.A Transacciones con origen y tope (ADR 0005 y 0008)
# ---------------------------------------------------------------------------
# Cambio compatible: las respuestas solo ganan campos (origenId, truncado).
make empaquetar
# → sha256 (base64) mzT9iWIgUGjGAriDsDpdjXKlm9aFn6AeziKyCgHlM+s=
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas --query CodeSha256 --output text
aws lambda wait function-updated-v2 --function-name finanzas-transacciones-api --profile finanzas
aws lambda get-function --function-name finanzas-transacciones-api --profile finanzas --query '[Configuration.CodeSha256,Configuration.LastUpdateStatus]' --output text

# ---------------------------------------------------------------------------
# 4.B Grupo de logs de la Lambda de plantillas (antes que la función)
# ---------------------------------------------------------------------------
aws logs create-log-group --log-group-name /aws/lambda/finanzas-plantillas-api --tags Proyecto=finanzas-app,Etapa=4,Contexto=plantillas,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-plantillas-api --retention-in-days 7 --profile finanzas
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/finanzas-plantillas-api --profile finanzas --query 'logGroups[].[logGroupName,retentionInDays,arn]' --output text

# ---------------------------------------------------------------------------
# 4.C Rol de ejecución y su política en línea (mínimo privilegio)
# ---------------------------------------------------------------------------
# Validación previa con Access Analyzer: sin hallazgos en las dos.
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/politicas/finanzas-plantillas-api/permisos.json --profile finanzas --query 'findings' --output json
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::IAM::AssumeRolePolicyDocument --policy-document file://infra/politicas/finanzas-plantillas-api/confianza.json --profile finanzas --query 'findings' --output json
aws iam create-role --role-name finanzas-plantillas-api --assume-role-policy-document file://infra/politicas/finanzas-plantillas-api/confianza.json --description "Rol de ejecucion de la Lambda finanzas-plantillas-api, etapa 4" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=4 Key=Contexto,Value=plantillas Key=GestionadoPor,Value=cli --profile finanzas --query 'Role.Arn' --output text
aws iam put-role-policy --role-name finanzas-plantillas-api --policy-name finanzas-plantillas-api --policy-document file://infra/politicas/finanzas-plantillas-api/permisos.json --profile finanzas
# Comprobado: la política en AWS es idéntica al archivo (diff de jq -S) y no hay gestionadas.
aws iam get-role-policy --role-name finanzas-plantillas-api --policy-name finanzas-plantillas-api --profile finanzas --query PolicyDocument --output json
aws iam list-attached-role-policies --role-name finanzas-plantillas-api --profile finanzas --query 'AttachedPolicies' --output json
# Simulador de IAM: plantillas-api.crear#… → allowed; transacciones-api.registrar#… → implicitDeny;
# finanzas-datos con USER#… → allowed, con SISTEMA → implicitDeny; Scan → implicitDeny.
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-plantillas-api --action-names dynamodb:PutItem --resource-arns arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-idempotencia --context-entries "ContextKeyName=dynamodb:LeadingKeys,ContextKeyValues=transacciones-api.registrar#abc123,ContextKeyType=stringList" --profile finanzas --query 'EvaluationResults[0].EvalDecision' --output text
aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::211107604348:role/finanzas-plantillas-api --action-names dynamodb:Scan --resource-arns arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-datos --profile finanzas --query 'EvaluationResults[0].EvalDecision' --output text

# ---------------------------------------------------------------------------
# 4.D Función Lambda finanzas-plantillas-api
# ---------------------------------------------------------------------------
make empaquetar CONTEXTO=plantillas
# → sha256 (base64) OY1w9/i4rFWDMZyaCdasrIV8Xyz/+7Bf2evH0anv+uc=
aws lambda create-function --function-name finanzas-plantillas-api --description "API HTTP de plantillas, etapa 4" --runtime python3.13 --architectures arm64 --handler contextos.plantillas.entrada.api.handler --role arn:aws:iam::211107604348:role/finanzas-plantillas-api --zip-file fileb://dist/plantillas.zip --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --memory-size 256 --timeout 10 --tracing-config Mode=Active --environment "Variables={TABLA_DATOS=finanzas-datos,TABLA_IDEMPOTENCIA=finanzas-idempotencia,POWERTOOLS_SERVICE_NAME=plantillas,POWERTOOLS_METRICS_NAMESPACE=finanzas,POWERTOOLS_LOG_LEVEL=INFO}" --tags Proyecto=finanzas-app,Etapa=4,Contexto=plantillas,GestionadoPor=cli --profile finanzas --query '[FunctionArn,CodeSha256]' --output text
aws lambda wait function-active-v2 --function-name finanzas-plantillas-api --profile finanzas
aws lambda get-function --function-name finanzas-plantillas-api --profile finanzas --query '[Configuration.State,Configuration.CodeSha256,Configuration.LoggingConfig.LogGroup]' --output text
# Prueba directa, sin API: GET /v1/plantillas de un usuario ficticio (no escribe). El evento se
# genera con tests/integracion/eventos_http.py en una carpeta temporal, nunca en el repositorio.
# Resultado: 200 con {"plantillas":[]}.
aws lambda invoke --function-name finanzas-plantillas-api --payload fileb://evento-get-plantillas.json --profile finanzas respuesta-get-plantillas.json --query '[StatusCode,FunctionError]' --output text

# ---------------------------------------------------------------------------
# 4.E En finanzas-api: integración, permiso y rutas (en este orden)
# ---------------------------------------------------------------------------
# Las rutas van al final y nacen ya con el authorizer: con el despliegue automático, una ruta
# está activa en cuanto se crea, y así nunca hay una ventana sin token ni sin permiso.
aws apigatewayv2 create-integration --api-id z95mnpns7e --integration-type AWS_PROXY --integration-uri arn:aws:lambda:eu-south-2:211107604348:function:finanzas-plantillas-api --payload-format-version 2.0 --timeout-in-millis 12000 --description "Lambda finanzas-plantillas-api" --profile finanzas --query IntegrationId --output text
# → IntegrationId v8bgh18
aws lambda add-permission --function-name finanzas-plantillas-api --statement-id apigateway-finanzas-api-plantillas --action lambda:InvokeFunction --principal apigateway.amazonaws.com --source-arn "arn:aws:execute-api:eu-south-2:211107604348:z95mnpns7e/*/*/v1/plantillas*" --source-account 211107604348 --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/plantillas" --target integrations/v8bgh18 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "POST /v1/plantillas" --target integrations/v8bgh18 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "GET /v1/plantillas/{id}" --target integrations/v8bgh18 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "PUT /v1/plantillas/{id}" --target integrations/v8bgh18 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
aws apigatewayv2 create-route --api-id z95mnpns7e --route-key "DELETE /v1/plantillas/{id}" --target integrations/v8bgh18 --authorization-type JWT --authorizer-id o3q6si --profile finanzas
# → RouteId mg36ubd, xt2ffnb, 4fsgiar, ktwelyb, wf69eji
# Comprobación: sin token, 401 en las 5 (de API Gateway); /v1/plantillas/x/registrar, 404.
curl -sS -o /dev/null -w '%{http_code}\n' https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/plantillas

# ---------------------------------------------------------------------------
# 4.F Pruebas de extremo a extremo
# ---------------------------------------------------------------------------
# Utilidades comunes en scripts/lib/pruebas-e2e.sh (tokens de los usuarios de prueba, que
# quedan desactivados al terminar). Transacciones: 0 fallos. Plantillas: 40/40 dos veces,
# incluido el doble toque (dos POST a la vez con la misma clave e id: una sola transacción).
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-api-transacciones.sh
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-api-plantillas.sh
# Después (solo lectura): en la tabla, solo los ítems SISTEMA; usuarios de prueba Enabled=False;
# en los logs de plantillas, ningún eyJ ni nombre de prueba; métrica PlantillasCreadas.
aws dynamodb scan --table-name finanzas-datos --projection-expression 'PK,SK' --profile finanzas --output text --query 'Items[].[PK.S,SK.S]'
aws cloudwatch list-metrics --namespace finanzas --profile finanzas --query 'Metrics[].MetricName' --output text

# ---------------------------------------------------------------------------
# 4.6 Prueba en el navegador (paso 6) y limpieza de sus datos
# ---------------------------------------------------------------------------
# prueba-a, activada a mano por el usuario con una contraseña elegida por él (read -rs, nunca
# escrita). Tras la prueba: se borraron sus dos ítems (una plantilla y una transacción) y se
# desactivó. Los ítems se identificaron con el scan de arriba (PK = USER#<sub de prueba-a>).
aws dynamodb delete-item --table-name finanzas-datos --key '{"PK":{"S":"USER#<SUB_DE_PRUEBA_A>"},"SK":{"S":"TEMPLATE#<ID>"}}' --profile finanzas
aws dynamodb delete-item --table-name finanzas-datos --key '{"PK":{"S":"USER#<SUB_DE_PRUEBA_A>"},"SK":{"S":"TX#<FECHA>#<ID>"}}' --profile finanzas
aws cognito-idp admin-disable-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-a@example.com --profile finanzas

# ---------------------------------------------------------------------------
# 4.7 Hosting: S3 privado + CloudFront con OAC (ADR 0014)
# ---------------------------------------------------------------------------
# a. Bucket con sufijo aleatorio (openssl rand -hex 4), ACL desactivadas desde la creación.
aws s3api create-bucket --bucket finanzas-web-79d2d087 --region eu-south-2 --create-bucket-configuration LocationConstraint=eu-south-2 --object-ownership BucketOwnerEnforced --profile finanzas
aws s3api put-public-access-block --bucket finanzas-web-79d2d087 --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true --profile finanzas
aws s3api put-bucket-tagging --bucket finanzas-web-79d2d087 --tagging 'TagSet=[{Key=Proyecto,Value=finanzas-app},{Key=Etapa,Value=4},{Key=Contexto,Value=plataforma},{Key=GestionadoPor,Value=cli}]' --profile finanzas
# Comprobación: bloqueo completo, BucketOwnerEnforced, AES256 (SSE-S3 por defecto), eu-south-2.
aws s3api get-public-access-block --bucket finanzas-web-79d2d087 --profile finanzas
aws s3api get-bucket-encryption --bucket finanzas-web-79d2d087 --profile finanzas

# b. OAC: CloudFront firma (SigV4) cada lectura al bucket.
aws cloudfront create-origin-access-control --origin-access-control-config '{"Name":"finanzas-web-oac","Description":"CloudFront lee el bucket privado finanzas-web, etapa 4","SigningProtocol":"sigv4","SigningBehavior":"always","OriginAccessControlOriginType":"s3"}' --profile finanzas --query 'OriginAccessControl.Id' --output text
# → EK6DOQ3WRDS51

# c. Cabeceras de seguridad (CSP y compañía), desde infra/cloudfront/cabeceras-seguridad.json.
aws cloudfront create-response-headers-policy --response-headers-policy-config file://infra/cloudfront/cabeceras-seguridad.json --profile finanzas --query 'ResponseHeadersPolicy.Id' --output text
# → 71f2626b-236c-4ed1-8e63-ecca3f37871b

# d. Distribución, desde infra/cloudfront/distribucion.json (caché gestionada CachingOptimized,
#    comprobada con list-cache-policies --type managed).
aws cloudfront list-cache-policies --type managed --profile finanzas --query "CachePolicyList.Items[?CachePolicy.CachePolicyConfig.Name=='Managed-CachingOptimized'].CachePolicy.Id" --output text
aws cloudfront create-distribution-with-tags --distribution-config-with-tags file://infra/cloudfront/distribucion.json --profile finanzas --query 'Distribution.[Id,ARN,DomainName,Status]' --output text
# → E11JG4XWC1ZG0Q, d2p2v3xreq3qqe.cloudfront.net (tarda unos minutos en pasar a Deployed)

# e. Política del bucket: solo esta distribución lee. Validada antes; AWS la da por no pública.
aws accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::S3::Bucket --policy-document file://infra/politicas/finanzas-web-bucket/politica.json --profile finanzas --query 'findings' --output json
aws s3api put-bucket-policy --bucket finanzas-web-79d2d087 --policy file://infra/politicas/finanzas-web-bucket/politica.json --profile finanzas
aws s3api get-bucket-policy-status --bucket finanzas-web-79d2d087 --profile finanzas --query 'PolicyStatus.IsPublic' --output text

# f. CORS de la API: se añade el origen de CloudFront. update-api SUSTITUYE la configuración:
#    se lee antes y se reenvía entera (solo cambia AllowOrigins).
aws apigatewayv2 get-api --api-id z95mnpns7e --profile finanzas --query 'CorsConfiguration' --output json
aws apigatewayv2 update-api --api-id z95mnpns7e --cors-configuration '{"AllowOrigins":["http://localhost:5173","https://d2p2v3xreq3qqe.cloudfront.net"],"AllowMethods":["GET","POST","PUT","DELETE"],"AllowHeaders":["authorization","content-type","idempotency-key","if-match"],"ExposeHeaders":["etag","location"],"MaxAge":300}' --profile finanzas --query CorsConfiguration --output json

# g. Despliegue de la web (construye, sube assets con caché de un año e index.html sin caché,
#    borra assets viejos e invalida / e /index.html).
scripts/deploy-frontend.sh
# Comprobación: el bucket directo da 403 (solo CloudFront lee).
curl -sS -o /dev/null -w '%{http_code}\n' https://finanzas-web-79d2d087.s3.eu-south-2.amazonaws.com/index.html
# E2E con el origen de la web: "la web en CloudFront tiene permiso", 0 fallos.
WEB_ORIGEN=https://d2p2v3xreq3qqe.cloudfront.net API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-api-transacciones.sh
# Prueba en el navegador (ordenador y móvil, Safari) con prueba-a; después se borraron sus tres
# transacciones de prueba (delete-item, como en 4.6) y se desactivó.

# ---------------------------------------------------------------------------
# 4.8 Cognito: contraseña temporal a 3 días y el usuario del propietario
# ---------------------------------------------------------------------------
# a. update-user-pool SUSTITUYE todo lo que no se le pasa (el MFA volvería a OFF): se reenvía
#    la configuración entera. Comprobado con diff de describe-user-pool antes y después: solo
#    cambian TemporaryPasswordValidityDays (y UnusedAccountValidityDays, que la sigue) y el texto
#    de la invitación. MFA sigue OPTIONAL con TOTP.
aws cognito-idp update-user-pool --user-pool-id eu-south-2_EVKzVxutg --policies '{"PasswordPolicy":{"MinimumLength":8,"RequireUppercase":true,"RequireLowercase":true,"RequireNumbers":true,"RequireSymbols":false,"TemporaryPasswordValidityDays":3},"SignInPolicy":{"AllowedFirstAuthFactors":["PASSWORD"]}}' --deletion-protection ACTIVE --auto-verified-attributes email --verification-message-template '{"DefaultEmailOption":"CONFIRM_WITH_CODE"}' --mfa-configuration OPTIONAL --email-configuration EmailSendingAccount=COGNITO_DEFAULT --admin-create-user-config '{"AllowAdminCreateUserOnly":true,"InviteMessageTemplate":{"EmailSubject":"Tu acceso a finanzas-app","EmailMessage":"Hola. Tu usuario es {username} y tu contraseña temporal es {####}. Caduca en 3 días. Entra en https://d2p2v3xreq3qqe.cloudfront.net y elige una contraseña nueva la primera vez."}}' --user-attribute-update-settings AttributesRequireVerificationBeforeUpdate=email --account-recovery-setting '{"RecoveryMechanisms":[{"Priority":1,"Name":"verified_email"}]}' --user-pool-tags Contexto=plataforma,Etapa=3,GestionadoPor=cli,Proyecto=finanzas-app --user-pool-tier LITE --profile finanzas
aws cognito-idp get-user-pool-mfa-config --user-pool-id eu-south-2_EVKzVxutg --profile finanzas

# b. El usuario del propietario (dato, no infraestructura: no va al registro de recursos). Lo
#    lanzó el usuario en su terminal; su email no se escribe aquí. La invitación lleva la
#    contraseña temporal, que nadie más ve. MFA: opcional y sin activar (decisión del usuario).
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username <EMAIL> --user-attributes Name=email,Value=<EMAIL> Name=email_verified,Value=true --desired-delivery-mediums EMAIL --profile finanzas --query 'User.UserStatus' --output text
