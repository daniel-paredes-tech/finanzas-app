# Estado del proyecto

- **Etapa actual:** 2, Transacciones (API, sin login aún) (**sin empezar**)
- **Última etapa cerrada:** 1, Datos y versionado (2026-12-03, rama `etapa/01-datos`; pendiente de PR)
- **Región:** `eu-south-2` (ADR 0003) · **Perfil de CLI:** `finanzas` con `aws login` (ADR 0004)

## Etapa 0: qué quedó hecho
- Herramientas: awscli 2.42, terraform 1.17, Python 3.13, jq, git, node, gh.
- Identidad: root con MFA y sin claves; usuario `finanzas-admin` con MFA, `AdministratorAccess` y Deny explícito `finanzas-denegar-pago`; CLI con credenciales temporales. Se borraron restos anteriores al proyecto: el usuario `Admin` (con una clave de acceso activa sin usar), el grupo `Administrators` y el MFA huérfano `miIphone`.
- Coste: presupuesto `finanzas-presupuesto-mensual` ($3, gasto bruto sin créditos) con avisos a $1 y $3 (reales) y $3 (previsto).
- Harness verificado: el guardián bloqueó 8 intentos y dejó pasar el válido; el hook de calidad rechazó `boto3` en `dominio/` y los imports entre contextos.
- Repositorio: esqueleto con `make instalar | lint | test | test-unit | contratos`, en GitHub (privado).
- ADRs: 0001 (hexagonal + eventos), 0003 (región), 0004 (acceso a la CLI); 0005 abierto.
- Revisores: seguridad sin bloqueantes; arquitectura con un bloqueante (la contradicción de la propiedad de `TX#`), resuelto documentándolo y abriendo el ADR 0005.

## Etapa 1: qué quedó hecho
- **AWS** (registrados en `docs/registro-recursos.md`, comandos en `docs/comandos/etapa-1.sh`):
  - `finanzas-datos`: PK/SK, GSI1 disperso con proyección `ALL`, bajo demanda, stream `NEW_AND_OLD_IMAGES`, TTL `expiraEn`, protección contra borrado, sin PITR.
  - `finanzas-idempotencia`: clave `id`, TTL `expiration`, protección contra borrado.
  - Sin roles IAM: el migrador corre en local con `finanzas-admin`.
- **`compartido/`:** `Dinero` (céntimos enteros, `Decimal` para el texto, sin mezclar monedas), IDs (UUID v4 canónico e `id_por_hash` sobre una lista JSON) y `CadenaDeUpcasters`.
- **Migraciones:** motor hexagonal (caso de uso con puerto, adaptador DynamoDB con lectura fuerte y registro condicional, `descubrir` con `importlib`), migración `0001` (`SISTEMA`/`CONFIG`) y `scripts/migrar.sh [--simular]`.
- **Herramientas:** reglas de capas en ruff (TID251 y TID252), versiones fijadas con `==`, pytest con `importlib`, `PERMITIR_SIN_TESTS` por carpeta (solo queda `tests/contratos`).
- **Tests:** 123 (107 unitarios, 16 de integración con moto).
- **Criterio de "terminado":** en AWS real, `migrar.sh` dos veces → `Aplicada 0001` y luego `Nada que aplicar`; en la tabla, exactamente `CONFIG` + `MIGRACION#0001` con una sola `aplicadaEn`. TTL `ENABLED` comprobado por el usuario.
- **ADRs:** 0006 (versionado de datos), 0007 (diseño de las tablas); 0001 actualizado (reglas de ruff). CLAUDE.md 3.5: el ID de importación es el SHA-256 de una lista JSON.
- **Revisores:** arquitectura sin bloqueantes; seguridad con un bloqueante (`migrar.sh` no fijaba la región que usa boto3: boto3 no lee `AWS_REGION` fuera de Lambda), corregido con test y verificado por el propio revisor.
- **Práctica del usuario:** comando `describe-time-to-live` (tras un `NoRegion` por olvidar `--profile finanzas`). El test de `Dinero` para `"0,1"` lo escribió Claude a petición del usuario.

## Lo aprendido
- Root solo para el arranque. Los humanos usan IAM con MFA y credenciales temporales (`aws login`). Un `Deny` explícito gana a cualquier `Allow`.
- Budgets avisa pero no limita. Con créditos hay que medir el gasto **bruto** (`IncludeCredit=false`) o la alerta no salta nunca.
- Región: servicios y modelos cambian por región. Los perfiles de inferencia `eu.` mantienen la inferencia en la UE, aunque no siempre en España.
- Un hook que falla cerrado bloquea de más (falsos positivos) antes que de menos.
- Git: área de preparación, commits pequeños por tema, Conventional Commits, remoto `origin` por SSH, `push -u`, `git status -u`, el bit de ejecución (`100755`).
- (Etapa 1) La sesión de `aws login` caduca: `LoginRefreshRequired` en boto3 o `Your session has expired` en la CLI. Si al renovarla el navegador da un **400 "outdated link"**, es que se ha abierto un enlace o una sesión de un intento anterior: cada `aws login --profile finanzas` crea un enlace nuevo, de un solo uso, y hay que completar **ese** (el que abre la propia CLI), entrando como `finanzas-admin` (nunca root). Fue la causa real el 2026-12-02. Si aun así falla: `--remote` y la URL completa en una ventana privada.
- (Etapa 1) Un comando `aws` sin `--profile finanzas` usa el perfil `default`, que no tiene región ni credenciales: `NoRegion`. Los comandos lanzados con `!` no pasan por el guardián.
- (Etapa 1) La CLI muestra los números de DynamoDB como texto (`"N": "1"`) y boto3 los devuelve como `Decimal`: los upcasters aceptan `Decimal` entero.
- (Etapa 1) **La CLI y boto3 no eligen la región igual:** la CLI lee `AWS_REGION`; boto3 (fuera de Lambda) lee `AWS_DEFAULT_REGION` y después el perfil. En scripts, pasar `region_name` a `boto3.Session` de forma explícita y mostrar lo que usa esa sesión, no lo que dice la CLI.
- (Etapa 1) DynamoDB: tabla única con PK/SK genéricas; GSI disperso; `ConsistentRead` para leer lo recién escrito (doble coste, solo tabla base); el TTL va en una llamada aparte, usa segundos desde epoch y sus borrados también salen por el stream; `attribute_not_exists(PK)` para escribir una sola vez; IAM (`LeadingKeys`) solo restringe la PK, no los prefijos de la SK.
- (Etapa 1) Versionado: `schemaVersion` (forma) no es `version` (ediciones). Upcaster si se arregla al leer; migración si afecta a claves o índices. Registrar la migración **después** de ejecutarla obliga a que sea idempotente.
- (Etapa 1) TDD: si un test falla, mirar los dos lados (el test también puede estar mal). Un test con un valor de referencia fijo protege formatos que no deben cambiar nunca (el hash de importación).

