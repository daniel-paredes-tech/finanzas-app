#!/bin/bash
# Etapa 3: Cognito.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez:
# cada bloque se ejecutó a mano tras comprobar el anterior. Sin secretos: las contraseñas
# van como <CONTRASEÑA_TEMPORAL> y el email del propietario como <EMAIL>.
# Cada comando va en una sola línea: el guardián da falsos positivos con `aws` partido con `\`
# y con `;` o paréntesis dentro de un texto entre comillas.
echo "Esto es un registro de comandos, no un script ejecutable." >&2
exit 1

# ---------------------------------------------------------------------------
# 0. Comprobaciones previas (solo lectura)
# ---------------------------------------------------------------------------
# Cognito responde en eu-south-2 y aún no hay ningún User Pool.
aws cognito-idp list-user-pools --max-results 5 --region eu-south-2 --profile finanzas --output json

# ---------------------------------------------------------------------------
# 4a. User Pool finanzas-usuarios
# ---------------------------------------------------------------------------
# Plan LITE; login con email sin distinguir mayúsculas (no se puede cambiar después); sin
# auto-registro, con invitación en español; contraseña de 8 con mayúscula, minúscula y número;
# el email nuevo no sustituye al viejo hasta verificarse; recuperación por email verificado;
# protección contra borrado. MFA OFF solo al crear: create-user-pool no permite activar TOTP.
aws cognito-idp create-user-pool --pool-name finanzas-usuarios --user-pool-tier LITE --username-attributes email --username-configuration CaseSensitive=false --auto-verified-attributes email --user-attribute-update-settings AttributesRequireVerificationBeforeUpdate=email --policies '{"PasswordPolicy":{"MinimumLength":8,"RequireUppercase":true,"RequireLowercase":true,"RequireNumbers":true,"RequireSymbols":false,"TemporaryPasswordValidityDays":7}}' --admin-create-user-config '{"AllowAdminCreateUserOnly":true,"InviteMessageTemplate":{"EmailSubject":"Tu acceso a finanzas-app","EmailMessage":"Hola. Tu usuario es {username} y tu contraseña temporal es {####}. Caduca en 7 días. Al entrar por primera vez tendrás que elegir una nueva."}}' --account-recovery-setting '{"RecoveryMechanisms":[{"Priority":1,"Name":"verified_email"}]}' --mfa-configuration OFF --deletion-protection ACTIVE --user-pool-tags Proyecto=finanzas-app,Etapa=3,Contexto=plataforma,GestionadoPor=cli --profile finanzas --query 'UserPool.{Id:Id,Arn:Arn,Tier:UserPoolTier,Mfa:MfaConfiguration,Proteccion:DeletionProtection}' --output json
# → Id eu-south-2_EVKzVxutg

# MFA opcional para todos, solo TOTP (sin SMS ni email). No se activa en ninguna cuenta.
aws cognito-idp set-user-pool-mfa-config --user-pool-id eu-south-2_EVKzVxutg --software-token-mfa-configuration Enabled=true --mfa-configuration OPTIONAL --profile finanzas --output json

# Comprobación (solo lectura).
aws cognito-idp describe-user-pool --user-pool-id eu-south-2_EVKzVxutg --profile finanzas
aws cognito-idp get-user-pool-mfa-config --user-pool-id eu-south-2_EVKzVxutg --profile finanzas --output json

# ---------------------------------------------------------------------------
# 4b. App Client finanzas-web (el del frontend)
# ---------------------------------------------------------------------------
# Público y sin secreto; solo SRP y refresh; no revela qué emails existen; revocación de
# tokens; access e ID de 60 min, refresh de 30 días; atributos mínimos; sin OAuth.
# Los App Clients no admiten etiquetas.
aws cognito-idp create-user-pool-client --user-pool-id eu-south-2_EVKzVxutg --client-name finanzas-web --no-generate-secret --explicit-auth-flows ALLOW_USER_SRP_AUTH ALLOW_REFRESH_TOKEN_AUTH --prevent-user-existence-errors ENABLED --enable-token-revocation --access-token-validity 60 --id-token-validity 60 --refresh-token-validity 30 --token-validity-units AccessToken=minutes,IdToken=minutes,RefreshToken=days --read-attributes email email_verified --write-attributes email --profile finanzas --output json
# → ClientId 36jurarn0e47hgdkc05t0igvbm

