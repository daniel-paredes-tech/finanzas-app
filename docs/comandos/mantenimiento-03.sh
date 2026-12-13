#!/usr/bin/env bash
# Mantenimiento 03: registro con código de invitación (ADR 0030). Rama mantenimiento/03-registro-con-codigo.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin secretos ni emails: el código de invitación NUNCA se escribe aquí (lo genera y lo muestra
# una sola vez scripts/codigo-invitacion.sh). <TEMPORAL> es una carpeta de trabajo.

# ---------------------------------------------------------------------------
# 1-2 Roles (sin X-Ray: los handlers no usan Tracer), políticas y logs, 13/12/2026
# Las etiquetas escritas en el comando: en zsh una variable no se parte en palabras.
# ---------------------------------------------------------------------------
aws iam create-role --role-name finanzas-pre-registro --assume-role-policy-document file://infra/politicas/finanzas-pre-registro/confianza.json --description "Trigger de Cognito del alta, ADR 0030" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=mant-03 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-pre-registro --policy-name finanzas-pre-registro --policy-document file://infra/politicas/finanzas-pre-registro/permisos.json --profile finanzas
aws iam create-role --role-name finanzas-tras-confirmar --assume-role-policy-document file://infra/politicas/finanzas-tras-confirmar/confianza.json --description "Trigger de Cognito del alta, ADR 0030" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=mant-03 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas
aws iam put-role-policy --role-name finanzas-tras-confirmar --policy-name finanzas-tras-confirmar --policy-document file://infra/politicas/finanzas-tras-confirmar/permisos.json --profile finanzas
aws logs create-log-group --log-group-name /aws/lambda/finanzas-pre-registro --tags Proyecto=finanzas-app,Etapa=mant-03,Contexto=plataforma,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-pre-registro --retention-in-days 7 --profile finanzas
aws logs create-log-group --log-group-name /aws/lambda/finanzas-tras-confirmar --tags Proyecto=finanzas-app,Etapa=mant-03,Contexto=plataforma,GestionadoPor=cli --profile finanzas
aws logs put-retention-policy --log-group-name /aws/lambda/finanzas-tras-confirmar --retention-in-days 7 --profile finanzas

# ---------------------------------------------------------------------------
# 3-4 Lambdas (dist/plataforma.zip, 2jGr+qnM/nuDVYJ57kt7seFjlI2cBKdtPURKaNonw68=) y permisos
# env-pre.json: ID_USER_POOL, PARAMETRO_HASH_CODIGO=/finanzas/alta/hash-codigo, MAX_PERSONAS=8,
#   POWERTOOLS_METRICS_NAMESPACE=finanzas, POWERTOOLS_LOG_LEVEL=INFO
# env-tras.json: ID_USER_POOL, TEMA_AVISOS=arn:aws:sns:eu-south-2:211107604348:finanzas-avisos, y las de Powertools
# Timeout 5 s: Cognito espera como mucho 5 s a un trigger.
# ---------------------------------------------------------------------------
scripts/empaquetar-lambda.sh plataforma
aws lambda create-function --function-name finanzas-pre-registro --runtime python3.13 --architectures arm64 --handler plataforma.alta.entrada.pre_registro.handler --role arn:aws:iam::211107604348:role/finanzas-pre-registro --zip-file fileb://dist/plataforma.zip --timeout 5 --memory-size 256 --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --environment file://<TEMPORAL>/env-pre.json --logging-config LogFormat=Text,LogGroup=/aws/lambda/finanzas-pre-registro --tags Proyecto=finanzas-app,Etapa=mant-03,Contexto=plataforma,GestionadoPor=cli --profile finanzas
aws lambda create-function --function-name finanzas-tras-confirmar --runtime python3.13 --architectures arm64 --handler plataforma.alta.entrada.tras_confirmar.handler --role arn:aws:iam::211107604348:role/finanzas-tras-confirmar --zip-file fileb://dist/plataforma.zip --timeout 5 --memory-size 256 --layers arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44 --environment file://<TEMPORAL>/env-tras.json --logging-config LogFormat=Text,LogGroup=/aws/lambda/finanzas-tras-confirmar --tags Proyecto=finanzas-app,Etapa=mant-03,Contexto=plataforma,GestionadoPor=cli --profile finanzas
aws lambda add-permission --function-name finanzas-pre-registro --statement-id cognito-finanzas-usuarios --action lambda:InvokeFunction --principal cognito-idp.amazonaws.com --source-arn arn:aws:cognito-idp:eu-south-2:211107604348:userpool/eu-south-2_EVKzVxutg --source-account 211107604348 --profile finanzas
aws lambda add-permission --function-name finanzas-tras-confirmar --statement-id cognito-finanzas-usuarios --action lambda:InvokeFunction --principal cognito-idp.amazonaws.com --source-arn arn:aws:cognito-idp:eu-south-2:211107604348:userpool/eu-south-2_EVKzVxutg --source-account 211107604348 --profile finanzas
# Prueba sin código configurado → RegistroRechazado "El registro no está disponible" (bien).
aws lambda invoke --function-name finanzas-pre-registro --payload fileb://contratos/cognito/pre-registro.json --profile finanzas <TEMPORAL>/salida.json

