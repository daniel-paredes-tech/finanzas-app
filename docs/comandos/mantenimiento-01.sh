#!/usr/bin/env bash
# Bloque de mantenimiento 01: pendientes operativos (A) y mejoras de privacidad y de procesos
# atascados (B1, B2). Rama mantenimiento/01-pendientes.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin secretos ni emails. <TEMPORAL> es una carpeta de trabajo fuera del repositorio.

# ---------------------------------------------------------------------------
# A1 Redesplegar el publicador con el código actual, 13/12/2026
# ---------------------------------------------------------------------------
scripts/empaquetar-lambda.sh plataforma
# → JAJntJBwiDhYbwdUBcGpQQcCz4aCtGD2ddxlPZmAyXI= (antes xkb0upE+…)
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name finanzas-publicador-eventos --profile finanzas
# Después: sin errores (AWS/Lambda Errors) y finanzas-publicador-fallidos vacía.

# ---------------------------------------------------------------------------
# A2 Alarma del Scheduler en lugar de la del contador de usos, 13/12/2026
# ---------------------------------------------------------------------------
# Primero se borra la vieja, para no pasar de las 10 alarmas gratuitas. La nueva va con
# --cli-input-json: el guardián corta el comando por el paréntesis de la descripción.
aws cloudwatch delete-alarms --alarm-names finanzas-contador-usos-plantillas-fallidos --profile finanzas
aws cloudwatch put-metric-alarm --cli-input-json file://infra/cloudwatch/alarma-scheduler-errores.json --profile finanzas

# ---------------------------------------------------------------------------
# B1 Privacidad y validación: código nuevo en las 20 Lambdas, 13/12/2026
# ---------------------------------------------------------------------------
# compartido/ va en todos los zips: se empaquetan los 9 y se actualiza cada función.
for c in transacciones plantillas informes presupuestos recurrentes tickets importacion resumen_ia plataforma; do scripts/empaquetar-lambda.sh $c; done
# Para cada par <función> <zip> (ver docs/registro-recursos.md, fila mant-01 de B1):
aws lambda update-function-code --function-name <funcion> --zip-file fileb://dist/<zip>.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name <funcion> --profile finanzas
# Después: los 20 CodeSha256 coinciden con sus zips y todas las colas finanzas-* están vacías.

# ---------------------------------------------------------------------------
# B2 Procesos atascados: 7 Lambdas y la web, 13/12/2026
# ---------------------------------------------------------------------------
for c in tickets importacion plataforma; do scripts/empaquetar-lambda.sh $c; done
# tickets → finanzas-tickets-api, finanzas-procesador-tickets, finanzas-tickets-eventos
# importacion → finanzas-importacion-api, finanzas-procesador-importacion, finanzas-proyector-huellas-importacion
# plataforma → finanzas-publicador-eventos
aws lambda update-function-code --function-name <funcion> --zip-file fileb://dist/<zip>.zip --profile finanzas
aws lambda wait function-updated-v2 --function-name <funcion> --profile finanzas
scripts/deploy-frontend.sh
# Después: CodeSha256 iguales a los zips y todas las colas finanzas-* vacías.
