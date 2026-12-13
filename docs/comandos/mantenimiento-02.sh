#!/usr/bin/env bash
# Mantenimiento 02: cierre del proyecto (sin etapa 10, ADR 0028). Rama mantenimiento/02-cierre.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin secretos ni emails.

# ---------------------------------------------------------------------------
# B3 Reconciliación de informes, 13/12/2026 (solo simulación: informes estaba al día)
# ---------------------------------------------------------------------------
scripts/reconciliar-informes.sh
# → Personas 1 · Transacciones 3 · nada sobra ni falta. No hizo falta --aplicar.

# ---------------------------------------------------------------------------
# B4 Etiquetas en los recurrentes: despliegue, 13/12/2026
# Las tres Lambdas seguidas: el publicador lee los REC# v2 con el traductor de recurrentes.
# ---------------------------------------------------------------------------
scripts/empaquetar-lambda.sh recurrentes   # → 9t5PETCOlEK1UWBcTQBy33IAjiuOKTGvGWwNX1gFPeA=
scripts/empaquetar-lambda.sh plataforma    # → B3PUn6LMUP1jeedsKVIXAw8ahUQ9jB12KFvqNTLZAWk=
aws lambda update-function-code --function-name finanzas-publicador-eventos --zip-file fileb://dist/plataforma.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-recurrentes-api --zip-file fileb://dist/recurrentes.zip --profile finanzas
aws lambda update-function-code --function-name finanzas-ejecutor-recurrentes --zip-file fileb://dist/recurrentes.zip --profile finanzas
scripts/deploy-frontend.sh   # invalidación ID5DZR8U1YQPLLGK4BQC3RDEHS
# Tras la revisión de arquitectura (B3: la relectura compara las etiquetas), otra vez:
scripts/deploy-frontend.sh   # invalidación I89S00117E5MEAVEN3QN61K93N

# ---------------------------------------------------------------------------
# C1 Copias continuas (PITR) de finanzas-datos, 35 días, 13/12/2026
# Restaurar crea una tabla NUEVA (restore-table-to-point-in-time); la original no se toca.
# ---------------------------------------------------------------------------
aws dynamodb update-continuous-backups --table-name finanzas-datos --point-in-time-recovery-specification PointInTimeRecoveryEnabled=true,RecoveryPeriodInDays=35 --profile finanzas

# ---------------------------------------------------------------------------
# C3 Sin localhost en el CORS (API y buckets de importaciones y tickets), 13/12/2026
# Para volver a desarrollar en local: scripts/cors-desarrollo.sh activar
# ---------------------------------------------------------------------------
scripts/cors-desarrollo.sh desactivar

# ---------------------------------------------------------------------------
# C4 Más concurrencia de Lambda: NO se pide por ahora (decisión del usuario: pocas personas
# al principio). Si hiciera falta: Service Quotas, L-B99A9384.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# C5 Factura: los 401 del 07/12/2026 (una consulta a Cost Explorer, 0,01 $)
# ---------------------------------------------------------------------------
aws ce get-cost-and-usage --cli-input-json file://<TEMPORAL>/ce.json --region us-east-1 --profile finanzas
# → API Gateway, diciembre hasta el 13: 2.450 peticiones HTTP, 0 $ (capa gratuita de 1 millón al mes).

# ---------------------------------------------------------------------------
# C2 Borrar las cuentas de prueba, 13/12/2026 (antes de empezar a usar la app)
# ---------------------------------------------------------------------------
scripts/borrar-usuario.sh ed90d764-60e1-7008-fc98-b7241cf6fbf7 --confirmar
scripts/borrar-usuario.sh 7d907754-d0c1-70df-8e10-74d30a4b8f93 --confirmar
scripts/borrar-usuario.sh ed9087e4-b051-705a-cf8a-c2a37a7a4675 --confirmar
# → 21 ítems, 1 foto, 2 suscripciones y 3 cuentas. Después: 0 usuarios y 0 ítems USER#.
