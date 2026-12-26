# 0040: Las barreras de arquitectura leen Terraform, no los JSON de la época de la CLI

- **Estado:** aceptada (mantenimiento 07)
- **Fecha:** 2026-12-26
- **Decidida por:** el usuario
- **Relacionada con:** ADR 0035 (fitness functions), 0038 (Terraform por importación) y 0039 (entornos)

## Contexto
Desde la etapa 10 la infraestructura se cambia solo en `infra/terraform/`, pero las fitness functions de permisos, CORS, throttling y CSP seguían leyendo los JSON congelados de `infra/`. Un permiso con `*` o un CORS sin `If-Match` habrían pasado en verde, y la CI no ejecutaba nada de Terraform. Por el mismo motivo, `apagar-app.sh` y `encender-app.sh` enviaban la programación guardada en `infra/scheduler/`, que podía deshacer un cambio de Terraform.

## Decisión
- **Las políticas de las Lambdas (FF-14, FF-17 y FF-27) siguen en Python**, sobre las plantillas `politicas/lambda/*.json.tftpl` con valores de ejemplo (`politicas_de_lambda()`): son JSON y los comprobadores ya existían.
- **Lo que está en HCL (FF-15, FF-16, FF-22, FF-23 y FF-25) pasa a `terraform test`** en `infra/terraform/tests/`, con `mock_provider`: evalúa el código real sin credenciales y sin crear nada. El contrato OpenAPI se lee desde un módulo de apoyo (`tests/contrato`).
- **Barreras nuevas:** los nombres de los buckets de producción no cambian, la cuenta nueva no los reutiliza, cada plantilla de política corresponde a una Lambda e `infra/apigateway/cors.json` (lo envía `cors-desarrollo.sh`) coincide con `api.tf`.
- **`make terraform`** ejecuta también los tests, con su propia `TF_DATA_DIR` para no depender del estado remoto, y la CI tiene un trabajo `terraform`.
- **Los interruptores cambian solo el estado:** `scripts/programaciones.sh` lee la programación real y la devuelve igual salvo `State`.

## Alternativas descartadas
- **`terraform show -json` de un plan real:** necesita credenciales en la CI y muestra en claro los emails de los avisos.
- **`python-hcl2`:** lee el texto pero no evalúa referencias, `for_each` ni `jsonencode`; además, una dependencia más.
- **Mantener los JSON sincronizados a mano:** es justo lo que había fallado.

## Consecuencias
- Las barreras prueban el código, no la cuenta: la deriva la siguen viendo `terraform plan` y `scripts/comprobar-deriva.sh`.
- Los valores simulados son inventados: una regla que dependa de un ARN real no se puede comprobar así.
- Si una plantilla usa una variable nueva, hay que añadirla a `VARIABLES_DE_PLANTILLA`; si un recurso nuevo valida un ARN, a los `mock_resource`.
- Siguen leyendo JSON congelados `test_ci_politicas_github.py` y parte de `test_portabilidad.py` (anotado en "Pendiente").
