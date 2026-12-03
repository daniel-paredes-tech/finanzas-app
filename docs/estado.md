# Estado del proyecto

- **Etapa actual:** 3, Cognito (**en curso**, rama `etapa/03-cognito`, empezada el 2026-12-03)
- **Última etapa cerrada:** 2, Transacciones (API, sin login aún) (2026-12-03, PR #3 fusionado en `main`)
- **API:** `https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com` · **sin autenticación real hasta la etapa 3**: solo datos ficticios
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

## Pendiente
- **ADR 0005** (transacciones creadas por otros contextos): decidir **antes de la etapa 4**.
- **Etapa 3 (condiciones de salida, revisión de seguridad de la etapa 2):**
  - `usuario()` lee **solo** `requestContext.authorizer.jwt.claims.sub`; la cabecera `x-usuario-prueba` no se lee en ningún caso. Test: con la cabecera y sin JWT → 401.
  - Authorizer JWT en **las 5 rutas** (en HTTP API se asigna ruta a ruta), comprobado con `get-routes`.
  - Quitar `x-usuario-prueba` de CORS (`AllowHeaders`) y del contrato, y añadir `authorization`.
  - Antes de dar acceso a nadie, comprobar que no quedan ítems `USER#` de usuarios ficticios. Las pruebas los borran, pero conviene asegurarse.
  - `scripts/probar-api-transacciones.sh`: pasar de la cabecera de prueba al token.
  - Afinar `LeadingKeys` a `USER#${jwt:sub}`, si el authorizer lo permite, para que cada persona solo alcance su partición.
- **Etapa 4:**
  - **Usuario del propietario** (movido desde la etapa 3): crearlo con invitación y entrar desde la web (`docs/etapas.md`, etapa 4, paso 6).
  - MFA opcional (etapa 3): pantalla para activar TOTP en la cuenta propia (Amplify `setUpTOTP`) y atender el reto del código al iniciar sesión.
  - **Listado del mes sin tope:** hoy lee el mes entero con lectura fuerte. Paginación con `Limit` y un token en el contrato, o un tope de ítems por listado (seguridad, R1). El techo de capacidad ya acota el coste.
  - Cliente:
    - Ante un 412 o un 404 tras un reintento, releer con `GET` y comparar antes de mostrar un error (ADR 0009).
    - Pintar la nota siempre como texto, nunca con `innerHTML` (seguridad, R8).
    - Añadir el dominio de CloudFront a CORS.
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
- **Harness (lo edita el usuario):**
  - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
  - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - El guardián da falsos positivos con `aws`/`git` como palabras sueltas (también entre comillas invertidas dentro de un texto) y con comandos `aws` partidos con `\` en varias líneas. También con un **paréntesis dentro de un texto entre comillas** (`--description "... (etapa 2)"`): lo toma por una subexpresión y corta el comando antes de `--profile` (etapa 2), y con `aws login` entre comillas invertidas dentro de un heredoc. También con la aritmética de la shell (`$((...))`, etapa 2). También con un **`;` dentro de un texto entre comillas** (el mensaje de invitación de Cognito, etapa 3): lo toma por un separador de comandos y corta antes de `--profile`.
- **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
- **Cost Anomaly Detection** (gratis): opcional, para tener un aviso además de Budgets.
- **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.

## Etapa 3 en curso: Cognito
Objetivo: autenticación real. El usuario sale solo de `requestContext.authorizer.jwt.claims.sub`; sin token, 401; con token, solo los datos propios. Cubre las condiciones de salida de la etapa 2 (ver "Pendiente").

**Decisiones del usuario (2026-12-03):**
- **A.** Tokens desde la CLI con un segundo App Client, `finanzas-pruebas`, solo con `ALLOW_ADMIN_USER_PASSWORD_AUTH` (exige credenciales IAM). El cliente web sigue siendo solo SRP.
- **B.** Sin `LeadingKeys` por usuario: la Lambda usa un rol común y IAM no conoce al usuario final (`${cognito-identity.amazonaws.com:sub}` solo vale con Identity Pool). El aislamiento lo da el código (PK desde el `sub`) y lo comprueba la prueba E2E. Se documenta en el ADR 0011.
- **C.** MFA `OPTIONAL` para todos, solo TOTP (nunca SMS). **No se activa en ninguna cuenta**, tampoco en la del propietario (cambio de decisión del 2026-12-03): cada persona podrá activarlo en la suya más adelante.
- **D.** Usuarios de prueba ficticios (`@example.com`, sin email) con contraseña aleatoria en cada ejecución del script (`admin-set-user-password --permanent`), solo en memoria. La contraseña y la clave TOTP del propietario las gestiona él con comandos `!`; nunca pasan por Claude ni van a `docs/`.
- **Política de contraseñas:** mínimo 8 caracteres, con mayúscula, minúscula y número; símbolos no obligatorios. Riesgo aceptado (cuentas sin MFA protegidas solo por la contraseña y el bloqueo temporal de Cognito), a documentar en el ADR 0011.

**DÓNDE RETOMAR (cierre de la etapa 3, `/cerrar-etapa 3` a medias, 2026-12-03):**
- Hecho: pasos 1-5 de la DoD en verde; ambos revisores **sin bloqueantes**; aplicadas sus correcciones acordadas: clientes con `--write-attributes locale` (AWS, comprobado con diff), aviso `Identidad rechazada` con motivo (Lambda `aVX0jeW9...Z1o=` desplegada), E2E con 401 de API Gateway en las 5 rutas y usuarios de prueba desactivados entre ejecuciones (**45/45 dos veces**), ADR 0011 corregido (el email solo lo cambia el administrador; riesgos de token robado, cliente de pruebas en la audiencia y throttling compartido), criterio "Terminado cuando" de la etapa 3, ADR 0008 y registro.
- Falta: anotar en `docs/comandos/etapa-3.sh` los dos `update-user-pool-client` (con `--write-attributes locale` y el resto de opciones iguales) y el nuevo despliegue; actualizar este archivo (etapa cerrada, lo aprendido, pendientes de los revisores: contraseña temporal a 2-3 días antes de las invitaciones, dónde guarda Amplify los tokens, `authorizerError` en los logs de acceso, regla de ruff para `compartido.identidad`, la lista de `compartido/` en CLAUDE.md, y quitar de "Pendiente" las condiciones de salida de la etapa 3 y el punto de `LeadingKeys`; corregir la línea 5); commits; PR; resumen en `~/Documents/resumen_etapa3.txt`.
- Comprobar en los logs que el aviso `token-use` aparece una vez por ejecución de la E2E (se vio 1 tras dos ejecuciones; posible retraso de CloudWatch).

1. [x] **Contrato:** `openapi.yaml` con `bearerAuth` (JWT) en lugar de `usuarioPrueba`; 401 con formato de API Gateway o `problem+json`. `docs/api.md`.
2. [x] **Tests que fallan:** `usuario()` solo desde los claims; 401 con `x-usuario-prueba` sin JWT, sin claims, con `sub` sin forma de UUID y con `token_use` distinto de `access`. `eventos_http.py` con claims. Tests de contrato.
3. [x] **Código:** `usuario(evento)` desde los claims, borrar `CABECERA_USUARIO`. `make lint test contratos`.
4. [x] **AWS** (con confirmación y `/registrar-recurso`). El usuario del propietario pasa a la etapa 4 (4h):
   - a. User Pool `finanzas-usuarios`: login con email, `AllowAdminCreateUserOnly`, plan LITE, política de contraseñas de arriba, MFA `OPTIONAL` solo TOTP, recuperación por email verificado, protección contra borrado, sin dominio gestionado.
   - b. App Client `finanzas-web`: sin secreto, SRP y refresh, `PreventUserExistenceErrors`, revocación de tokens, access 60 min, refresh 30 días.
   - c. App Client `finanzas-pruebas`: solo `ALLOW_ADMIN_USER_PASSWORD_AUTH` y refresh.
   - d. Authorizer JWT en `finanzas-api` (issuer del pool, audiencia con los dos clientes).
   - e. Las 5 rutas con el authorizer (`update-route`), comprobado con `get-routes`.
   - f. CORS: quitar `x-usuario-prueba`, añadir `authorization`.
   - g. Lambda: código nuevo, comprobado con `CodeSha256` (después del authorizer).
   - h. Usuarios: dos de prueba y el del propietario (`<EMAIL>`, `<CONTRASEÑA_TEMPORAL>`), sin MFA. Los usuarios son datos: no van al registro para Terraform.
     - El usuario del propietario **pasa a la etapa 4** (decisión del 2026-12-03): se creará con invitación y entrará desde la web. `docs/etapas.md` actualizado (criterio de la etapa 3 con los usuarios de prueba; etapa 4, paso 6 y su "terminado").
5. [x] **Limpieza:** (2026-12-03: ningún ítem `USER#` en `finanzas-datos`, solo `SISTEMA`.) contar ítems `USER#` ficticios de la etapa 2 (`scan` de solo lectura) y borrarlos si queda alguno.
6. [x] **E2E:** (2026-12-03: **41/41 dos veces**, tabla limpia después, sin tokens ni emails en los logs de la Lambda; la prueba con la cuenta del propietario pasa a la etapa 4, ver 4h.) `probar-api-transacciones.sh` con tokens: las 29 comprobaciones con `Authorization: Bearer`; 401 sin token, solo con `x-usuario-prueba`, con ID token y con firma manipulada; aislamiento entre las usuarias A y B (404 y fuera del listado). Dos ejecuciones y prueba manual con la cuenta del propietario.
7. [ ] **Aviso de commit** (los hace el usuario).

**ADRs** (hechos el 2026-12-03, con `arquitectura.md` y `producto.md` al día): 0011 (autenticación con Cognito: plan Lite, dos clientes, access frente a ID token, `token_use`, duración de tokens, MFA, contraseñas, sin `LeadingKeys` por usuario, token revocado válido hasta caducar); 0008, decisión 7 sustituida por la 0011.
