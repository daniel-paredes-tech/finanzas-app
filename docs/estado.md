# Estado del proyecto

- **Etapa actual:** 8, Tickets con IA (**en curso** desde el 09/12/2026, rama `etapa/08-tickets-ia`; plan en "Etapa 8: plan aprobado")
- **Última etapa cerrada:** 7, Presupuestos y recurrentes (09/12/2026, PR #8 fusionado en `main`)
- **API:** `https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com` · **exige el access token de Cognito** en las 25 rutas (transacciones, plantillas, informes, importaciones, presupuestos y recurrentes, ADR 0011) · tema SNS `finanzas-avisos` (emails de presupuestos, filtro por persona) · EventBridge Scheduler `finanzas-app/finanzas-ejecutor-recurrentes` (06:00 Europe/Madrid) · cupo diario por persona y throttling por ruta (ADR 0019) · bucket `finanzas-importaciones-48109cfd` · bus `finanzas-eventos` · User Pool `eu-south-2_EVKzVxutg`, cliente web `36jurarn0e47hgdkc05t0igvbm`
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

## Etapa 5: qué quedó hecho
- **Flujo de eventos en AWS:** transacciones guarda el `correlationId`; el stream de `finanzas-datos` → `finanzas-publicador-eventos` (mapeo `e6df3c79-…` con 2 filtros, bisect y `ReportBatchItemFailures`) → bus `finanzas-eventos` → reglas → `finanzas-proyector-resumen` y `finanzas-proyector-etiquetas` (con DLQ e invocación asíncrona con destino de fallos). API `GET /v1/informes/resumen` y `/evolucion` (`finanzas-informes-api`). Web con la pantalla **Resumen**.
- **Diseño (ADRs 0015 a 0018):**
  - un solo publicador en `backend/plataforma/` con el traductor público de cada contexto (`publicacion/`, la única puerta entre contextos, vigilada por un test);
  - informes **no lee `TX#`**: tiene su modelo de lectura (copias `INFTX#` con `versionTx` y lápidas) y **recalcula** el resumen con bloqueo optimista, sin escribir si no cambia;
  - consumidores naturalmente idempotentes y tolerantes al desorden, sin `EVENTO#`;
  - contador `usos` decidido para la etapa 6.
- **Contratos:** `TransaccionRegistrada`, `TransaccionModificada`, `TransaccionEliminada` y `ResumenMensualRecalculado` v1, sin `nota` y con el `detail` cerrado.
- **Migraciones:** 0002 rellena informes (aplicada; la tabla no tenía transacciones); `migrar.sh` comprueba `CUENTA_AWS_ESPERADA` y pide `[s/N]`.
- **Tests:** backend 654 unitarios, 364 de integración y 232 de contrato; frontend 181. Unas 70 pruebas de mutación entre todos los bloques. E2E `probar-eventos.sh`: 0 fallos (regresión de transacciones y plantillas: 0 fallos).
- **Revisores:** seguridad sin bloqueantes; arquitectura con un bloqueante (**B1**: el relleno no recupera borrados perdidos), resuelto documentándolo y dejando la reconciliación pendiente. Recomendaciones aplicadas y redesplegadas.
- **Decisiones del usuario (delegadas en Claude):** D1 (modelo de lectura propio) y D2 (contador `usos` en la etapa 6).

## Etapa 6: qué quedó hecho
- **A. Protección frente a abuso y coste (objetivo prioritario, ADR 0019):** throttling por ruta (escrituras 1 rps / ráfaga 5, lecturas 5 / 10); cupo diario por persona en las cuatro APIs (300 escrituras y 3000 lecturas, 429 `cupo-agotado` con `Retry-After`); 10 alarmas gratuitas a SNS `finanzas-alarmas`; Cost Anomaly Detection; acción de Budgets que adjunta `finanzas-cortar-app` (Deny) a los 11 roles a 10 $; `apagar-app.sh` / `encender-app.sh` (endpoint, notificación de S3 y mapeo de la cola). Medido: el throttling no frena los 401 sin token; con el endpoint apagado, 404 sin logs ni `Count`.
- **B. Proyección y comparativa (ADR 0021):** `GET /v1/informes/proyeccion?hoy=` y `/comparativa?mes=`, funciones puras en el dominio, pantallas en Resumen.
- **C. Contador `usos` de plantillas (ADR 0018):** marcas `USOPLANTILLA#` y contador recalculado `CONTEOUSOS#`; se muestra y no cambia el orden (decisión C1).
- **D. Importación de CSV (ADR 0020):** contexto `importacion` (API con presigned POST de 1 MB y 5 min, procesador S3 con 500 filas máximo y 3 importaciones al día, proyector de huellas para "posibles duplicadas", traductor del outbox `SOLICITUDTX#`) y consumidor `finanzas-solicitudes-transacciones` detrás de SQS (`MaximumConcurrency` 2, 0,5 s entre creaciones). CSV propio "como lo abre Excel en España" (decisión D5). 500 filas en unos 3 minutos sin throttling de DynamoDB.
- **Revisores:** primera pasada con 3 bloqueantes (A-B1 duplicado al mover una importada y repetir; A-B2 adaptadores sin upcasters; S-B1 dos procesos de la misma importación con otro archivo), corregidos (guarda `TXID#`, cadenas de upcasters, ETag + `If-Match`) y confirmados en una segunda pasada sin bloqueantes. Recomendaciones aplicadas o en "Pendiente".
- **Tests:** backend 931 unitarios, 515 de integración y 276 de contrato; frontend 201. Las 7 E2E (`probar-cupo`, `-api-transacciones`, `-api-plantillas`, `-eventos`, `-proyeccion`, `-usos`, `-importacion`) con 0 fallos y la tabla a 0.
- **Decisiones del usuario:** D1 a D6 (ver ADRs 0019 a 0021); el resumen de cierre lleva ~100 palabras más sobre cómo se haría la protección con más presupuesto.

## Etapa 7: qué quedó hecho
- **A. Presupuestos (ADR 0022):** contexto `presupuestos`. API por categoría (`PUT` crea con `If-None-Match: *` y cambia con `If-Match`), consumidor de `ResumenMensualRecalculado` que **marca antes de enviar** (`AVISOPRES#<categoria>#<YYYY-MM>`, no `ultimoAvisoMes` en el presupuesto) y deshace la marca si SNS falla. Email por un tema SNS `finanzas-avisos` con una *filter policy* por `usuarioId`; suscripción del propietario confirmada. Solo se avisa del mes en curso o posteriores.
- **B. Recurrentes (ADR 0023):** contexto `recurrentes`. API con idempotencia y `If-Match`; ejecutor diario con **EventBridge Scheduler** (06:00 Europe/Madrid, entrada con la hora programada); marca condicional `ultimoMesGenerado < :mes`, `diaDelMes = :dia`, `creadoEn <= :hasta` que sube `version`; traductor del outbox que solo emite si cambia la marca; meses cortos (el 31, el 30/11). Fecha peninsular sin `zoneinfo` (`compartido/hora_peninsular.py`).
- **C. Frontend:** pantallas Presupuestos (`<meter>` con cifras en texto) y Recurrentes; **extra:** tema de color verde, rosa o azul en el dispositivo, con la única excepción a `localStorage` (enmienda del ADR 0013).
- **D.** Alarma de colas de fallidos no creada (10 gratuitas). Concurrencia de Lambda: Service Quotas no acepta menos de 1.000; se deja así por ahora (decisión del usuario).
- **Revisores:** arquitectura (B1: el ejecutor sin `OnFailure` perdía el día si fallaba) y seguridad (B1: la comprobación de los filtros de SNS no existía; R1: una ejecución manual podía generar recurrentes que aún no existían ese día). Corregidos y **probados en AWS** (un evento malo asíncrono acabó en la cola de fallidos tras 3 intentos). Recomendaciones aplicadas o documentadas.
- **Tests:** backend 1.098 unitarios, 645 de integración y 324 de contrato; frontend 244. E2E `probar-presupuestos` y `probar-recurrentes` con 0 fallos; un único email recibido por el usuario. Recursos: 13 etiquetados, 5 roles, 9 rutas y la programación, todos en el registro.
- **Decisiones del usuario:** D1 a D7 (ADR 0022 y 0023), tema de color en el dispositivo y excepción acotada a `localStorage`, concurrencia sin pedir por ahora.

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
- (Etapa 6) **Coste y abuso:** el throttling de API Gateway es por cuenta y ruta, no por persona, y se aplica **después** del authorizer: no frena los 401 sin token. El cupo por persona necesita estado (un contador con TTL y `ADD` condicional). La única barrera total y gratis es apagar el endpoint. Un Deny de Budgets llega tarde (la facturación va con horas de retraso) y no evita cobrar invocaciones.
- (Etapa 6) **Unicidad en DynamoDB:** si la clave lleva un atributo que puede cambiar (la fecha en la SK), `attribute_not_exists` no impide duplicar tras moverlo. Se impone con un **ítem guarda** de clave estable (`TXID#<id>`) en la misma `TransactWriteItems`.
- (Etapa 6) **Presigned POST:** fija clave y tamaño (`content-length-range`), pero deja subir **varias veces** mientras no caduca. El ETag del evento de S3 identifica la versión: reservar con él y leer con `If-Match` (412 si cambió) evita mezclar archivos. Sin `s3:ListBucket`, S3 responde 403 (no 404) a una clave que no existe; moto da 404.
- (Etapa 6) **SQS → Lambda:** `MaximumConcurrency` (mínimo 2) limita la ráfaga sin reservar concurrencia, que la cuenta (10) no permite. Un Deny de `sqs:ReceiveMessage` también para el mapeo.
- (Etapa 6) **Revisar con ojos ajenos** volvió a encontrar fallos de diseño (A-B1, S-B1) que 1400 tests en verde no veían: los tests prueban lo que se ha pensado; la revisión, lo que no.
- (Etapa 6) `printf` con locale español escribe `7,0` y rompe comparaciones numéricas (`LC_NUMERIC=C`). El guardián analiza también los heredocs: para scripts con `aws`, la herramienta de edición.

- (Etapa 7) **EventBridge Scheduler frente a una regla cron:** admite zona horaria (aplica el cambio de hora) y solo admite etiquetas en los **grupos** de programaciones. Invoca Lambda de forma **asíncrona**: sus reintentos y su DLQ cubren la **entrega**; los fallos de la **función** necesitan un destino `OnFailure` de Lambda. Con `<aws.scheduler.scheduled-time>` el ejecutor sabe qué día tocaba aunque el reintento llegue tarde.
- (Etapa 7) **Efectos externos que no se pueden deshacer (un email):** marcar con una escritura condicional **antes** y deshacer la marca si el envío falla. Siempre queda un hueco pequeño en algún sentido (perder uno o, con SNS estándar, mandar dos): hay que elegir cuál y escribirlo.
- (Etapa 7) **SNS con varias personas:** un tema y una *filter policy* por suscripción; una suscripción sin filtro lo recibe todo, así que se comprueba en la E2E. El asunto del email debe ser ASCII. No admite dos suscripciones del mismo email en un tema. Un cambio de filtro tarda hasta 15 minutos.
- (Etapa 7) **Service Quotas** solo acepta pedir **por encima** del valor por defecto (1.000 en concurrencia de Lambda), aunque la cuenta nueva tenga 10.
- (Etapa 7) **Una fecha que alguien puede elegir es una entrada que validar:** la invocación manual del ejecutor necesitaba "no posterior a hoy" y "solo recurrentes que ya existían ese día". Un GSI es de lectura eventual: las condiciones se repiten sobre el ítem real.
- (Etapa 7) zsh: `$A:rule` aplica el modificador `:r`; con llaves, `${A}:rule`. El guardián da falsos positivos con paréntesis entre comillas (`cron(...)`) y con `$((...))` o `$(...)` anidadas: `--cli-input-json` lo evita.

## Etapa 8: plan aprobado (09/12/2026)
- **Decisiones del usuario:**
  - **D1:** sin concurrencia reservada (la cuenta tiene 10 y no se puede reservar). Coste acotado con S3 → SQS → Lambda con `MaximumConcurrency = 2` y el cupo diario. **(Lo edita el usuario)** CLAUDE.md, sección 4 "Coste": cambiar "concurrencia reservada 2" por esta protección.
  - **D2:** el ticket se confirma desde el frontend con `POST /v1/transacciones` (`origen = TICKET`, `origenId` = id del ticket); tickets consume `TransaccionRegistrada` y pasa a `CONFIRMADO` de forma condicional. `POST /v1/tickets/{id}/confirmar` desaparece y se añade `POST /v1/tickets/{id}/descartar` (`If-Match`).
  - **D3:** probar `eu.anthropic.claude-haiku-5-5` y `eu.amazon.nova-2-lite-v1:0` con un ticket inventado y elegir (preferencia Haiku si el plan gratuito lo permite).
  - Cupo: 10 fotos por persona y día.
- **Pasos:**
  1. [x] Comprobaciones (10/12/2026): registro de invocaciones **desactivado** (sin configuración); perfiles `eu.` de Haiku 5.5 y Nova 2 Lite `ACTIVE`, destinos eu-north-1, eu-west-3, eu-south-1, eu-south-2, eu-west-1 y eu-central-1. **Haiku 5.5: cuota de 0 tokens/min en la cuenta** (defecto 10 M, `L-47520EB7`), también tras la verificación → **D3 = Nova 2 Lite** (8 M tokens/min, 200 peticiones/min). La primera invocación dio `AccessDeniedException` "account is currently being verified" (verificación de la cuenta en el primer uso de Bedrock, menos de 2 h). Prueba con un ticket inventado: el modelo leyó 05/12/2026 como 12 de mayo y devolvió el total con coma → el esquema pide **fecha y total tal como están impresos** y los convierte el dominio; con ese esquema, todo correcto (unos 1.600 tokens, 1,3 s). **Repetido el 10/12/2026 tras el paso 3:** mismas comprobaciones (registro desactivado, perfil `ACTIVE` con los 6 destinos, Haiku sigue a 0) y el adaptador real `ExtractorBedrock` + `interpretar` contra Bedrock con el ticket inventado: 1,8 s, 5 de diciembre y 1.579 céntimos.
  2. [x] Contratos: rutas de tickets en `openapi.yaml`, `TICKET` admitido en `POST /v1/transacciones`, esquema de la salida de la IA.
  3. [x] (10/12/2026) Contexto `tickets` completo con tests (dominio, casos de uso, adaptadores DynamoDB, S3 y Bedrock, y los tres handlers) y transacciones admite `TICKET` con `id = origenId`. Decisiones al escribirlo (para los ADR 0024 y 0025): descartar = `DELETE` (borra también la foto); `GET /v1/tickets` sin filtro; cupo 429 por día UTC; la IA copia fecha y total **tal como están impresos** y los interpreta el dominio (día/mes/año; decimal = separador seguido de 2 cifras; sin decimales, solo el punto separa miles); el esquema de la IA va copiado en `infraestructura/esquema_de_extraccion.py` (el zip solo lleva `backend/`) y se valida con un validador mínimo (sin `jsonschema`, ADR 0010), ambos vigilados por tests de contrato; `finanzas-tickets-eventos` la invoca EventBridge directamente (como el contador de plantillas: reintentos y cola de fallidos), sin cola intermedia; `boto3-stubs[bedrock-runtime]` añadido (el bloqueo subió también `lazy-object-proxy` 1.13.1 y `xmltodict` 1.1.1, solo de desarrollo). Plan original del paso: entidad y transiciones, `DatosExtraidos`, cupo; casos de uso `PedirUrlDeSubida`, `ProcesarFoto`, `ListarTickets`, `ObtenerTicket`, `DescartarTicket`, `MarcarConfirmado`; adaptadores Bedrock (Converse con herramienta forzada y validación), DynamoDB y URL prefirmada POST (tamaño y tipo). `mypy_boto3_bedrock_runtime` en `banned-api`; `key_prefix` propio.
  4. [x] (10/12/2026) AWS creado, comprobado y registrado (30 + 2 filas en `registro-recursos.md`, comandos en `docs/comandos/etapa-8.sh`): bucket `finanzas-tickets-340cec2e`; colas `finanzas-tickets-subidos` y `-fallidos` y la notificación; 3 grupos de logs y 3 roles (Access Analyzer y simulador: Bedrock solo por el perfil `eu.`); Lambdas `finanzas-tickets-api` (integración `r9php1s`, 4 rutas JWT, throttling), `finanzas-procesador-tickets` (mapeo `b928500d-…`, `MaximumConcurrency=2`) y `finanzas-tickets-eventos` (regla, destino, DLQ); transacciones redesplegada (admite `TICKET`); la acción de Budgets cubre los 18 roles; `apagar-app.sh`/`encender-app.sh` paran la cola de fotos (**probarlos, lo ejecuta el usuario**). **Pendiente para el paso 5:** el bucket en `connect-src` de la CSP de CloudFront. Plan original: bucket de tickets (ciclo de vida 30 días, CORS, TLS), colas `finanzas-tickets-subidos` y fallidos, Lambdas `finanzas-tickets-api`, `finanzas-procesador-tickets` y `finanzas-tickets-eventos` con roles, logs, rutas, regla de EventBridge y mapeos. Actualizar `apagar-app.sh` / `encender-app.sh`.
  5. [x] (10/12/2026) Frontend desplegado: vista "Tickets" (cámara trasera, compresión a 1.600 px en JPEG sin EXIF, aviso de privacidad fijo, lista de pendientes, revisión con `FormularioRapido` y `origen = TICKET` con el id del ticket, descartar con `If-Match`, "Rellenar a mano" si falla), `api/tickets.ts` y `api/subidaS3.ts` (común con importación); sin vista previa (no hace falta `blob:` en la CSP). CSP con el bucket de tickets en `connect-src`. 258 tests de frontend. Plan original: foto con compresión (sin EXIF), lista de pendientes, revisión y confirmación, consentimiento.
  6. [x] Privacidad en `docs/producto.md` (sección "Tickets": dato personal, sin EXIF, solo la imagen a Bedrock, cualquiera de las 6 regiones UE del perfil, registro de invocaciones desactivado, 30 días, excepción de la cola de fallidos, borrado en la etapa 9).
  7. [x] (10/12/2026) E2E `scripts/probar-tickets.sh`: **0 fallos** en 11 pasos (401 en las 4 rutas e ID token; misma `Idempotency-Key` sin gastar cupo; Bedrock leyó el ticket inventado en 4 a 6 s con la fecha día/mes y 1.579 céntimos; S3 rechaza 2,2 MB con `EntityTooLarge`; aislamiento A/B; `If-Match` antiguo 412 y sin él 428; confirmar → `CONFIRMADO` por evento en 4 s y otra vez 409; `origenId` distinto del id 400; descartar borra el ticket y la foto; 11.ª foto 429 con `Retry-After`; cola de fallidos vacía; logs sin `sub`, total ni comercio). Limpieza comprobada (bucket vacío, usuarios desactivados). Prueba real desde el móvil con un ticket de verdad: **correcta** (el usuario, 10/12/2026). Plan original: E2E `scripts/probar-api-tickets.sh` (idempotencia, 429, 412, aislamiento A/B, archivo grande) y prueba real desde el móvil.
- **ADRs:** escritos 0024 (contexto tickets) y 0025 (extracción con IA); actualizados 0003 (modelo y destinos), 0005 (tickets se confirman por evento) y 0019 (cupo de fotos y los 18 roles de Budgets).
- **Cierre en curso (`/cerrar-etapa`, 10/12/2026), puntos 1 a 6 en verde:**
  - Revisores: seguridad sin bloqueantes; arquitectura con **B1** (confirmar un ticket con otra fecha duplicaba la transacción: faltaba la guarda `TXID#`), **corregido, desplegado y confirmado como resuelto** en una segunda revisión y en la E2E (paso nuevo "otra fecha → 409", 0 fallos). Aplicadas Seg R1 (errores sin la clave de la foto en los logs), Seg R6 y Arch R8; el resto, en "Pendiente".
  - **Hecho en local y SIN desplegar:** la mejora de la segunda revisión (en `_crear_con_guarda`, una cancelación que no es por la condición se propaga como 5xx en vez de 409). Zip listo: `dist/transacciones.zip` (`6mJ1OnBiwNVXHYGXmlvUtRfgjd7Rs/gfe4zaagDiGF8=`). **Mañana:** desplegarlo en `finanzas-transacciones-api` y `finanzas-solicitudes-transacciones` (con confirmación) y comprobarlo.
  - **Sin commitear:** la corrección de B1 y sus tests, los logs sin clave, los ADR 0024/0025 retocados, `modelo-datos.md`, `registro-recursos.md`, `probar-tickets.sh` y este archivo.
  - **Después:** punto 7 de `/cerrar-etapa` (estado de etapa cerrada, commits y pull request propuestos, resumen en `~/Documents/resumen_etapa8.txt`) y punto 8 (resumen para entrevistas).

## Pendiente
- **Revisión del cierre de la etapa 8 (recomendaciones no bloqueantes, para más adelante):**
  - **Seg R2:** borrar la foto en cuanto la IA la ha leído (nadie la vuelve a usar); hoy se queda 30 días. Actualizar `producto.md` y el ADR 0024 si se hace.
  - **Seg R3:** `compartido/texto.py` no bloquea los caracteres de control C1 (`\x80-\x9f`, salvo `\x85`) en textos de una línea. Afecta al comercio leído por la IA y a nombres y notas. Ampliar el rango y añadir un test.
  - **Seg R4:** `leer_clave` y el consumidor de eventos de tickets: exigir que el usuario tenga forma de UUID, como `identidad.py`.
  - **Arch R1:** `crear_con_cupo` da 409 `conflicto` si el `TransactionConflict` es del cupo (dos fotos distintas a la vez): distinguir la posición y reintentar.
  - **Arch R2:** firmar la URL antes de crear el ticket (si la firma fallara, el reintento daría 409 sin URL).
  - **Arch R3:** el contador `RECEIPTQUOTA#` (como `IMPORTCUPO#`) no lleva `schemaVersion` ni fechas: añadirlos o documentar la excepción de los contadores en `modelo-datos.md`.
  - **Arch R4:** `item_ticket.desde_item` no comprueba que `id` coincida con la SK; test "sin `schemaVersion`".
  - **Arch R5:** métrica `LecturasImposibles` por motivo: un `ID_MODELO` mal escrito deja todos los tickets `FALLIDO` sin aviso.
  - **Arch R6:** guardar el `correlationId` de la petición en `RECEIPT#` y usarlo en el procesador; unificar si se registra el id del ticket.
  - **Arch R9:** filtrar de la lista los tickets ya caducados (`expira_en <= ahora`).
  - **Arch R10:** tests de `29/02` (bisiesto y no) y del límite de un año con un 29 de febrero de por medio.
  - **Arch R11 / ADR 0024:** un ticket en `PROCESANDO` sin salida (foto que no llegó o mensaje en fallidos): un plazo (`procesandoDesde`) tras el que la web deje descartarlo.
  - **Segunda revisión de arquitectura (B1 resuelto):** test de que `PLANTILLA` no deja guarda (aplicado, junto con el de `TICKET`); la transacción de la prueba real desde el móvil del 10/12/2026 se creó antes de la corrección y **no tiene guarda `TXID#`** (su ticket ya está `CONFIRMADO`: riesgo nulo; si se quiere, escribir su guarda a mano).
  - **(Lo edita el usuario)** CLAUDE.md, sección 4 "Coste": "concurrencia reservada 2" → `MaximumConcurrency = 2` en el mapeo de la cola (ADR 0025).
- **De la etapa 4 (abiertos):**
  - **Editar un movimiento** desde la lista (fuera de la etapa por decisión del usuario).
  - **MFA:** la pantalla de activación y el reto TOTP existen y tienen tests, pero no se han probado contra Cognito: el propietario no quiere activarlo aún. Probarlo cuando alguien lo active.
  - Si caduca una invitación (3 días): `admin-create-user --message-action RESEND`.
- **CSP (revisión de seguridad de la etapa 4, R2):** añadir `trusted-types 'none'` a la política de cabeceras, tras comprobar en Safari y Chrome que ni React ni Amplify crean ninguna política de Trusted Types. Si Amplify crea una, `trusted-types <nombre>`.
- **Frontend (revisión de seguridad de la etapa 4):** `esErrorDeRed` toma cualquier `TypeError` por un fallo de red; un fallo de programación de ese tipo acabaría en reintentos (inocuos, con la misma clave, pero esconden el error). Marcar los errores que salen de `fetch`.
- **API (etapa 5, C3):** ninguna ruta envía `Cache-Control`. Valorar `Cache-Control: no-store` en todas las respuestas con datos de la persona (transacciones, plantillas, informes), para que no queden en la caché del navegador ni de un proxy.
- **CORS (R4 de seguridad):** valorar quitar `http://localhost:5173` de `AllowOrigins` cuando no se desarrolle (riesgo aceptado en el ADR 0014).
- **Cada servicio de AWS nuevo:** añadir su `mypy_boto3_<servicio>` a `banned-api`, con los imports dentro de `if TYPE_CHECKING:`.
- **De la etapa 5 (abiertos):**
  - ~~**Contador `usos` de las plantillas** (ADR 0018)~~: hecho en la etapa 6.
  - Cada Lambda nueva que use idempotencia: su propio prefijo fijo (`key_prefix`) y su `LeadingKeys` en `finanzas-idempotencia`.
  - ~~Los techos de capacidad de las tablas y el throttling de la API~~: resuelto en la etapa 6 (ADR 0019).
  - **(Lo edita el usuario)** CLAUDE.md: `backend/plataforma/` en la estructura (sección 5) y la excepción de importación en la 3.2 (solo `plataforma/` y `migraciones/` importan `contextos.<x>.publicacion`, ADR 0015).
- **Antes de la primera migración que reescriba datos:** ~~comprobar la cuenta esperada y pedir `[s/N]` (R1)~~ hecho en la etapa 5 (C4); exigir una copia (`create-backup`) en las migraciones que reescriben, p. ej. `REESCRIBE_DATOS = True` + `--copia <arn>` (seguridad, R2); ~~que sus errores no incluyan ítems, importes ni `sub`; una migración no hace nada al importarse~~ (hecho en C4).
- ~~**Antes de la etapa 6 (importación):**~~ resuelto con la guarda `TXID#` (ADR 0020, E7). IDs deterministas reutilizados tras un borrado: informes ocultaría la transacción recreada durante 30 días (ADR 0017, "Limitación conocida"). Decidir una clave de orden que no se reinicie.
- **Concurrencia de Lambda** (para la etapa 8, **decidido: D1**, `MaximumConcurrency` en lugar de reservar; lo demás sigue abierto): la cuenta tiene **10** de concurrencia de Lambda y Lambda exige dejar siempre 10 sin reservar, así que hoy **no se puede reservar concurrencia** (CLAUDE.md pide 2 en las Lambdas de Bedrock). Pedir el aumento en Service Quotas (`L-B99A9384`, gratis) o decidir otra protección de coste (comprobado el 2026-12-03 con `get-account-settings`). **Etapa 6:** la importación de 500 filas frenó hasta 7 invocaciones asíncronas (reintentadas sin pérdidas) y la limpieza masiva de la prueba, cientos: con más concurrencia desaparecería el riesgo de 503 en la API durante una importación.
- **Etapa 9:** `borrar-usuario.sh` no puede borrar los registros de `finanzas-idempotencia` (su clave es un hash, no se buscan por usuario). Caducan solos en 24 h más el retraso del TTL; ya está explicado en `docs/producto.md`, "Privacidad".
- **Etapa 9 (revisión de seguridad de la etapa 7, R4):** `borrar-usuario.sh` debe dar de baja la suscripción de la persona al tema `finanzas-avisos` (su email vive ahí, no en DynamoDB).
- **Cuando convenga:** un test que falle si el `Logger` se crea con `log_event=True` o el `Tracer` con `capture_response=True` (seguridad, R9; la prohibición ya está en el ADR 0008); test de la paginación del registro de migraciones; capturar en `__main__.py` los errores de AWS y de upcasters (incluida la llamada a STS) con un mensaje claro; renombrar `CadenaDeUpcasters.actualizar` a `a_version_actual`.
- **Revisión de la etapa 3 (cuando convenga):** `"authorizerError":"$context.authorizer.error"` en el formato de los logs de acceso (sin claims); regla TID251 que impida importar `compartido.identidad` desde `dominio/` y `aplicacion/`; **(lo edita el usuario)** añadir `identidad`, `mes`, `etag` y `enteros` a la lista de `compartido/` de CLAUDE.md, sección 5.
- **Recurrentes (ADR 0023), para más adelante:** etiquetas en los recurrentes (copiar la normalización de etiquetas o moverla a `compartido/`); "recurrentes pendientes" en la proyección de informes (D4: hacen falta eventos de recurrentes y una copia en informes); la limitación de cambiar `diaDelMes` a un día ya pasado de un mes sin generar (se recupera con `{"hoy": ...}`).
- **Guardián (lo edita el usuario):** también da falso positivo con `"cron(...)"` y `at(...)` entre comillas (se esquivó con `--cli-input-json`) y con `$((...))` (etapa 7).
- **(Lo edita el usuario) CLAUDE.md 3.5, "Avisos y emails":** cambiar el ejemplo `ultimoAvisoMes` por `AVISOPRES#<categoria>#<YYYY-MM>` (ADR 0022, punto 2).
- **Harness (lo edita el usuario):**
  - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
  - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - El guardián da falsos positivos con `aws`/`git` como palabras sueltas (también entre comillas invertidas dentro de un texto) y con comandos `aws` partidos con `\` en varias líneas. También con un **paréntesis dentro de un texto entre comillas** (`--description "... (etapa 2)"`): lo toma por una subexpresión y corta el comando antes de `--profile` (etapa 2), y con `aws login` entre comillas invertidas dentro de un heredoc. También con la aritmética de la shell (`$((...))`, etapa 2). También con un **`;` dentro de un texto entre comillas** (el mensaje de invitación de Cognito, etapa 3): lo toma por un separador de comandos y corta antes de `--profile`.
- **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
- **Revisión de arquitectura de la etapa 5:**
  - **B1 (resuelto documentándolo):** el relleno (migración 0002) no recupera borrados ni etiquetas quitadas que se pierdan. **Reconciliación pendiente** (una migración 0003 o un script): por usuario y mes, lápida en cada `INFTX#` viva sin `TX#` y en cada `TAG#` que no esté en las etiquetas actuales de su `TX#`, con `versionTx` y `<=`, y recálculo del mes. Hacerla antes de depender de informes para algo que importe, o en cuanto la cola `finanzas-publicador-fallidos` reciba un mensaje.
  - **R2 (opcional):** mover `leer_cambio` de `informes/entrada/` a `informes/aplicacion/` (lo usa también la migración 0002).
- **Revisión de seguridad de la etapa 5:**
  - **Etapa 9:** `borrar-usuario.sh` debe tener en cuenta las colas de fallidos de los proyectores (excepción en `producto.md`, "Privacidad"): como mínimo, avisar si no están vacías; con datos solo de prueba, `purge-queue`.
  - **M4:** sin concurrencia reservada, una ráfaga de eventos (una importación CSV en la etapa 6 o 7) podría dejar sin capacidad a las APIs (429). Reservar 1 o 2 a cada proyector cuando la cuenta lo permita (ver "Antes de la etapa 8").
  - **M5:** la limpieza E2E de informes espera 15 s fijos: si un evento llegara más tarde, quedaría un ítem de prueba (el script imprime el recuento). Valorar una segunda espera y un error si quedan.
- **Revisión de la etapa 6 (recomendaciones no bloqueantes, para más adelante):**
  - **Arch R2:** nombres de atributos poco uniformes entre contextos (`creadaEn`/`creadoEn`, `actualizadaEn`/`actualizadoEn`). Unificarlos solo con una migración y subiendo `schemaVersion`, no a mano.
  - **Arch R3:** `IMPORT#` no lleva `version` (bloqueo optimista). Hoy no hace falta (solo cambia por transiciones condicionales de estado); añadirla si alguna vez se edita.
  - **Arch R4:** una importación que se quede en `PROCESANDO` (la Lambda muere y los reintentos se agotan) no tiene salida: valorar un "plazo" (`procesandoDesde`) tras el que la web la muestre como fallida y se pueda reintentar.
  - **Arch R6:** si se pierde la respuesta de `POST /v1/importaciones/url-subida`, el reintento con otra `Idempotency-Key` da 409 (`ImportacionYaExiste`) y gasta otro cupo con otro id. Valorar devolver la URL de nuevo si la importación sigue esperando el archivo.
  - **Arch R7:** más tests de cambio de fecha en los consumidores de eventos (huellas y usos). La solicitud repetida tras mover ya está cubierta (A-B1).
  - **Sec R3:** validar que el `sub` de la PK es un UUID en los lectores de eventos y de S3 (hoy se confía en que viene de nuestra propia clave o del token).
  - **Sec R4:** el informe de una importación con muchos errores y posibles duplicadas podría acercarse a los 400 KB de un ítem de DynamoDB. Acotar la lista (p. ej. las 100 primeras y un total).
  - **Sec R6:** el CORS del bucket de importaciones admite `http://localhost:5173`, como la API (riesgo aceptado del ADR 0014). Quitarlo cuando no se desarrolle.
  - **Sec R7:** añadir `aws:SourceArn` (la acción de Budgets) a la confianza del rol `finanzas-budgets-accion`, si Budgets lo envía (comprobarlo en la documentación).
  - **Segunda revisión (07/12/2026), sin bloqueantes. Aplicado:** la guarda toma la hora de la transacción (Arch R4), la fila del ADR 0020 (Arch R5), el caso límite documentado en E6 (Arch R3), los docstrings precisados y el lector de `IMPORT#` sin valores en los errores (Sec R1 y R3). Para más adelante:
    - **Arch R1 y R2:** condiciones de `schemaVersion` en las escrituras parciales (`empezar_proceso`, `terminar`: `AND schemaVersion = :actual`) y en las escrituras a ciegas de huellas y marcas de uso (`schemaVersion <= :actual`), para que un código viejo no mezcle ni rebaje un ítem más nuevo. Hoy solo hay v1: hacerlo antes de la primera v2.
    - **Sec R1 (con Arch R4):** una reserva con plazo (`procesandoDesde`) para que un evento duplicado del mismo archivo no procese en paralelo y una importación atascada pueda reintentarse.
  - ~~**Rol del procesador sin `s3:ListBucket`**~~ (segunda revisión de seguridad, R2): aplicado el 08/12/2026 con la aprobación del usuario, solo sobre el bucket de importaciones. Commit en la rama de la etapa 7.
  - **Factura:** a partir del 08/12/2026, comprobar si se cobraron los 401 del experimento del 07/12 (peticiones de HTTP API facturadas frente a `Count`). Cierra el bloque A.
  - **Probar de nuevo** `apagar-app.sh` / `encender-app.sh` (lo ejecuta el usuario): ahora también la notificación de S3 y el mapeo de la cola, con sus comprobaciones.
  - **Sec R8:** inyección de fórmulas en CSV: **no aplica**, la app solo lee CSV y nunca genera uno. Revisarlo si algún día exporta.
- **Colas de fallidos sin alarma (ADR 0016):** valorar una alarma de CloudWatch sobre `ApproximateNumberOfMessagesVisible` de las tres colas `…-fallidos` (con aviso por SNS cuando exista `finanzas-avisos`, etapa 7).
- ~~**Cost Anomaly Detection**~~: hecho en la etapa 6.
- **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.
