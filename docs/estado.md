# Estado del proyecto

- **Etapa actual:** 2, Transacciones (API, sin login aún) (**en curso** desde 2026-12-03, rama `etapa/02-transacciones`)
- **Última etapa cerrada:** 1, Datos y versionado (2026-12-03, rama `etapa/01-datos`, fusionada en `main` con el PR #2)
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
- **Antes de la etapa 8 (con margen, tarda):** la cuenta tiene **10** de concurrencia de Lambda y Lambda exige dejar siempre 10 sin reservar, así que hoy **no se puede reservar concurrencia** (CLAUDE.md pide 2 en las Lambdas de Bedrock). Pedir el aumento en Service Quotas (`L-B99A9384`, gratis) o decidir otra protección de coste (comprobado el 2026-12-03 con `get-account-settings`).
- **Etapa 9:** `borrar-usuario.sh` debe tener en cuenta que `finanzas-idempotencia` guarda respuestas de la API (con importes) durante 24 h.
- **Cuando convenga:** test de la paginación del registro de migraciones; capturar en `__main__.py` los errores de AWS y de upcasters (incluida la llamada a STS) con un mensaje claro; renombrar `CadenaDeUpcasters.actualizar` a `a_version_actual`.
- **Harness (lo edita el usuario):**
  - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
  - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - El guardián da falsos positivos con `aws`/`git` como palabras sueltas (también entre comillas invertidas dentro de un texto) y con comandos `aws` partidos con `\` en varias líneas. También con un **paréntesis dentro de un texto entre comillas** (`--description "... (etapa 2)"`): lo toma por una subexpresión y corta el comando antes de `--profile` (etapa 2), y con `aws login` entre comillas invertidas dentro de un heredoc.
- **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
- **Cost Anomaly Detection** (gratis): opcional, para tener un aviso además de Budgets.
- **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.

## En curso: etapa 2, Transacciones (API, sin login aún)

### Decisiones aprobadas por el usuario (2026-12-03)
1. **Categorías** (lista según el `tipo`):
   - Gastos: `VIVIENDA, SUMINISTROS, ALIMENTACION, RESTAURANTES, TRANSPORTE, SALUD, OCIO, ROPA, SUSCRIPCIONES, EDUCACION, REGALOS, OTROS_GASTOS`.
   - Ingresos: `NOMINA, FREELANCE, VENTAS, REGALOS_RECIBIDOS, OTROS_INGRESOS`.
2. **Métodos de pago:** `EFECTIVO, TARJETA, BIZUM, TRANSFERENCIA` (sin `DOMICILIACION`).
3. **Reglas del dominio:** importe > 0 y como máximo 1.000.000,00 €; `naturalezaGasto` obligatoria en gastos y ausente en ingresos; etiquetas sin `#` inicial, `[a-z0-9ñáéíóúü-]`, máx. 10 de 30 caracteres; nota de 500 caracteres como máximo; solo `EUR`.
4. **`If-Match` ausente → 428** (RFC 6585); versión vieja → 412; no existe → 404.
5. **`GET /v1/transacciones/{fecha}/{id}`** nueva, con `ETag`. El listado lleva `version` en cada elemento.
6. **API sin autenticación hasta la etapa 3:** throttling bajo (5 peticiones/s, ráfaga 10), solo datos ficticios y `x-usuario-prueba` validada como UUID v4. Descartado de momento: authorizer `AWS_IAM` con `curl --aws-sigv4`.
- El usuario no hará funciones de práctica: el código lo escribe Claude.

### Plan
0. **Pendientes de la etapa 1:** archivo de bloqueo con hashes y `pip` fijado; dependencias de desarrollo (`aws-lambda-powertools` en la versión de la capa, `openapi-spec-validator`); `Dinero.desde_texto` con límite de dígitos y `None` → `DineroInvalido`; utilidad `Decimal` → `int` en `compartido/`.
1. **Contrato:** `contratos/api/openapi.yaml` (5 rutas, `Problema` RFC 9457, cabeceras `Idempotency-Key`, `If-Match`, `ETag`, `Location`; 400, 404, 409, 412, 422, 428, 500).
2. **Tests que fallan** del dominio y de los casos de uso (repositorio falso en memoria).
3. **Código** en `contextos/transacciones/`:
   - `dominio/`: `Transaccion`, categorías, métodos de pago, etiquetas, errores.
   - `aplicacion/`: `RegistrarTransaccion`, `EditarTransaccion`, `EliminarTransaccion`, `ListarTransaccionesDelMes`, `ObtenerTransaccion` y el puerto del repositorio.
   - `infraestructura/`: repositorio DynamoDB (alta con `attribute_not_exists(PK)`, edición con `PutItem` completo y `version = :esperada`, cambio de fecha con `TransactWriteItems`, `ReturnValuesOnConditionCheckFailure=ALL_OLD` para 404 frente a 412, upcasters de `Transaccion` v1; test "leer v1, editar, releer").
   - `entrada/api.py`: router de Powertools, `Logger` con `correlation_id` y sin importes, `Tracer`, `Metrics`, idempotencia del `POST` con clave `[usuario, Idempotency-Key]`, validación del cuerpo (422) y `expires_after_seconds=86400` con test.
   - Tests de integración con moto y de contrato (`tests/contratos` sale de `PERMITIR_SIN_TESTS`).
   - `scripts/empaquetar-lambda.sh` y `make empaquetar`.
4. `make lint test contratos`.
5. **Recursos AWS** (con confirmación y `/registrar-recurso`). Antes, en solo lectura: capa de Powertools para `python3.13`/arm64 en `eu-south-2` y versiones de `boto3`/`botocore` del runtime.
   - Grupo de logs `/aws/lambda/finanzas-transacciones-api` (7 días), antes que la función.
   - Rol `finanzas-transacciones-api` con política en línea de mínimo privilegio (sin `AWSLambdaBasicExecutionRole`; X-Ray con `*` justificado).
   - Función `finanzas-transacciones-api` (python3.13, arm64, 256 MB, 10 s, tracing `Active`, capa de Powertools, variables de entorno).
   - HTTP API `finanzas-api` con CORS (`http://localhost:5173`), stage `$default` con throttling (logs de acceso opcionales), integración `AWS_PROXY` 2.0, 5 rutas y `add-permission` limitado a la API.
6. **Extremo a extremo con `curl`:** crear; repetir con la misma clave (un solo ítem); misma clave y otro cuerpo (422); listar; `PUT` válido (`ETag` nuevo); `If-Match` viejo (412); sin `If-Match` (428); cambio de fecha (`Location` nueva y fuera del mes viejo); `DELETE`; validación (400 `problem+json`).
7. Aviso de commit tras cada paso en verde. Los commits los hace el usuario.

### ADRs previstos
- **0008:** API HTTP de transacciones (HTTP API frente a REST API, una Lambda por contexto con router, payload 2.0, RFC 9457, rutas `{fecha}/{id}`, identidad temporal y su riesgo).
- **0009:** concurrencia e idempotencia en la API (`ETag`, 428/412/404, clave por usuario, 422, 24 h).
- **0010:** empaquetado y dependencias de las Lambdas (capa gestionada de Powertools, arm64, bloqueo con hashes).

También se actualizan `api.md` (428 y `GET` de una transacción), `modelo-datos.md` (listas y reglas de `Transaccion`), `registro-recursos.md` y `docs/comandos/etapa-2.sh`.
