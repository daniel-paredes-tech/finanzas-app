# 0038: Terraform por importación de la infraestructura existente

- **Estado:** aceptada (etapa 10)
- **Fecha:** 2026-12-23
- **Decidida por:** el usuario
- **Sustituye a:** ADR 0028 (sin Terraform)

## Contexto
El ADR 0028 descartó la etapa 10 para empezar a usar la app. Dos motivos la recuperan:
- **Portfolio y aprendizaje:** la infraestructura como código es lo que se espera de un cloud engineer.
- **La mudanza de cuenta (hacia 03/2027):** al agotarse los créditos, la app seguirá en una cuenta nueva. Hoy eso significa repetir a mano 19 archivos de `docs/comandos/`; con Terraform, un `terraform apply`.

La cuenta tiene **datos reales** (DynamoDB, Cognito, buckets), así que no se puede recrear nada: hay que adoptar lo que ya existe.

## Decisión
- **Importar, no recrear.** Se escriben bloques `import`, se genera un primer borrador con `terraform plan -generate-config-out`, se refactoriza a mano y el código se da por bueno cuando `terraform plan` dice **"No changes"**. Importar solo escribe el estado; no toca AWS.
- **Estado remoto** en S3 (`finanzas-terraform-estado-<sufijo>`: versionado, cifrado SSE-S3, acceso público bloqueado, solo TLS) con `use_lockfile = true`: bloqueo nativo de S3 (Terraform ≥ 1.10), sin tabla DynamoDB. El bucket se crea con la CLI porque guarda el estado del resto.
- **Estructura:** módulo raíz en `infra/terraform/`, un archivo por contexto y un módulo propio para el patrón que se repite (`modules/lambda`: rol, política en línea, grupo de logs, función e invocación asíncrona; los permisos de invocación van con su disparador y la alarma de Lambda es una sola, global). Las políticas pequeñas se construyen en Terraform (`jsonencode`) con la cuenta (`data.aws_caller_identity`), la región y **referencias** entre recursos, no con `file()` sobre los JSON de `infra/`: esos llevan el ID de cuenta y la región escritos a mano y la réplica o la cuenta nueva apuntarían a la cuenta vieja. Los JSON de `infra/` quedan como historia, igual que el registro. Excepción por tamaño: las 29 políticas de las Lambdas (60 KB, ya probadas) se generan mecánicamente desde los documentos reales como plantillas (`politicas/lambda/*.json.tftpl`) en las que la cuenta, la región, el pool de Cognito y los buckets son variables de `templatefile()`; reescribirlas a mano en HCL sería caro y arriesgado.
- **Un solo archivo de valores, local y fuera de Git:** ningún valor es secreto, pero los emails de los avisos de coste (presupuesto, acción de corte, anomalías) son datos personales. Van en `infra/terraform/avisos.auto.tfvars`, que crea el usuario (Git lo ignora, Claude no puede leerlo y Terraform lo carga solo); `avisos.auto.tfvars.example` documenta su forma. Las variables son `sensitive` (no salen en el plan, aunque el estado las guarda en claro: por eso es privado y cifrado). El resto usa los valores por defecto; la réplica los cambia con `-var` y su propio `-backend-config`.
- **Reparto con el CD:** Terraform gestiona la configuración de las Lambdas; el código lo sigue subiendo `scripts/empaquetar-lambda.sh` (el CD del ADR 0032 solo publica la web), con `ignore_changes` sobre el paquete; para crear una función nueva (la réplica) se usa un zip provisional de `archive_file`. Lo que cambian los scripts en caliente (`apagar-app.sh`, `encender-app.sh`, la acción de Budgets) también se ignora.
- **Protección de los datos, del lado de AWS:** `deletion_protection_enabled = local.proteger_datos` (desde el ADR 0039 sale del workspace) en tablas y User Pool, y `force_destroy = false` en los buckets (S3 no borra un bucket con objetos). No se usa `lifecycle { prevent_destroy }` porque no admite variables (Terraform lo evalúa antes) y la réplica tiene que poder destruirse; la protección de AWS además frena también los borrados desde la consola o la CLI. Nunca `apply` si el plan muestra `destroy` o `replace`.
- **Las suscripciones de email de SNS quedan fuera de Terraform:** llevan emails reales (no van a Git) y necesitan confirmación humana, que Terraform no gestiona bien. Se crean con la CLI o desde la app, como hasta ahora.
- **El parámetro SSM `/finanzas/alta/hash-codigo` también queda fuera:** deriva del código de invitación (un secreto) y lo crean y cambian `scripts/codigo-invitacion.sh` y `apagar-app.sh`; en Terraform habría que escribir su valor o ignorarlo siempre.
- **Ciclo Cognito ↔ triggers:** el pool necesita los ARNs de sus Lambdas y esas Lambdas el ID del pool. Se rompe con los ARNs de `lambda_config` construidos como texto (son predecibles por nombre; el ID del pool no).
- **Ciclo API ↔ CloudFront:** la API admite en su CORS el dominio de las distribuciones, cada distribución usa la política de cabeceras y su CSP necesita la URL de la API; los tres identificadores son aleatorios. Se rompe con la URL de la API literal en la CSP (`local.url_api`, `web.tf`); en una cuenta nueva se cambia tras el primer `apply`.
- **También fuera:** lo que no es del proyecto o lo crea AWS (el presupuesto `My Monthly Cost Budget`, el monitor de anomalías por defecto, que solo puede haber uno por cuenta y se referencia por ARN, y el bucket `tf-lab-website-15bc8625`) y la identidad humana `finanzas-admin`, con la que se ejecuta Terraform.
- **Los bloques `import` se borran tras cada `apply`:** en una cuenta nueva el recurso no existe y el import fallaría; sin el bloque, Terraform lo crea.
- **Etiquetas:** `GestionadoPor=cli` se mantiene durante la importación (para que el plan salga sin cambios) y pasa a `terraform` en un único `apply` de solo etiquetas (sub-bloque 10.6).
- **Inventario:** el código y `terraform state list`. `docs/registro-recursos.md` y `docs/comandos/` quedan como historia y lista de importación; `terraform plan -detailed-exitcode` vigila la deriva de configuración y `scripts/comprobar-deriva.sh` sigue vigilando la del código de las Lambdas, que Terraform ignora a propósito (son complementarios).
- **Réplica:** al final se levanta una copia temporal en otra región, se prueba de extremo a extremo y se destruye: es el ensayo de la mudanza.

## Alternativas descartadas
- **Escribir de cero solo para la cuenta nueva:** más sencillo, pero sin prueba de que el código reproduce lo que funciona hoy.
- **Terraform solo para lo nuevo:** dos formas de gestionar la misma cuenta (ya descartado en el ADR 0028).
- **Tabla DynamoDB para el bloqueo:** era lo clásico; con `use_lockfile` sobra un recurso.
- **Terraform despliega también el código:** acoplaría cada cambio de código a un `apply` y duplicaría el CD.

## Consecuencias
- 342 recursos importados en 7 rondas (10.1 a 10.5); al terminar, `terraform plan -detailed-exitcode` de toda la cuenta da 0 y lo único etiquetado `Proyecto=finanzas-app` fuera del estado es el bucket del estado y el parámetro SSM.
- El hook guardián y los permisos deben admitir `terraform` (lo ajusta el usuario); `/registrar-recurso` se retira al cerrar la importación (10.6): el inventario es el código.
- Se reabre el riesgo aceptado del ADR 0028 (permisos por atributo, `dynamodb:Attributes`): con los roles en código es más fácil valorarlo, pero queda fuera de esta etapa.
- Pendiente: un job de CI con `terraform plan` en cada PR (rol OIDC de solo lectura).