# ---------------------------------------------------------------------------
# 5-6 User Pool y cliente web. update-user-pool y update-user-pool-client SUSTITUYEN toda la
# configuración: los JSON de infra/cognito/ salen de describe-user-pool(-client), con solo lo
# nuevo cambiado (triggers, AllowAdminCreateUserOnly=false, email de verificación en español;
# email escribible). Comprobado después: etiquetas, protección, MFA TOTP y tokens intactos.
# ---------------------------------------------------------------------------
aws cognito-idp update-user-pool --cli-input-json file://infra/cognito/user-pool.json --profile finanzas
aws cognito-idp update-user-pool-client --cli-input-json file://infra/cognito/cliente-web.json --profile finanzas

# ---------------------------------------------------------------------------
# 7 Corte de Budgets: 22 roles (los dos nuevos)
#   jq '{IamActionDefinition:{PolicyArn:"arn:aws:iam::211107604348:policy/finanzas-cortar-app",Roles:[.Statement[0].Resource[] | split("/")[-1]]}}' infra/politicas/finanzas-budgets-accion/permisos.json > <TEMPORAL>/definicion-accion.json
# ---------------------------------------------------------------------------
aws iam put-role-policy --role-name finanzas-budgets-accion --policy-name finanzas-budgets-accion --policy-document file://infra/politicas/finanzas-budgets-accion/permisos.json --profile finanzas
aws budgets update-budget-action --account-id 211107604348 --budget-name finanzas-presupuesto-mensual --action-id 8ef11919-e472-45cf-b308-6960641734da --definition file://<TEMPORAL>/definicion-accion.json --profile finanzas

# ---------------------------------------------------------------------------
# 8-9 Publicador (mismo zip, ahora con plataforma/alta) y web con la pantalla de registro
# ---------------------------------------------------------------------------
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
scripts/deploy-frontend.sh   # invalidación I1AKH6XC3HFIXM8KIUFG6U5NS0

# ---------------------------------------------------------------------------
# 10 Código de invitación (lo ejecuta el usuario: el código solo sale en su pantalla)
# ---------------------------------------------------------------------------
scripts/codigo-invitacion.sh

# ---------------------------------------------------------------------------
# 11 Prueba de extremo a extremo, 13/12/2026
# - Alta real de una persona invitada (con su consentimiento): admitida, cuenta CONFIRMED,
#   suscripción creada con el filtro de su sub; logs sin email, sub ni código.
# - Tope: MAX_PERSONAS=2 un momento (había 2 cuentas) → la web dijo "no quedan plazas",
#   log SIN_PLAZAS y ninguna cuenta nueva. Vuelto a 8.
#   (update-function-configuration sustituye TODAS las variables: se parte de las actuales.)
# ---------------------------------------------------------------------------
aws lambda get-function-configuration --function-name finanzas-pre-registro --profile finanzas --query Environment --output json   # | jq '.Variables.MAX_PERSONAS = "2"' > <TEMPORAL>/env.json
aws lambda update-function-configuration --function-name finanzas-pre-registro --environment file://<TEMPORAL>/env.json --profile finanzas

# ---------------------------------------------------------------------------
# 12 Correcciones de la revisión (13/12/2026): código y web, y la alarma de errores de Lambda
# ---------------------------------------------------------------------------
scripts/empaquetar-lambda.sh plataforma   # → ZTpLcy7U/53KgmZDp228TNz3B52+X2PukiDPeeFf/SM=
aws lambda update-function-code --function-name finanzas-pre-registro --zip-file fileb://dist/plataforma.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-tras-confirmar --zip-file fileb://dist/plataforma.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
scripts/deploy-frontend.sh
# put-metric-alarm sustituye la alarma entera: el JSON conserva su acción (finanzas-alarmas).
# 3 métricas de alarma → la cuenta pasa de 10 a 12 (~0,20 $/mes, aceptado por el usuario).
aws cloudwatch put-metric-alarm --cli-input-json file://infra/cloudwatch/alarma-lambda-errores.json --profile finanzas
