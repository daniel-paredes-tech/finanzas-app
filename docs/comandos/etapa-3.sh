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