# Comprobación (solo lectura): sin secreto y solo SRP y refresh.
aws cognito-idp describe-user-pool-client --user-pool-id eu-south-2_EVKzVxutg --client-id 36jurarn0e47hgdkc05t0igvbm --profile finanzas --query 'UserPoolClient.{Nombre:ClientName,Id:ClientId,Secreto:ClientSecret,Flujos:ExplicitAuthFlows,OAuth:AllowedOAuthFlowsUserPoolClient}' --output json

# ---------------------------------------------------------------------------
# 4c. App Client finanzas-pruebas (tokens desde la CLI para la prueba E2E)
# ---------------------------------------------------------------------------
# Solo ADMIN_USER_PASSWORD_AUTH: exige credenciales IAM (cognito-idp:AdminInitiateAuth), así
# que el ID del cliente no basta. Sin secreto. Tokens de 15 min, refresh de 60 min (mínimo).
aws cognito-idp create-user-pool-client --user-pool-id eu-south-2_EVKzVxutg --client-name finanzas-pruebas --no-generate-secret --explicit-auth-flows ALLOW_ADMIN_USER_PASSWORD_AUTH ALLOW_REFRESH_TOKEN_AUTH --prevent-user-existence-errors ENABLED --enable-token-revocation --access-token-validity 15 --id-token-validity 15 --refresh-token-validity 60 --token-validity-units AccessToken=minutes,IdToken=minutes,RefreshToken=minutes --read-attributes email email_verified --write-attributes email --profile finanzas --query 'UserPoolClient.{Nombre:ClientName,Id:ClientId,Secreto:ClientSecret,Flujos:ExplicitAuthFlows,Access:AccessTokenValidity,Refresh:RefreshTokenValidity,Unidades:TokenValidityUnits}' --output json
# → ClientId 3a1c7839i5pnvgeejjh5qk07mk

# Comprobación (solo lectura): los dos clientes del pool.
aws cognito-idp list-user-pool-clients --user-pool-id eu-south-2_EVKzVxutg --profile finanzas --output json

# ---------------------------------------------------------------------------
# 4d. Authorizer JWT finanzas-cognito en finanzas-api
# ---------------------------------------------------------------------------
# Comprobación previa (solo lectura): sin authorizers y las 5 rutas con NONE.
aws apigatewayv2 get-authorizers --api-id z95mnpns7e --profile finanzas --output json
aws apigatewayv2 get-routes --api-id z95mnpns7e --profile finanzas --query 'Items[].{Ruta:RouteKey,Id:RouteId,Auth:AuthorizationType,Authorizer:AuthorizerId}' --output table
# Valida firma (JWKS del Issuer), emisor, cliente (aud o client_id) y caducidad, sin invocar
# la Lambda. Audiencia: los dos clientes del pool. Los authorizers no admiten etiquetas.
aws apigatewayv2 create-authorizer --api-id z95mnpns7e --name finanzas-cognito --authorizer-type JWT --identity-source '$request.header.Authorization' --jwt-configuration '{"Audience":["36jurarn0e47hgdkc05t0igvbm","3a1c7839i5pnvgeejjh5qk07mk"],"Issuer":"https://cognito-idp.eu-south-2.amazonaws.com/eu-south-2_EVKzVxutg"}' --profile finanzas --output json
# → AuthorizerId o3q6si

# ---------------------------------------------------------------------------
# 4e. El authorizer en las 5 rutas (en HTTP API se asigna ruta a ruta)
# ---------------------------------------------------------------------------
# Despliegue automático: desde aquí, sin token, 401. Hasta el paso 4g la Lambda vieja busca la
# cabecera x-usuario-prueba, así que la API queda cerrada para todos (falla cerrada).
aws apigatewayv2 update-route --api-id z95mnpns7e --route-id 0b0n91l --authorization-type JWT --authorizer-id o3q6si --profile finanzas --query '[RouteKey,AuthorizationType,AuthorizerId]' --output text
aws apigatewayv2 update-route --api-id z95mnpns7e --route-id 38ar11n --authorization-type JWT --authorizer-id o3q6si --profile finanzas --query '[RouteKey,AuthorizationType,AuthorizerId]' --output text
aws apigatewayv2 update-route --api-id z95mnpns7e --route-id 5qr9eks --authorization-type JWT --authorizer-id o3q6si --profile finanzas --query '[RouteKey,AuthorizationType,AuthorizerId]' --output text
aws apigatewayv2 update-route --api-id z95mnpns7e --route-id 5t1126k --authorization-type JWT --authorizer-id o3q6si --profile finanzas --query '[RouteKey,AuthorizationType,AuthorizerId]' --output text
aws apigatewayv2 update-route --api-id z95mnpns7e --route-id m9ehy47 --authorization-type JWT --authorizer-id o3q6si --profile finanzas --query '[RouteKey,AuthorizationType,AuthorizerId]' --output text

