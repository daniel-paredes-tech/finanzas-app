#!/usr/bin/env bash
# Mantenimiento 08: arreglos de la revisión de seguridad (ADR 0041 y 0042). Historia, no se
# ejecuta entero. Sin secretos: las contraseñas de prueba solo vivieron en variables.

# 1. Pool temporal de Cognito (26/12/2026), creado y borrado con la CLI como excepción al ADR 0038:
#    comprobó que, sin permiso de escribir `email`, el alta con ese atributo se rechaza, el alta
#    sin él guarda el email, y un token no puede cambiarlo. Ya no existe.
aws cognito-idp create-user-pool --profile finanzas --pool-name finanzas-prueba-m08   # y el resto de la prueba
aws cognito-idp delete-user-pool --profile finanzas --user-pool-id "<POOL_TEMPORAL>"

# 2. Despliegue de las 29 Lambdas (26/12/2026). Antes, copia del código anterior en
#    dist/copia-antes-m08/ (un zip por contexto y sus hashes) y el trazador probado con la capa real.
for c in transacciones informes plantillas importacion presupuestos recurrentes tickets resumen_ia portabilidad plataforma; do
  scripts/empaquetar-lambda.sh "$c"
done
# Por cada pareja función:zip de scripts/comprobar-deriva.sh:
aws lambda update-function-code --profile finanzas --function-name "<F>" --zip-file "fileb://dist/<ZIP>.zip"
aws lambda wait function-updated-v2 --profile finanzas --function-name "<F>"
scripts/comprobar-deriva.sh   # 29 de 29
# Volver atrás una función: el mismo update-function-code con el zip de dist/copia-antes-m08/

# 3. E2E con dos cuentas de prueba, creadas y borradas para la ocasión
aws cognito-idp admin-create-user --profile finanzas --user-pool-id eu-south-2_EVKzVxutg --username prueba-a@example.com \
  --user-attributes Name=email,Value=prueba-a@example.com Name=email_verified,Value=true \
  --message-action SUPPRESS   # y lo mismo con prueba-b
scripts/probar-importacion.sh
scripts/borrar-usuario.sh "<SUB>" --confirmar   # las dos, lo ejecutó el usuario

# 4. El permiso del cliente (27/12/2026), al final: con la v2.3.1 ya en producción y tras comprobar
#    en su JS que el alta no envía atributos. Al revés, la web antigua no podría registrar a nadie.
terraform -chdir=infra/terraform plan -out=m08.plan    # 1 cambio: finanzas-web pierde `email`
terraform -chdir=infra/terraform apply m08.plan
terraform -chdir=infra/terraform plan -detailed-exitcode   # 0
