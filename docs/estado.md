# Estado del proyecto

- **Etapa actual:** 5, Eventos y resumen mensual (**en curso**, rama `etapa/05-eventos`; todos los bloques hechos y probados en AWS, falta `/cerrar-etapa`; ver "Etapa 5: en curso" al final)
- **Última etapa cerrada:** 4, Frontend y registro en 5 segundos (2026-12-07, rama `etapa/04-frontend`; PR #5 fusionado en `main`)
- **API:** `https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com` · **exige el access token de Cognito** en las 10 rutas (transacciones y plantillas, ADR 0011) · User Pool `eu-south-2_EVKzVxutg`, cliente web `36jurarn0e47hgdkc05t0igvbm`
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

## Etapa 4: qué quedó hecho
- **Web:** `https://d2p2v3xreq3qqe.cloudfront.net`. El propietario entra con su usuario, registra desde una plantilla con un toque y un doble toque no duplica (criterio de "terminado"), en ordenador y móvil.
- **ADR 0005 decidido:** solo transacciones escribe `TX#`. Plantillas (y tickets) registran desde el frontend con `origen = PLANTILLA`; recurrentes e importación pedirán con el evento `TransaccionSolicitada` (etapas 6 y 7). CLAUDE.md 3.2 y 3.5 actualizados.
- **Backend:**
  - Transacciones: `origen`/`origenId` en el alta (la API solo admite `MANUAL` y `PLANTILLA`) y tope de 500 en el listado con `truncado` (ADR 0008, decisiones 9 y 10).
  - Contexto **plantillas** completo (ADR 0012): CRUD, límite blando de 30, importe y método opcionales; catálogos y etiquetas **copiados** de transacciones con tests de contrato que los mantienen iguales.
  - `compartido/peticion_http.py` (borde HTTP común) y `compartido/texto.py` (sin control ni bidi, con escapes).
- **AWS** (registro de recursos y `docs/comandos/etapa-4.sh`):
  - Lambda `finanzas-plantillas-api`, su rol (simulador: solo `plantillas-api.*` y `USER#*`), integración, permiso y 5 rutas creadas ya con el authorizer.
  - Bucket privado `finanzas-web-79d2d087`, OAC, política de cabeceras (CSP estricta con Trusted Types, HSTS...), distribución `E11JG4XWC1ZG0Q` (sin 403/404 → `index.html`), política del bucket solo para la distribución (ADR 0014).
  - CORS con el origen de CloudFront; contraseña temporal a 3 días con la URL en la invitación; usuario del propietario (MFA opcional, sin activar).
- **Frontend** (ADR 0013): React 19, Vite 8, TypeScript 5.9, ESLint estricto (prohíbe `innerHTML` y `localStorage`), cliente tipado desde `openapi.yaml`, Amplify Auth detrás de un puerto (tokens en `sessionStorage`, nueva contraseña, TOTP, mostrar la contraseña, recuperarla por email), registro con un toque, formulario rápido, lista del mes, gestión de plantillas, `<dialog>` nativo, aviso accesible con Deshacer.
- **Tests:** backend 434 unitarios, 251 de integración y 117 de contrato; frontend 162 (con una API falsa en memoria). E2E: `probar-api-transacciones.sh` (0 fallos, con `WEB_ORIGEN`) y `probar-api-plantillas.sh` (40/40 dos veces, con el doble toque a la vez).
- **ADRs:** 0005 (decidido), 0012, 0013 y 0014 nuevos; 0001, 0008 y 0011 actualizados.
- **Revisores:**
  - Seguridad: sin bloqueantes. Aplicadas: caracteres invisibles como escapes (y LRM, RLM, ALM, U+200B y U+FEFF), ESLint con `window.localStorage`, test de que plantillas solo escribe `TEMPLATE#`. Riesgos aceptados documentados (TLS mínimo, CORS con `localhost`, abuso de "he olvidado mi contraseña").
  - Arquitectura: **un bloqueante (B1)**, corregido y confirmado en una segunda revisión: el envío idempotente cambiaba `id` y clave tras cualquier error (un 409 en curso o un 5xx podían acabar en un movimiento duplicado). Ahora los conserva ante la duda, reintenta el 409 en curso y trata el 409 `conflicto` como hecho. El resto de recomendaciones, aplicadas o en "Pendiente".
- **Decisiones del usuario:** opción A del ADR 0005, tope de 500, tokens en `sessionStorage` (delegadas en Claude); dejar fuera editar movimientos; "Cómo lo recibes" por defecto transferencia en los ingresos; mostrar la contraseña y recuperarla; MFA opcional sin activar.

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

- (Etapa 4) **Diseño entre contextos:** que un contexto *pida* (desde el frontend o con un evento) en vez de escribir ítems de otro mantiene la regla "solo el dueño escribe" sin excepciones. Lo técnico se comparte (`compartido/`); las reglas de negocio se copian con un test que las mantiene iguales.
- (Etapa 4) **IAM no conoce el prefijo de la SK:** `LeadingKeys` solo limita la PK. Que plantillas solo toque `TEMPLATE#` lo garantiza el código, y un test.
- (Etapa 4) **Idempotencia en el cliente:** el `id` y la clave se preparan antes del primer intento y se **conservan ante la duda** (red, 409 en curso, 5xx, 400: la API no guarda los errores). Solo se cambian cuando están gastados (éxito, 422, 409 `conflicto`). Un doble toque tiene dos defensas: el botón desactivado y la promesa compartida en vuelo.
- (Etapa 4) **S3 + CloudFront:** bucket privado con OAC y política con `AWS:SourceArn`; el certificado `*.cloudfront.net` da HTTPS sin dominio propio; `immutable` para los archivos con *hash* y `no-cache` para `index.html`; las cabeceras de seguridad, en una política de respuesta (CSP, HSTS...). Una distribución tarda unos minutos en existir en DNS.
- (Etapa 4) **CSP en una SPA estática:** `script-src 'self'` basta si el origen solo sirve nuestros archivos; Trusted Types funciona con React 19 y Amplify (comprobado en Safari 26+, que lo aplica).
- (Etapa 4) **React:** dos formularios en la misma posición de un `? :` comparten sus `<input>` si no llevan `key`; poner estado de "cargando" dentro de un efecto pinta dos veces (mejor derivarlo); los tests con Testing Library pintan tras cada evento, así que un doble clic no prueba una guarda que actúa antes de pintar.
- (Etapa 4) **Herramientas:** TypeScript 7 aún no lo admiten typescript-eslint ni openapi-typescript (5.9); `ignore-scripts` en `.npmrc`; jsdom no implementa `<dialog>`; `update-user-pool` y `update-api --cors-configuration` **sustituyen** toda la configuración (leerla antes y comparar con un `diff`); la terminal del usuario es zsh (`read -r "VAR?Texto: "`).
- (Etapa 4) **Pruebas de mutación** encontraron tests que no protegían nada (el doble toque en la pantalla, la regla de 40 caracteres de las etiquetas) y una revisión independiente encontró un fallo de diseño que los tests no veían (B1): revisar con ojos ajenos sirve.
- (Etapa 5) **DynamoDB Streams y el outbox:** el `eventID` de un registro no cambia entre reintentos, así que sirve como `idEvento` y un consumidor puede deduplicar. Con `ReportBatchItemFailures` se devuelve el **primer** registro que falló y Lambda reintenta desde él; en un stream no se puede "saltar" uno sin desordenar el shard. `PutEvents` responde 200 aunque rechace entradas (`FailedEntryCount`).
- (Etapa 5) **moto** entrega los eventos de una regla de EventBridge a una cola SQS y tiene el stream de la tabla: se puede probar outbox → bus de punta a punta sin AWS. boto3 convierte `ApproximateCreationDateTime` en `datetime`, pero Lambda lo entrega en segundos.
- (Etapa 5) `TypeDeserializer` acepta `{"N": "texto"}` y devuelve `Decimal('NaN')`: no valida los números; lo hace después el adaptador que lee el ítem.
- (Etapa 5) **Proyecciones con eventos desordenados:** una copia por movimiento con `versionTx` (escribir solo si es más nueva) y **lápidas** al borrar (para que un alta atrasada no resucite lo borrado) hacen que el orden de llegada no importe; recalcular **siempre**, aunque la copia no cambie, cubre que la Lambda muera entre la copia y el recálculo. El bloqueo optimista del resumen evita que dos recálculos simultáneos dejen el viejo.
- (Etapa 5) Un test de comportamiento no puede ver `ConsistentRead` en moto (siempre es consistente): se comprueba lo que se envía, con el evento `provide-client-params` de botocore.
- (Etapa 5) **El cliente de un recurso no es un cliente normal:** `tabla.meta.client` (de `boto3.resource(...).Table`) convierte otra vez los tipos de Python a DynamoDB, así que un `{"S": ...}` acaba siendo un mapa (`Type mismatch ... expected: S actual: M`). Para el formato `{"S": ...}`, un `boto3.client("dynamodb")` propio.
- (Etapa 5) **zsh y los dos puntos:** en zsh, `$VAR:t`, `:r`, `:e`, `:h` y `:l` son **modificadores** (cola, raíz, extensión...): `"$CUENTA:table/x"` deja `…CUENTAable/x` y `"$CUENTA:event-bus"` deja la cuenta **vacía**. Access Analyzer lo detectó (`MISSING_ARN_FIELD`, `INVALID_ARN_ACCOUNT`). Siempre `${VAR}:`. Tampoco `${4:+--opcion "${4}"}` da dos palabras en zsh: escribir el comando entero.
- (Etapa 5) **JMESPath:** lo que va entre comillas invertidas es JSON, así que `` ` ` `` no es un espacio: `join(` `, ...)` pegó los valores. Para varios valores, una lista y `--output text`.
- (Etapa 5) **Las pruebas E2E dejan rastro en las proyecciones:** desde que hay eventos, borrar la transacción de prueba no basta; las copias, lápidas, etiquetas y resúmenes de la usuaria de prueba se borran aparte, después de esperar a que lleguen los eventos del borrado (si no, un proyector vuelve a escribir el resumen).
- (Etapa 5) **El guardián** también analiza el texto de un heredoc de Python que contenga `aws` partido con `\`: para editar scripts con comandos `aws`, la herramienta de edición.
- (Etapa 5) **Ver la pantalla encuentra lo que los tests no:** un `<svg width="100%">` dentro de una columna `1fr` tiene un ancho mínimo de 300 px y saca la página del móvil (`minmax(0, 1fr)` lo arregla). Chrome sin interfaz tiene un ancho mínimo de ventana: para probar 360 px, meter la página en un contenedor de ese ancho.

## Pendiente
- **De la etapa 4 (abiertos):**
  - **Editar un movimiento** desde la lista (fuera de la etapa por decisión del usuario).
  - **MFA:** la pantalla de activación y el reto TOTP existen y tienen tests, pero no se han probado contra Cognito: el propietario no quiere activarlo aún. Probarlo cuando alguien lo active.
  - Si caduca una invitación (3 días): `admin-create-user --message-action RESEND`.
- **CSP (revisión de seguridad de la etapa 4, R2):** añadir `trusted-types 'none'` a la política de cabeceras, tras comprobar en Safari y Chrome que ni React ni Amplify crean ninguna política de Trusted Types. Si Amplify crea una, `trusted-types <nombre>`.
- **Frontend (revisión de seguridad de la etapa 4):** `esErrorDeRed` toma cualquier `TypeError` por un fallo de red; un fallo de programación de ese tipo acabaría en reintentos (inocuos, con la misma clave, pero esconden el error). Marcar los errores que salen de `fetch`.
- **API (etapa 5, C3):** ninguna ruta envía `Cache-Control`. Valorar `Cache-Control: no-store` en todas las respuestas con datos de la persona (transacciones, plantillas, informes), para que no queden en la caché del navegador ni de un proxy.
- **CORS (R4 de seguridad):** valorar quitar `http://localhost:5173` de `AllowOrigins` cuando no se desarrolle (riesgo aceptado en el ADR 0014).
- **Cada servicio de AWS nuevo:** añadir su `mypy_boto3_<servicio>` a `banned-api`, con los imports dentro de `if TYPE_CHECKING:`.
- **Etapa 5 (en curso), decidido en el bloque 0 (2026-12-06):**
  - ~~Contador `usos`~~ → **ADR 0018** (marcas `USOPLANTILLA#` con `versionTx` y contador `CONTEOUSOS#` recalculado; se implementa en la etapa 6).
  - ~~Upcasters de ítems de otro contexto~~ → **ADR 0015** (traductor público del contexto dueño, importable solo por `plataforma/` y `migraciones/`). Migraciones como excepción aceptada en `modelo-datos.md` y ADR 0001/0006.
  - ~~`correlationId` en los eventos~~ → **ADR 0015** (atributo opcional en el `TX#`, sin upcaster; en un `REMOVE`, el de la última escritura).
  - ~~Publicador: permiso solo sobre el stream y sin imágenes en los logs~~ → **ADR 0015**, a cumplir al crear el rol (bloque D).
- **Etapa 5 (en curso), aún por hacer:**
  - ~~Los contratos de los eventos de transacción, con `origen` y `origenId` desde la v1~~ → **bloque A hecho** (`contratos/eventos/`, `tests/contratos/test_eventos.py`, 64 tests con 8 mutaciones detectadas). `ResumenMensualRecalculado` pasa al bloque C.
  - **Bloque B hecho (código y tests, sin AWS todavía):** `correlationId` en el repositorio de transacciones; traductor público `contextos/transacciones/publicacion/`; publicador en `backend/plataforma/publicador/` (caso de uso, adaptador de EventBridge, lectura del stream, handler con `batchItemFailures`); test de fronteras; `empaquetar-lambda.sh plataforma`. 13 mutaciones detectadas. Dependencias de desarrollo: `mypy-boto3-events`, `mypy-boto3-sqs` y `moto[events,sqs]` (el bloqueo subió además `cryptography` 51.0.1, `idna` 3.21, `pydantic-settings` 2.16.4 y `xmltodict` 1.0.6).
  - **Bloque C1 hecho (código y tests, sin AWS):** ADR 0017; contexto `informes` (dominio, `ProyectarTransaccion`, `RecalcularResumenDelMes` con bloqueo optimista, copias `INFTX#` con `versionTx` y lápidas, `SUMMARY#` con `correlationId`); handler `proyector_resumen`; contrato `ResumenMensualRecalculado.v1` y traductor de informes en el publicador; prueba de punta a punta con moto (transacciones → stream → publicador → bus → proyector → resumen → publicador). Las 24 permutaciones de un historial dan el mismo resumen. 20 mutaciones detectadas.
  - **Bloque C2 hecho (código y tests, sin AWS):** índice `TAG#` (`ActualizarIndiceDeEtiquetas`, adaptador con `versionTx` y lápidas, handler `proyector_etiquetas`); las etiquetas se validan en el borde (van dentro de la clave). Todas las permutaciones de quitar y volver a poner una etiqueta, con y sin borrado, acaban igual. 8 de 9 mutaciones detectadas; la otra es equivalente (lápida con la versión de `antes` o de `despues`: las dos son correctas).
  - **Bloque C3 hecho (código y tests, sin AWS):** contrato de `GET /v1/informes/resumen` y `/evolucion` (`hasta` obligatorio), casos de uso de lectura y handler `informes/entrada/api.py`; pantalla **Resumen** en la web (tasa de ahorro, cifras, barras ordenadas, columnas de ingresos y gastos, línea de la tasa y tabla), con la paleta validada por la skill de dataviz en claro y oscuro y comprobada con capturas a 360 px (encontraron que la página se salía del móvil: un `<svg>` al 100 % en una columna `1fr`).
  - **Bloque C4 hecho:** migración `0002_rellenar_informes` (lee los `TX#` con el traductor de transacciones y la validación de informes, escribe copias y etiquetas y recalcula cada mes una vez; idempotente: ejecutarla dos veces no cambia ni un byte). `migrar.sh`/`python -m migraciones`: comprobación de `CUENTA_AWS_ESPERADA` (variable de la terminal, nunca en el repositorio), confirmación `[s/N]` antes de aplicar, la causa de un fallo solo por su tipo, y un test de que importar las migraciones no usa AWS. **Se ejecuta en el bloque D, después de desplegar los proyectores.**
  - **Bloque D hecho (AWS, 2026-12-07):** transacciones desplegada con `correlationId`; bus `finanzas-eventos`; proyectores de resumen y etiquetas (regla, destino con DLQ, invocación asíncrona con destino de fallos); publicador con su mapeo de Streams (`e6df3c79-…`, 2 filtros, bisect, `ReportBatchItemFailures`); API de informes (2 rutas con authorizer); migración 0002 aplicada por el usuario (la tabla no tenía transacciones); web con la pantalla Resumen. **E2E `probar-eventos.sh`: 0 fallos** (todos los criterios de la etapa); regresión de transacciones y plantillas: 0 fallos. Todo en `registro-recursos.md` y `comandos/etapa-5.sh`.
  - **Falta para cerrar:** commits del bloque D (los hace el usuario) y `/cerrar-etapa` (revisores, PR).
  - Cada Lambda nueva que use idempotencia: su propio prefijo fijo (`key_prefix`) y su `LeadingKeys` en `finanzas-idempotencia`.
  - Los techos de capacidad ya están puestos (etapa 2). Revisar si bastan cuando el stream empiece a generar escrituras.
  - ~~`make lint`: `plataforma/` en las reglas TID251 y `mypy_boto3_events`/`mypy_boto3_sqs` en `banned-api`~~ → hecho en el bloque B.
  - **(Lo edita el usuario)** añadir `backend/plataforma/` a la estructura de CLAUDE.md, sección 5, y su excepción de importación en la 3.2 (ADR 0015).
- **Antes de la primera migración que reescriba datos:** ~~comprobar la cuenta esperada y pedir `[s/N]` (R1)~~ hecho en la etapa 5 (C4); exigir una copia (`create-backup`) en las migraciones que reescriben, p. ej. `REESCRIBE_DATOS = True` + `--copia <arn>` (seguridad, R2); ~~que sus errores no incluyan ítems, importes ni `sub`; una migración no hace nada al importarse~~ (hecho en C4).
- **Antes de la etapa 6 (importación):** IDs deterministas reutilizados tras un borrado: informes ocultaría la transacción recreada durante 30 días (ADR 0017, "Limitación conocida"). Decidir una clave de orden que no se reinicie.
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

## Etapa 5: en curso (Eventos y resumen mensual)
Rama `etapa/05-eventos`, creada desde `main` con el PR #5 fusionado.

**Decisiones del usuario (delegadas en Claude):**
- **D1, opción A:** informes **no lee `TX#`** (CLAUDE.md 3.2 sin excepciones). Mantiene su propio modelo de lectura: copias mínimas `INFTX#<YYYY-MM>#<id>` (importe, tipo, categoría, método, naturaleza, `versionTx`) escritas desde los eventos con la condición "`versionTx` mayor que la guardada", y lápidas con TTL al borrar. El resumen se recalcula desde esas copias. Descartada: excepción de solo lectura sobre `TX#` (acopla informes al formato y a los upcasters de transacciones y no resuelve el desorden).
- **D2:** el contador `usos` de las plantillas se decide en el ADR 0018, pero **se implementa en la etapa 6**. Al escribir el ADR se cambió la mecánica propuesta (`ADD` deduplicado con `EVENTO#`) por la del modelo de lectura de D1 (marcas `USOPLANTILLA#` con `versionTx` y lápidas, y contador `CONTEOUSOS#` recalculado), porque CLAUDE.md 3.5 prohíbe incrementar proyecciones sin excepciones.

**Plan:**
- **0. Decisiones pendientes:** un único publicador en `backend/plataforma/`; cada contexto dueño expone un traductor público ítem → evento (`contextos/<x>/publicacion/`, con sus upcasters), importable solo desde `plataforma/` y `migraciones/` (lo vigila un test). `correlationId` guardado por transacciones en cada escritura (atributo opcional; si falta, el `eventID` del stream; en un `REMOVE`, el de la última escritura). `idEvento` = `eventID` del registro del stream. `modelo-datos.md`: las migraciones son una excepción aceptada a "solo el dueño escribe".
- **A. Contratos:** `TransaccionRegistrada`, `TransaccionModificada`, `TransaccionEliminada` y `ResumenMensualRecalculado` v1 (con `origen`/`origenId`) y sus tests de contrato.
- **B. Publicador:** traductores, caso de uso (`PutEvents` de 10 en 10, fallos parciales como `batchItemFailures`), handler de Streams sin imágenes en los logs.
- **C. Informes:** dominio (tasa de ahorro, resumen, evolución); `proyector-resumen` (copia condicional; si no cambia, nada; recálculo con bloqueo optimista del `SUMMARY` y sin escribir si el resultado es igual); `proyector-etiquetas` (`TAG#` con versión y lápidas); API `GET /v1/informes/resumen?mes=` y `/evolucion?meses=6`; migración 0002 de relleno (con comprobación de la cuenta y `[s/N]` en `migrar.sh`).
- **D. AWS** (con confirmación): bus `finanzas-eventos`; `finanzas-publicador-eventos` (rol, logs, DLQ SQS, mapeo de Streams con 2 filtros, reintentos limitados, bisect, `ReportBatchItemFailures`, destino de fallos, `MetricsConfig`); `finanzas-proyector-resumen` y `finanzas-proyector-etiquetas` (rol, logs, regla, destino con `RetryPolicy` y DLQ, cola con política, `add-permission`, invocación asíncrona); `finanzas-informes-api` (rol de solo lectura, integración, 2 rutas con authorizer, permiso); pantalla "Resumen" en la web.
- **E. E2E** (`scripts/probar-eventos.sh`): registrar, editar y borrar actualiza el resumen; mover de mes actualiza los dos; reenviar el mismo evento no cambia nada; un `TAG#` no invoca al publicador (métricas del mapeo).
- **ADRs:** 0015 (publicación), 0016 (consumo: reintentos, DLQ, orden e idempotencia), 0017 (contexto informes), 0018 (contador `usos`); actualizar 0001, 0006 y `modelo-datos.md`.