# Comprobación: las 5 rutas con JWT y o3q6si; sin token, solo con x-usuario-prueba o con un
# token inventado, 401 {"message":"Unauthorized"} de API Gateway.
aws apigatewayv2 get-routes --api-id z95mnpns7e --profile finanzas --query 'Items[].{Ruta:RouteKey,Auth:AuthorizationType,Authorizer:AuthorizerId}' --output table
curl -sS -i "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/transacciones?mes=2026-12"

# ---------------------------------------------------------------------------
# 4f. CORS: sale x-usuario-prueba, entra authorization
# ---------------------------------------------------------------------------
# update-api --cors-configuration SUSTITUYE la configuración entera: se reenvía todo.
aws apigatewayv2 get-api --api-id z95mnpns7e --profile finanzas --query 'CorsConfiguration' --output json
aws apigatewayv2 update-api --api-id z95mnpns7e --cors-configuration '{"AllowOrigins":["http://localhost:5173"],"AllowMethods":["GET","POST","PUT","DELETE"],"AllowHeaders":["authorization","content-type","idempotency-key","if-match"],"ExposeHeaders":["etag","location"],"MaxAge":300}' --profile finanzas --query CorsConfiguration --output json

# Comprobación: el preflight con authorization la permite; con x-usuario-prueba, 204 sin
# cabeceras CORS (el navegador la bloquea). Tarda unos segundos en propagarse: el primer
# intento aún devolvió la lista vieja.
curl -sS -i -X OPTIONS "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/transacciones" -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: GET" -H "Access-Control-Request-Headers: authorization"
curl -sS -i -X OPTIONS "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/v1/transacciones" -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: GET" -H "Access-Control-Request-Headers: x-usuario-prueba"

# ---------------------------------------------------------------------------
# 4g. Lambda con el código nuevo (después del authorizer: la API falla cerrada)
# ---------------------------------------------------------------------------
# Antes: CodeSha256 qU45vHS7h2JTP7vKLkOIO0UfR1cI+L9rRpY95jvh+94= (código de la etapa 2).
make empaquetar
# → sha256 (base64) 4jVP3SMox+dTEy3s2bh5TZfP/zaWSh2DL20Yb2LnBno=
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas --query '{Sha:CodeSha256,Estado:LastUpdateStatus}' --output json
# La actualización es asíncrona: esperar a Successful antes de probar.
aws lambda wait function-updated-v2 --function-name finanzas-transacciones-api --profile finanzas
aws lambda get-function --function-name finanzas-transacciones-api --profile finanzas --query 'Configuration.{Sha:CodeSha256,Estado:LastUpdateStatus}' --output json

# ---------------------------------------------------------------------------
# 4h. Usuarios (son datos, no infraestructura: no van al registro de recursos)
# ---------------------------------------------------------------------------
# Dos usuarios de prueba para la prueba E2E. example.com está reservado (RFC 2606).
# SUPPRESS: sin email. Sin --temporary-password: Cognito genera una que no se ve en ninguna
# parte. Sin email_verified: nadie puede pedir "he olvidado mi contraseña" para ellos.
# Quedan en FORCE_CHANGE_PASSWORD; el script E2E les pone una contraseña aleatoria cada vez.
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-a@example.com --user-attributes Name=email,Value=prueba-a@example.com --message-action SUPPRESS --profile finanzas --query 'User.{Sub:Attributes[?Name==`sub`]|[0].Value,Estado:UserStatus}' --output json
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username prueba-b@example.com --user-attributes Name=email,Value=prueba-b@example.com --message-action SUPPRESS --profile finanzas --query 'User.{Sub:Attributes[?Name==`sub`]|[0].Value,Estado:UserStatus}' --output json
# → Los sub NO son UUID v4 (versión 7 y, en uno, variante "f"): por eso compartido/identidad.py
#   solo exige forma de UUID.

# ---------------------------------------------------------------------------
# 5. Limpieza de datos ficticios de la etapa 2 (solo lectura: no había nada que borrar)
# ---------------------------------------------------------------------------
# Sin filtro: el guardián da un falso positivo con begins_with(...) entre comillas. La tabla es
# diminuta; se leen solo las claves. Resultado: SISTEMA/CONFIG y SISTEMA/MIGRACION#0001.
aws dynamodb scan --table-name finanzas-datos --projection-expression 'PK,SK' --profile finanzas --output text --query 'Items[].[PK.S,SK.S]'