## Pendiente
- **ADR 0005** (transacciones creadas por otros contextos): decidir **antes de la etapa 4**.
- **Etapa 2:**
  - Con la primera Lambda: imprimir `boto3.__version__` y `botocore.__version__` en el runtime `python3.13` de `eu-south-2` y alinear el `==` de `pyproject.toml` si difiere mucho de 1.44.16.
  - Powertools: añadirlo a las dependencias; idempotencia con `expires_after_seconds=86400` (24 h, CLAUDE.md 3.5) y un test (su valor por defecto es menor). Verificar ese valor por defecto.
  - Archivo de bloqueo **con hashes** (`uv lock` o `pip-compile --generate-hashes`) y `pip` fijado: el entorno se ejecuta con credenciales de administrador (revisión de seguridad, R4).
  - `Dinero.desde_texto`: límite de dígitos (DynamoDB admite 38) y `None` → `DineroInvalido` (seguridad, R5). Máximo por transacción: regla del dominio de transacciones.
  - Repositorio editable: al guardar un ítem actualizado por upcasters, `PutItem` completo con `version = :esperada` (o `UpdateItem` con `REMOVE` de los atributos renombrados), para no dejar ítems híbridos; test "leer v1, editar, releer" (arquitectura, R4).
  - Adaptadores: convertir los `Decimal` de DynamoDB a `int` comprobando que sean enteros (como `_leer_version`); valorar una utilidad en `compartido/`.
  - Imports de `mypy_boto3_*` siempre dentro de `if TYPE_CHECKING:` (ya es así en `migraciones/`). Cada servicio nuevo: añadir su `mypy_boto3_<servicio>` a `banned-api`.
- **Antes de la etapa 5:**
  - Decidir (ADR 0006 o uno nuevo) **quién aplica los upcasters a ítems de otro contexto**: el publicador lee `TX#`/`SUMMARY#` y una migración puede reescribir `TX#`. Opciones: cadena pública del contexto dueño importable solo por `plataforma` y `migraciones/`, o el publicador emite `schemaVersion` y la conversión va en el contrato. Añadir a `modelo-datos.md` que las migraciones son una excepción aceptada a "solo el dueño escribe" (arquitectura, R3).
  - **Techo de capacidad bajo demanda** (`update-table --on-demand-throughput`) en `finanzas-datos` y `GSI1`: gratis, y frena un bucle del stream que Budgets solo avisaría (seguridad, R3).
  - Publicador: permiso solo sobre el ARN del stream y no registrar `NewImage`/`OldImage` en los logs.
- **Antes de la primera migración que reescriba datos:** comprobar la cuenta esperada (sin escribirla en el repositorio) y pedir `[s/N]` en `migrar.sh` (seguridad, R1); exigir una copia (`create-backup`) en las migraciones que reescriben, p. ej. `REESCRIBE_DATOS = True` + `--copia <arn>` (seguridad, R2); que sus errores no incluyan ítems, importes ni `sub`; una migración no hace nada al importarse.
- **Etapa 9:** `borrar-usuario.sh` debe tener en cuenta que `finanzas-idempotencia` guarda respuestas de la API (con importes) durante 24 h.
- **Cuando convenga:** test de la paginación del registro de migraciones; capturar en `__main__.py` los errores de AWS y de upcasters (incluida la llamada a STS) con un mensaje claro; renombrar `CadenaDeUpcasters.actualizar` a `a_version_actual`.
- **Harness (lo edita el usuario):**
  - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
  - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - El guardián da falsos positivos con `aws`/`git` como palabras sueltas (también entre comillas invertidas dentro de un texto) y con comandos `aws` partidos con `\` en varias líneas.
- **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
- **Cost Anomaly Detection** (gratis): opcional, para tener un aviso además de Budgets.
- **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.

## Siguiente: etapa 2, Transacciones (API, sin login aún)
`openapi.yaml` de transacciones, dominio `Transaccion`, casos de uso CRUD con bloqueo optimista y movimiento de fecha (ADR 0002), handler con Powertools (idempotencia, logs, trazas) y la HTTP API con su Lambda, rol y grupo de logs. Empezar con `/empezar-etapa 2` en la rama `etapa/02-transacciones`, desde `main` actualizado tras fusionar el PR de la etapa 1.
