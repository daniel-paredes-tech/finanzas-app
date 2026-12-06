# Estado del proyecto

- **Etapa actual:** 4, Frontend y registro en 5 segundos (**en curso** desde el 2026-12-06, rama `etapa/04-frontend`)
- **Última etapa cerrada:** 3, Cognito (2026-12-03, PR #4 fusionado en `main`)
- **API:** `https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com` · **exige el access token de Cognito** en las 5 rutas (ADR 0011) · User Pool `eu-south-2_EVKzVxutg`, cliente web `36jurarn0e47hgdkc05t0igvbm`
- **Web:** `https://d2p2v3xreq3qqe.cloudfront.net` (S3 privado `finanzas-web-79d2d087` + CloudFront `E11JG4XWC1ZG0Q` con OAC; despliegue con `scripts/deploy-frontend.sh`, ADR 0014)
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

## Etapa 2: qué quedó hecho
- **AWS** (19 filas en `docs/registro-recursos.md`, comandos en `docs/comandos/etapa-2.sh`):
  - Lambda `finanzas-transacciones-api`: python3.13, arm64, 256 MB, 10 s, X-Ray, capa de Powertools 3.41.0. Su grupo de logs (7 días), creado antes que la función.
  - Rol `finanzas-transacciones-api` con política en línea (`infra/politicas/`):
    - `LeadingKeys` `USER#*` en `finanzas-datos` y `transacciones-api.*` en `finanzas-idempotencia`.
    - Logs solo en su grupo y X-Ray con `*` justificado.
    - Validada con Access Analyzer y comprobada con el simulador de IAM.
  - HTTP API `finanzas-api` (`z95mnpns7e`):
    - CORS con `ExposeHeaders` `etag` y `location`.
    - Stage `$default` con throttling 5/s (ráfaga 10) y logs de acceso sin IP (7 días).
    - Integración `AWS_PROXY` 2.0, 5 rutas explícitas y permiso de invocación limitado a la API.
  - **Techos de capacidad bajo demanda**: `finanzas-datos` 50 lecturas y 25 escrituras por segundo; `GSI1` y `finanzas-idempotencia` 25 y 25.
- **Código** (hexagonal, `contextos/transacciones/`):
  - Dominio `Transaccion` con sus listas y reglas.
  - 5 casos de uso con puerto `Protocol`.
  - Repositorio DynamoDB:
    - Escrituras condicionales, `PutItem` completo y mover con `TransactWriteItems`.
    - `ALL_OLD` para distinguir 404 de 412.
    - Reintentos de boto3 tratados como éxito y `TransactionConflict` → 412.
  - Handler con Powertools:
    - Idempotencia de 24 h con prefijo fijo.
    - Logs sin importes y trazas sin respuesta.
    - Límites en el borde: 16 KB, 20 errores y 10 etiquetas.
  - En `compartido/`: `Mes`, `enteros`, `etag` y `problemas` (RFC 9457).
- **Contrato** `contratos/api/openapi.yaml` (OpenAPI 3.1) con tests:
  - El contrato es válido, y sus esquemas aceptan y rechazan lo que deben.
  - Sus listas coinciden con las del dominio y con los tipos de error.
  - Cada respuesta del handler lo cumple.
- **Herramientas:**
  - `pylock.toml` (PEP 751) con hashes y `pip` instalado con hash.
  - Powertools fijado a la versión de la capa y boto3 a la del runtime (1.42.97).
  - Zip reproducible con prueba de humo (`make empaquetar`).
  - Test que impide que un contexto importe otro.
- **Tests:** 473 (298 unitarios, 123 de integración y 52 de contrato).
  - Una misma batería de comportamiento se ejecuta contra el repositorio en memoria y contra DynamoDB (moto).
- **Criterio de "terminado":** `scripts/probar-api-transacciones.sh` contra AWS, **29/29**, dos veces (la última, con las correcciones de la revisión). Cubre:
  - Crear, repetir con la misma clave sin duplicar, 422, 409.
  - 412 con `If-Match` viejo, 428 sin él y 400 con `*`.
  - Mover de fecha sin duplicar.
  - 400 y 401, CORS y borrar.
- **ADRs:** 0008 (API HTTP), 0009 (concurrencia e idempotencia) y 0010 (empaquetado y dependencias).
- **Revisores:** ninguno con bloqueantes.
  - Se aplicaron casi todas sus recomendaciones; entre ellas, cuatro fallos reales: etiquetas como `"-viaje"`, `AttributeError` con una nota que no es texto, cuerpos en base64 y 409/412/500 falsos.
  - El resto está en "Pendiente".
- **Decisiones del usuario:** categorías y métodos de pago (sin `DOMICILIACION`); importe máximo de 1.000.000,00 €; 428 sin `If-Match`; `GET` de una transacción; API sin autenticación hasta la etapa 3, con throttling y datos ficticios; logs de acceso; boto3 alineado con el runtime. Claude escribe todo el código; los commits los hace el usuario.

## Etapa 3: qué quedó hecho
- **AWS** (registro de recursos y `docs/comandos/etapa-3.sh`):
  - User Pool `finanzas-usuarios` (plan Lite, login con email sin distinguir mayúsculas, solo lo crea el administrador, invitación en español, contraseña de 8 con mayúscula, minúscula y número, MFA TOTP opcional sin activar, protección contra borrado).
  - Clientes `finanzas-web` (SRP) y `finanzas-pruebas` (`ADMIN_USER_PASSWORD_AUTH`), sin secreto, **sin escribir el email** (solo `locale`).
  - Authorizer JWT `finanzas-cognito` en las 5 rutas; CORS con `authorization` y sin `x-usuario-prueba`; Lambda redesplegada.
  - Usuarios de prueba `prueba-a`/`prueba-b@example.com`, desactivados entre ejecuciones. El del propietario pasa a la etapa 4.
- **Código:** `compartido/identidad.py` (`usuario_de_claims`: solo access token y `sub` con forma de UUID, sin exigir v4; `NoAutenticado` con motivo, que el handler registra como aviso sin el claim). Contrato con `bearerAuth` y 401 en dos formatos.
- **Tests:** 520 (319 unitarios, 145 de integración y 56 de contrato). Pruebas de mutación de `token_use` y de `log_event=True`.
- **Criterio de "terminado":** `scripts/probar-api-transacciones.sh` **45/45 dos veces** (401 de API Gateway en las 5 rutas, ID token rechazado por la Lambda, firma manipulada, aislamiento entre A y B, todo lo de la etapa 2 con token). Sin tokens ni emails en los logs.
- **ADRs:** 0011 (autenticación con Cognito); 0008, decisión 7 sustituida.
- **Revisores:** ninguno con bloqueantes. Seguridad encontró un fallo real (con `email` escribible, un token robado bastaba para quedarse la cuenta), corregido. Aplicadas casi todas las recomendaciones; el resto, en "Pendiente".
- **Decisiones del usuario:** contraseña de 8; MFA opcional para todos y sin activar; sin `LeadingKeys` por usuario; su propio usuario, a la etapa 4.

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
- (Etapa 2) **HTTP API:**
  - Payload 2.0 y rutas explícitas: una ruta desconocida da 404 sin invocar la Lambda.
  - CORS necesita `ExposeHeaders` para que el navegador deje leer `ETag` y `Location`.
  - **El throttling limita peticiones, no capacidad:** para acotar el coste de DynamoDB hace falta un techo bajo demanda (`--on-demand-throughput`, gratis).
  - Los 429 y los fallos de integración solo se ven en los logs de acceso, que llegan con minutos de retraso.
- (Etapa 2) **Lambda:**
  - El grupo de logs se crea antes que la función: si lo crea ella, nace con retención infinita.
  - `CodeSha256` (base64) permite comprobar que el código desplegado es el del repositorio, si el zip es reproducible.
  - La capa gestionada de Powertools se busca en SSM (`/aws/service/powertools/...`).
  - El boto3 del runtime iba **por detrás** del de desarrollo: se alinea desarrollo con el runtime.
  - La cuenta solo tiene 10 de concurrencia y no se puede reservar nada.
- (Etapa 2) **IAM:**
  - `LeadingKeys` limita qué particiones toca un rol.
  - `TransactWriteItems` se autoriza con los permisos de cada operación (Put y Delete).
  - `accessanalyzer validate-policy` revisa una política antes de aplicarla, y `simulate-principal-policy` comprueba lo que permite y lo que no.
  - `implicitDeny` (ningún `Allow` lo permite) no es un `Deny` explícito (que gana siempre).
- (Etapa 2) **DynamoDB:**
  - `ReturnValuesOnConditionCheckFailure=ALL_OLD` distingue "no existe" (404) de "otra versión" (412) con una sola escritura.
  - `CancellationReasons` trae un motivo por operación, en orden.
  - **botocore reintenta un `PutItem` cuya respuesta se perdió**, y el reintento choca con su propia condición: hay que reconocer la escritura propia. `TransactWriteItems` no lo necesita, porque lleva `ClientRequestToken`.
  - `TransactionConflict` aparece cuando otra escritura toca el mismo ítem a la vez.
- (Etapa 2) **Powertools:**
  - La idempotencia caduca en 1 h por defecto, y su prefijo de clave por defecto incluye la ruta interna del código: hay que fijar los dos.
  - Solo serializa a JSON con `content-type: application/json`.
  - El `Logger` escribe en el stdout que había al importarlo.
  - Sus decoradores no tienen tipos (mypy `--strict`): se registran llamándolos como funciones.
  - `logger.exception` imprime toda la cadena de excepciones: `from None` para no filtrar valores.
- (Etapa 2) **Tests:**
  - Un test que no puede fallar no protege nada: se comprueba con una **prueba de mutación** (estropear el código y ver que falla).
  - Un test de "no aparece X" debe demostrar que mira donde X aparecería.
  - Una misma batería contra el falso y el real evita que el falso mienta.
  - Validar las respuestas del handler contra el contrato encontró un fallo real (`problem+json` sin serializar).
- (Etapa 2) **El guardián** también da falsos positivos con la aritmética de la shell (`$((...))`) y con paréntesis dentro de comillas. Se esquivan calculando antes los valores o sin paréntesis en las descripciones.

- (Etapa 3) **Cognito:**
  - User Pool (directorio que emite JWT) frente a Identity Pool (cambia JWT por credenciales de AWS). Con una Lambda intermedia basta el primero.
  - Access token para APIs (sin email); ID token para el cliente; refresh para renovar. El authorizer acepta los dos primeros: la Lambda comprueba `token_use`.
  - Los `sub` **no son UUID v4**: no validar más de lo que el proveedor promete.
  - `WriteAttributes` omitido = todos escribibles. Un atributo escribible por el usuario puede ser una vía de robo de cuenta: el email solo lo cambia el administrador.
  - `create-user-pool` no activa TOTP: va con `set-user-pool-mfa-config`. `update-user-pool-client` y `update-user-pool` **sustituyen** la configuración entera.
- (Etapa 3) **Authorizer JWT de HTTP API:** valida firma (JWKS), emisor, audiencia (`aud` o `client_id`) y caducidad sin invocar la Lambda; se asigna **ruta a ruta**; es sin estado, así que un token revocado vale hasta caducar. El preflight CORS no pasa por él. Los cambios de CORS tardan unos segundos en propagarse.
- (Etapa 3) **IAM no conoce al usuario final** cuando la Lambda usa su propio rol: el aislamiento por usuario es del código y hay que probarlo.
- (Etapa 3) **Shell:** zsh expande `!` entre comillas dobles (comillas simples en los mensajes de commit); `read -rs` para secretos; el bash de macOS (3.2) falla con arrays vacíos y `set -u`; `base64 -d` de macOS necesita el relleno de los JWT. CloudWatch tarda en mostrar los logs: no concluir antes de tiempo.
- (Etapa 3) **El guardián** también da falsos positivos con `;` y paréntesis dentro de textos entre comillas, y con la palabra suelta en un heredoc.

## Pendiente
- **Etapa 4:**
  - *(Hecho en el paso 8: contraseña temporal a 3 días. Si caduca una invitación: `admin-create-user --message-action RESEND`.)*
  - **Usuario del propietario** (movido desde la etapa 3): crearlo con invitación y entrar desde la web (`docs/etapas.md`, etapa 4, paso 6).
  - MFA: la pantalla y el reto ya existen (paso 5); falta probarlos con la cuenta propia (paso 8).
  - **Editar un movimiento** desde la lista (fuera del paso 6 por decisión del usuario: la etapa no lo pide).
  - *(Hechos en los pasos 5 y 6: tokens en `sessionStorage` (ADR 0013); relectura tras 412/404 en un reintento; la nota siempre como texto, con ESLint que prohíbe `innerHTML` y un test.)*
- **Cada servicio de AWS nuevo:** añadir su `mypy_boto3_<servicio>` a `banned-api`, con los imports dentro de `if TYPE_CHECKING:`.
- **Antes de la etapa 5:**
  - Decidir (ADR 0006 o uno nuevo) **quién aplica los upcasters a ítems de otro contexto**: el publicador lee `TX#`/`SUMMARY#` y una migración puede reescribir `TX#`. Opciones: cadena pública del contexto dueño importable solo por `plataforma` y `migraciones/`, o el publicador emite `schemaVersion` y la conversión va en el contrato. Añadir a `modelo-datos.md` que las migraciones son una excepción aceptada a "solo el dueño escribe" (arquitectura, R3).
  - **ADR sobre el `correlationId` en los eventos** (arquitectura, revisión de la etapa 2). Con el outbox por Streams, el publicador solo ve el ítem: guardar un `correlationId` en cada `Put` (con un upcaster que ponga un valor por defecto) y aceptar que en los `REMOVE` la `OldImage` trae el de la última escritura, no el del borrado.
  - Cada Lambda nueva que use idempotencia: su propio prefijo fijo (`key_prefix`) y su `LeadingKeys` en `finanzas-idempotencia`.
  - Los techos de capacidad ya están puestos (etapa 2). Revisar si bastan cuando el stream empiece a generar escrituras.
  - Publicador: permiso solo sobre el ARN del stream y no registrar `NewImage`/`OldImage` en los logs.
- **Antes de la primera migración que reescriba datos:** comprobar la cuenta esperada (sin escribirla en el repositorio) y pedir `[s/N]` en `migrar.sh` (seguridad, R1); exigir una copia (`create-backup`) en las migraciones que reescriben, p. ej. `REESCRIBE_DATOS = True` + `--copia <arn>` (seguridad, R2); que sus errores no incluyan ítems, importes ni `sub`; una migración no hace nada al importarse.
- **Antes de la etapa 8 (con margen, tarda):** la cuenta tiene **10** de concurrencia de Lambda y Lambda exige dejar siempre 10 sin reservar, así que hoy **no se puede reservar concurrencia** (CLAUDE.md pide 2 en las Lambdas de Bedrock). Pedir el aumento en Service Quotas (`L-B99A9384`, gratis) o decidir otra protección de coste (comprobado el 2026-12-03 con `get-account-settings`).
- **Etapa 9:** `borrar-usuario.sh` no puede borrar los registros de `finanzas-idempotencia` (su clave es un hash, no se buscan por usuario). Caducan solos en 24 h más el retraso del TTL; ya está explicado en `docs/producto.md`, "Privacidad".
- **Cuando convenga:** un test que falle si el `Logger` se crea con `log_event=True` o el `Tracer` con `capture_response=True` (seguridad, R9; la prohibición ya está en el ADR 0008); test de la paginación del registro de migraciones; capturar en `__main__.py` los errores de AWS y de upcasters (incluida la llamada a STS) con un mensaje claro; renombrar `CadenaDeUpcasters.actualizar` a `a_version_actual`.
- **Revisión de la etapa 3 (cuando convenga):** `"authorizerError":"$context.authorizer.error"` en el formato de los logs de acceso (sin claims); regla TID251 que impida importar `compartido.identidad` desde `dominio/` y `aplicacion/`; **(lo edita el usuario)** añadir `identidad`, `mes`, `etag` y `enteros` a la lista de `compartido/` de CLAUDE.md, sección 5.
- **Harness (lo edita el usuario):**
  - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
  - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - El guardián da falsos positivos con `aws`/`git` como palabras sueltas (también entre comillas invertidas dentro de un texto) y con comandos `aws` partidos con `\` en varias líneas. También con un **paréntesis dentro de un texto entre comillas** (`--description "... (etapa 2)"`): lo toma por una subexpresión y corta el comando antes de `--profile` (etapa 2), y con `aws login` entre comillas invertidas dentro de un heredoc. También con la aritmética de la shell (`$((...))`, etapa 2). También con un **`;` dentro de un texto entre comillas** (el mensaje de invitación de Cognito, etapa 3): lo toma por un separador de comandos y corta antes de `--profile`.
- **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
- **Cost Anomaly Detection** (gratis): opcional, para tener un aviso además de Budgets.
- **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.

## Etapa 4 en curso: plan aprobado (2026-12-06)
Decisiones (las eligió Claude con la aprobación del usuario; van a sus ADRs):
- **ADR 0005: opción A.** Solo transacciones escribe `TX#`. Plantillas (y tickets, etapa 8) registran desde el frontend con `POST /v1/transacciones` y `origen=PLANTILLA`, `origenId`. Se elimina `POST /v1/plantillas/{id}/registrar`. Recurrentes e importación emitirán un evento con ID determinista que consume transacciones (etapas 6 y 7). `usos` de las plantillas, a la etapa 5.
- **Listado del mes:** tope de 500 ítems con `truncado: true`.
- **Tokens en `sessionStorage`**, con CSP en CloudFront.

Pasos:
0. ADR 0005 y documentos afectados (CLAUDE.md 3.2 y 3.5, `modelo-datos.md`, `api.md`, `eventos.md`; las instrucciones del `revisor-arquitectura` las edita el usuario).
1. Contrato: `origen`/`origenId` en `POST /transacciones`, tope del listado, rutas de plantillas (`GET`/`POST /plantillas`, `GET`/`PUT`/`DELETE /plantillas/{id}`).
2. Transacciones: `origen` y tope (TDD).
3. Contexto plantillas completo (TDD): importe opcional, máximo 30 por usuario, catálogos duplicados y comprobados contra el contrato.
4. AWS: Lambda `finanzas-plantillas-api` (grupo de logs, rol, integración, 5 rutas con authorizer, permiso), redespliegue de transacciones, `probar-api-plantillas.sh`.
5. Esqueleto del frontend: Vite + React + TS, ESLint, Vitest, `openapi-typescript` + `openapi-fetch`, cliente con `Idempotency-Key`/IDs/`ETag`, `aws-amplify/auth` (SRP, nueva contraseña, TOTP).
6. Pantallas: principal (plantillas, formulario rápido, lista con filtros), gestión de plantillas, cuenta/MFA. Doble toque: el botón reutiliza el mismo `id` y la misma clave hasta la respuesta.
7. Hosting: bucket privado, OAC, política de cabeceras con CSP, CloudFront (`PriceClass_100`, 403/404 → `/index.html`, sin logs), `deploy-frontend.sh`, CORS.
8. Cognito: contraseña temporal a 3 días (`update-user-pool` con la configuración entera); usuario del propietario (el comando lo lanza el usuario).
9. Prueba de extremo a extremo (criterio de "terminado" de `docs/etapas.md`).

ADRs: 0005 (decidir), 0012 (plantillas), 0013 (frontend), 0014 (hosting); actualizar 0008/0009 y 0011.

Avance:
- Pasos 0 a 3 hechos (ADR 0005, contrato, transacciones con origen y tope, `compartido/peticion_http.py` y `texto.py`, contexto plantillas y ADR 0012).
- Paso 4 hecho (2026-12-07): transacciones redesplegada (`mzT9…`); Lambda `finanzas-plantillas-api` con su grupo de logs, rol (simulador: solo `plantillas-api.*` y `USER#*`), integración `v8bgh18`, permiso y 5 rutas creadas ya con el authorizer. E2E: transacciones 0 fallos; plantillas 40/40 dos veces, con el doble toque (dos POST a la vez: una sola transacción). Utilidades E2E comunes en `scripts/lib/pruebas-e2e.sh`.
- Aprendido en el paso 8: la terminal del usuario es **zsh**: `read -p` no existe (es un coprocess). Para preguntar: `read -r "VAR?Texto: "`; para contraseñas sin eco: `read -rs "VAR?Texto: "; echo`. Dar siempre los comandos interactivos en sintaxis de zsh.
- Aprendido en el paso 4: el bash de macOS (3.2) confunde el `)` de un `case` dentro de `$(...)` con el cierre de la sustitución; el guardián también analiza el contenido de los heredocs (archivos con `aws` partido en líneas: escribirlos con la herramienta de escritura).
- Paso 5 hecho (2026-12-07): `frontend/` con React 19, Vite 8, TypeScript 5.9 (la 7 no la admiten typescript-eslint ni openapi-typescript), ESLint estricto, Vitest (66 tests), cliente tipado desde el contrato, reintentos con la misma clave y relectura tras 412, Amplify Auth con tokens en `sessionStorage`, entrada con nueva contraseña y TOTP, activar MFA. `scripts/config-frontend.sh` y `make frontend-dev`. ADR 0013.
- Paso 6 hecho (2026-12-07): Inicio (plantillas con un toque y doble toque sin duplicar, formulario rápido, aviso con Deshacer, lista del mes con filtros y borrado con `<dialog>`), gestión de plantillas, 137 tests de Vitest. ADR 0013 ampliado.
- Paso 7 hecho (2026-12-07): bucket privado, OAC, política de cabeceras con CSP estricta y Trusted Types (comprobado en Safari 26+), distribución sin 403/404 → `index.html` (no hay rutas), política del bucket solo para la distribución, CORS con el origen de CloudFront, `scripts/deploy-frontend.sh`. Comprobado en el ordenador y en el móvil. ADR 0014.
- Siguiente: paso 8 (contraseña temporal a 3 días y el usuario del propietario, con MFA).