# ---------------------------------------------------------------------------
# 6. Prueba de extremo a extremo (criterio de "terminado"): 41/41, dos veces
# ---------------------------------------------------------------------------
API_URL=https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com COGNITO_USER_POOL_ID=eu-south-2_EVKzVxutg COGNITO_CLIENTE_PRUEBAS_ID=3a1c7839i5pnvgeejjh5qk07mk scripts/probar-api-transacciones.sh
# Después: la tabla, otra vez solo con SISTEMA; los usuarios de prueba, CONFIRMED.
aws cognito-idp list-users --user-pool-id eu-south-2_EVKzVxutg --profile finanzas --query 'Users[].[Attributes[?Name==`email`]|[0].Value,UserStatus,Enabled]' --output text
# Ni tokens (todo JWT empieza por eyJ) ni emails en los logs de las pruebas. Los de acceso de
# la API llegan con minutos de retraso: comprobarlos más tarde.
DESDE="$(date -v-20M +%s)000"
aws logs filter-log-events --log-group-name /aws/lambda/finanzas-transacciones-api --start-time "$DESDE" --filter-pattern '"eyJ"' --profile finanzas --query 'length(events)' --output text
aws logs filter-log-events --log-group-name /aws/apigateway/finanzas-api --start-time "$DESDE" --filter-pattern '"eyJ"' --profile finanzas --query 'length(events)' --output text

# ---------------------------------------------------------------------------
# 7. Correcciones de la revisión de cierre (revisores de arquitectura y seguridad)
# ---------------------------------------------------------------------------
# a. Ningún cliente escribe el email: con email escribible, un token robado bastaba para
#    cambiarlo (el código de verificación va al email NUEVO) y quedarse la cuenta. Lista
#    explícita con locale: si se omite WriteAttributes, Cognito deja escribir todos.
#    update-user-pool-client SUSTITUYE la configuración: se reenvía todo, igual que estaba.
#    Comprobado con diff de describe-user-pool-client antes y después: solo cambia
#    WriteAttributes.
aws cognito-idp update-user-pool-client --user-pool-id eu-south-2_EVKzVxutg --client-id 36jurarn0e47hgdkc05t0igvbm --client-name finanzas-web --explicit-auth-flows ALLOW_USER_SRP_AUTH ALLOW_REFRESH_TOKEN_AUTH --prevent-user-existence-errors ENABLED --enable-token-revocation --access-token-validity 60 --id-token-validity 60 --refresh-token-validity 30 --token-validity-units AccessToken=minutes,IdToken=minutes,RefreshToken=days --auth-session-validity 3 --read-attributes email email_verified --write-attributes locale --profile finanzas --output text --query UserPoolClient.ClientName
aws cognito-idp update-user-pool-client --user-pool-id eu-south-2_EVKzVxutg --client-id 3a1c7839i5pnvgeejjh5qk07mk --client-name finanzas-pruebas --explicit-auth-flows ALLOW_ADMIN_USER_PASSWORD_AUTH ALLOW_REFRESH_TOKEN_AUTH --prevent-user-existence-errors ENABLED --enable-token-revocation --access-token-validity 15 --id-token-validity 15 --refresh-token-validity 60 --token-validity-units AccessToken=minutes,IdToken=minutes,RefreshToken=minutes --auth-session-validity 3 --read-attributes email email_verified --write-attributes locale --profile finanzas --output text --query UserPoolClient.ClientName

# b. Lambda con el aviso "Identidad rechazada" (motivo, sin el claim).
make empaquetar
# → sha256 (base64) aVX0jeW9e9Y+KA+kmXnPDhFpDyh4vtl0yh6lCPnLZ1o=
aws lambda update-function-code --function-name finanzas-transacciones-api --zip-file fileb://dist/transacciones.zip --profile finanzas --query CodeSha256 --output text
aws lambda wait function-updated-v2 --function-name finanzas-transacciones-api --profile finanzas
aws lambda get-function --function-name finanzas-transacciones-api --profile finanzas --query '[Configuration.CodeSha256,Configuration.LastUpdateStatus]' --output text

# c. E2E (45 comprobaciones: 401 de API Gateway en las 5 rutas; usuarios de prueba
#    desactivados entre ejecuciones): 45/45 dos veces. Usuarios de prueba con Enabled=False.
#    En los logs, un aviso motivo token-use por ejecución (tardan en llegar) y ningún eyJ.
aws logs filter-log-events --log-group-name /aws/lambda/finanzas-transacciones-api --start-time "$DESDE" --filter-pattern '"Identidad rechazada"' --profile finanzas --query 'events[].message' --output text
