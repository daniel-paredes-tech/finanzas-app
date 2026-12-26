# 0039: Réplica temporal con un workspace de Terraform en la misma cuenta

- **Estado:** aceptada (etapa 10, sub-bloque 10.7)
- **Fecha:** 2026-12-25
- **Decidida por:** el usuario
- **Relacionada con:** ADR 0038 (Terraform por importación)

## Contexto
La importación (ADR 0038) demuestra que el código **describe** lo que existe (`plan` sin cambios), pero no que sepa **crearlo** desde cero: importar no ejecuta ni una creación. La mudanza a una cuenta nueva (hacia 03/2027) sí lo exige. Para ensayarla sin riesgo, el 10.7 levanta una copia completa en otra región, la prueba de extremo a extremo y la destruye. Solo hay una cuenta, así que la réplica convive con producción: los nombres de IAM, S3 y CloudFront son globales, y algunos recursos existen una sola vez por cuenta.

## Decisión
- **Workspace `replica`**: mismo código y mismo bucket de estado, con otro estado (`env:/replica/...`). Todo lo que distingue a los entornos sale de `terraform.workspace` en `infra/terraform/entorno.tf`, no de variables (`-var`): la configuración de la réplica no se puede aplicar por error al estado de producción, y un workspace desconocido falla en el plan. Desaparecen `var.region` y `var.proteger_datos`.
- **`eu-west-1`** para la réplica: tiene la capa de Powertools 44 y el perfil europeo de Bedrock (comprobados antes, ADR 0003).
- **Prefijo solo en los nombres globales** (`local.prefijo_global`: `finanzas` o `finanzas-replica`): roles de las Lambdas (variable `nombre_rol` del módulo) y del Scheduler, buckets, OAC y política de cabeceras. Los nombres regionales (Lambda, DynamoDB, SQS, SNS, API, Cognito, EventBridge, logs) son iguales en las dos regiones y no chocan; así las 29 plantillas de políticas y el código no cambian.
- **Recursos de cuenta solo en producción** (`count = local.recursos_de_cuenta`): bloqueo público de S3, OIDC y roles de GitHub, presupuesto y su acción de corte, anomalías y Access Analyzer. Sus direcciones pasaron a `[0]` con bloques `moved` (`movidos.tf`), aplicados en producción sin tocar AWS.
- **La URL de la API en la CSP** sale de un `data "aws_apigatewayv2_apis"` por nombre, no de un literal: el ciclo API ↔ CloudFront sigue roto, y un entorno nuevo la incorpora en el segundo `apply` sin editar código.

## Alternativas descartadas
- **Variables (`-var region=...`) o un `.tfvars` por entorno:** un `apply` con las variables equivocadas sobre el estado equivocado reescribiría producción.
- **Prefijar todos los nombres:** 49 nombres en las plantillas y cambios en producción sin ganar nada (los regionales no chocan).
- **Otro directorio raíz o una copia del código:** dos códigos que se separan con el tiempo; la réplica dejaría de probar el código real.
- **Saltarse la réplica y probar en la cuenta nueva:** el primer intento sería el de verdad, con datos reales esperando.

## Consecuencias
- La réplica (328 recursos) se creó, se probó (`probar-api-transacciones.sh`, `probar-presupuestos.sh`, `probar-recurrentes.sh`, deriva de código 29 de 29) y se destruyó el 25/12/2026.
- Hallazgos que solo salen al crear, ya corregidos o anotados para la mudanza:
  1. `CreateUserPool` exige un `sms_message` de 6 caracteres o más en la plantilla de invitación (el proveedor manda `""`): ahora está en `cognito.tf` (un cambio en producción).
  2. `deploy-frontend.sh` solo acepta buckets `finanzas-web-*`: la réplica se publicó con un script aparte; en la cuenta nueva el nombre será el normal.
  3. `probar-api-transacciones.sh` tenía fijo el origen web de producción: ahora lo toma de `WEB_ORIGEN`.
  4. El parámetro SSM del código de invitación está fuera de Terraform: en la cuenta nueva hay que crearlo con `scripts/codigo-invitacion.sh` antes de abrir el registro.
- Orden de la mudanza comprobado: `apply` (con el segundo `apply` para la CSP), código (`empaquetar-lambda.sh` y `update-function-code`), web, parámetro SSM, suscripciones de email, prueba de extremo a extremo.
- Siempre hay que mirar el workspace activo (`terraform workspace show`) antes de un `plan` o un `apply`.
- **Nota (26/12/2026, mantenimiento 07):** los sufijos de los buckets también salen de `entorno.tf`. La cuenta nueva usa el workspace `cuenta-nueva`, con sufijos propios, porque los nombres de S3 son únicos en todo el mundo y los actuales siguen ocupados mientras exista esta cuenta.
