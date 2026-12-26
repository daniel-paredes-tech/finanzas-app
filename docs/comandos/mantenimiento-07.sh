#!/usr/bin/env bash
# Mantenimiento 07: barreras sobre Terraform (ADR 0040). Historia, no se ejecuta entero.
# No crea ni cambia recursos: ningún `terraform apply`.

# Barreras sin credenciales (lo mismo que la CI)
make terraform

# El código sigue describiendo lo que hay en la cuenta (debe salir con 0)
terraform -chdir=infra/terraform plan -detailed-exitcode

# Prueba real de los interruptores (pide confirmación; la app queda caída un momento)
scripts/apagar-app.sh
scripts/encender-app.sh
aws scheduler get-schedule --name finanzas-ejecutor-recurrentes --group-name finanzas-app --profile finanzas --query '[State,ScheduleExpression]'
aws scheduler get-schedule --name finanzas-generador-resumen-ia --group-name finanzas-app --profile finanzas --query '[State,ScheduleExpression]'
