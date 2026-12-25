# Estado del proyecto

- **En curso: etapa 10, Terraform por importación** (rama `etapa/10-terraform`, plan aprobado el 23/12/2026, ADR 0038 que sustituye al 0028). Hechos 10.0 (base), 10.1 (datos), 10.2 (Lambdas e IAM), 10.3 (API y Cognito), 10.4 (eventos), 10.5 (web y coste: **importación completa**) y 10.6 (etiquetas y documentación); siguiente, **10.7 Réplica**. Ver "Etapa 10".
- **Proyecto terminado (13/12/2026) y en uso.** Etapas 0 a 9 cerradas; la 10 (Terraform) se descartó (ADR 0028) y se retomó el 23/12/2026 (ADR 0038). Mantenimientos 01 (PR #12), 02 (PR #13), 03, registro con código de invitación (PR #15), y 04, CLAUDE.md por bloques (PR #22). Versión 2 terminada (17/12/2026): mejoras 01 (PR #16), 02 (PR #17 y #18) y 03 (PR #20). Mejora 04, actualización v2.1 (PR #23, 20/12/2026): producción en la `v2.1.0`. Operación diaria: `docs/uso.md`. Los arreglos se trabajan como bloques de mantenimiento (rama `mantenimiento/NN-nombre`) y las mejoras de la versión 2 como bloques de mejora (rama `mejoras/NN-nombre`).
- **Versión 2 terminada** (plan aprobado el 13/12/2026), con las tres mejoras cerradas: **01, agentes** (PR #16 fusionado, 14/12/2026), **02, CI/CD y staging** (14/12/2026: PR #17 y #18 fusionados, `v1.0.0` publicada desde GitHub) y **03, interfaz v2** (17/12/2026: PR #20 fusionado, `v2.0.0` publicada, vuelta atrás a `v1.0.0` ensayada, y PR de cierre desde `mejoras/03-cierre`). Ver "Versión 2".
- **Última mejora cerrada: 06, editar movimientos desde la lista** (22/12/2026, rama `06-mejoras/editar-movimientos`, commits `9710780` y `6e30577`; PR #30 fusionado en `main`, merge `75c046e`; **publicada como `v2.3.0`** el 22/12/2026). Solo frontend: botón Editar en `ListaDelMes`, que abre `FormularioRapido` en modo edición (PUT con `If-Match`, sin `Idempotency-Key`); un 400 se queda en el formulario y un 412/404 lo cierra, avisa y recarga. 6 tests nuevos y `PUT` en `pruebas/apiFalsa.ts`. `make lint test contratos` en verde; E2E en staging superada (`index-DbBSb1L_.js`, `docs/comandos/mejora-06.sh`): importe, fecha a otro mes, 412 con dos pestañas, Cancelar y resumen del mes. Sin recursos nuevos en la nube ni ADR. **Lección:** no pasar `prettier` en un proyecto que no lo usa (reformateó un archivo entero; se restauró con `git show`). Siguiente: candidatos en "Pendiente".
- **Último mantenimiento cerrado: 06, sin subagentes** (22/12/2026: PR #28 fusionado en `main`, merge `46d6386`; cierre en `mantenimiento/06-cierre`, ADR 0037). Claude trabaja solo en el hilo principal, con la eficiencia de tokens como prioridad alta (CLAUDE.md, sección 1) y autorrevisión del diff. En el cierre se arregló el CI que dejó en rojo el PR #28: la fitness function de secretos (FF-24) lee ahora sus patrones de `backend/tests/arquitectura/patrones_secretos.sh` y los tests de contratos del CI ya no exigen el job `harness`. **Lección:** ejecutar `make lint test contratos` también cuando el cambio parece solo de documentación. Siguiente: mejora 06, editar movimientos desde la lista.
- **Último mantenimiento cerrado: 05, el ZIP rehecho por el Mac** (21/12/2026: PR #26 fusionado en `main`, merge `81cd03f`; ver "Mantenimiento 05"). **Falta (usuario):** publicar la `v2.2.0` sobre `81cd03f`.
- **Mejora 05 cerrada: exportar e importar los datos de cada persona** (21/12/2026: PR #25 fusionado en `main`, merge `b1b3650`; ver "Mejora 05"). Backend desplegado a mano (15 + 22 Lambdas, deriva 29 de 29). **Falta (usuario):** publicar la `v2.2.0` sobre `b1b3650` para que el CD lleve la pantalla "Tus datos" a producción (ADR 0032), y exportar su propia cuenta como prueba real. **Antes de 03/2027:** cada persona descarga su archivo (`docs/uso.md`). Siguiente: candidatos en "Pendiente" (los 5 aplazados de la mejora 05, Well-Architected Tool en `eu-west-3`, retirar `TAG#`, aprobar C90).
- **Última etapa cerrada:** 9, Resumen mensual con IA y borrado de datos (13/12/2026, PR #10 fusionado en `main`)
- **API:** `https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com` · **exige el access token de Cognito** en las 29 rutas (transacciones, plantillas, informes, importaciones, presupuestos, recurrentes y tickets, ADR 0011) · tema SNS `finanzas-avisos` (emails de presupuestos y del resumen con IA, filtro por persona) · EventBridge Scheduler `finanzas-app/finanzas-ejecutor-recurrentes` (06:00 Europe/Madrid) y `finanzas-app/finanzas-generador-resumen-ia` (día 1, 08:00; ADR 0026) · cupo diario por persona y throttling por ruta (ADR 0019) · bucket `finanzas-importaciones-48109cfd` · tickets: bucket `finanzas-tickets-340cec2e`, cola `finanzas-tickets-subidos` (mapeo con `MaximumConcurrency=2`), Bedrock `eu.amazon.nova-2-lite-v1:0` (ADR 0024 y 0025) · bus `finanzas-eventos` · User Pool `eu-south-2_EVKzVxutg`, cliente web `36jurarn0e47hgdkc05t0igvbm`
- **Web:** `https://d2p2v3xreq3qqe.cloudfront.net` (producción, **v2.3.0** desde el 22/12/2026 por el CD de la etiqueta, `index-DbBSb1L_.js` e `index-D62SzDha.css`, el mismo build que staging; incluye la pantalla "Tus datos" de la mejora 05, que ya estaba publicada el 21/12/2026 sin etiqueta `v2.2.0`; staging, `https://ds81h50kdlr13.cloudfront.net`, con el mismo build y el distintivo; S3 privado `finanzas-web-79d2d087` + CloudFront `E11JG4XWC1ZG0Q` con OAC; despliegue con `scripts/deploy-frontend.sh`, ADR 0014)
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
  - `finanzas-datos`: PK/SK, GSI1 disperso con proyección `ALL`, bajo demanda, stream `NEW_AND_OLD_IMAGES`, TTL `expiraEn`, protección contra borrado, PITR de 35 días desde el mantenimiento 02 (ADR 0029).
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

## Etapa 8: qué quedó hecho
- **Tickets (ADR 0024):** contexto `tickets` hexagonal. `POST /v1/tickets/url-subida` (presigned POST: clave `<sub>/<id>.jpg`, JPEG, 2 MB, 5 min; cupo de **10 fotos al día** atómico con el ticket, 429 `cupo-agotado`), `GET /v1/tickets` (abiertos), `GET`/`DELETE /v1/tickets/{id}` (`ETag`/`If-Match`; descartar borra también la foto). Estados `PROCESANDO → PENDIENTE | FALLIDO → CONFIRMADO`, transiciones condicionales a la versión.
- **Confirmar (D2):** el cliente registra con `POST /v1/transacciones` (`origen = TICKET`, **id = el del ticket**, con la guarda `TXID#`): confirmar dos veces, también con otra fecha, da 409. `finanzas-tickets-eventos` consume `TransaccionRegistrada` y deja el ticket `CONFIRMADO`.
- **IA (ADR 0025):** Amazon Nova 2 Lite por el perfil `eu.` (Haiku 5.5 con cuota 0). Converse con herramienta forzada y la respuesta revalidada (validador mínimo, esquema copiado y vigilado por tests de contrato). **La IA copia la fecha y el total tal como están impresos y los interpreta el dominio** (el modelo leyó 05/12/2026 como 12 de mayo). Coste acotado con `MaximumConcurrency=2` en el mapeo de la cola (D1, en lugar de la concurrencia reservada), el cupo y el corte de Budgets (18 roles). IAM: Bedrock solo por el perfil `eu.` (`bedrock:InferenceProfileArn`), comprobado con el simulador.
- **Web:** vista "Tickets" (cámara trasera, compresión a 1.600 px en JPEG **sin EXIF**, aviso de privacidad fijo, revisión con el formulario de registro relleno, "Rellenar a mano" si falla). CSP con el bucket en `connect-src`.
- **AWS:** 34 filas en el registro (bucket, 2 colas, 3 Lambdas con sus roles y logs, mapeo, regla, 4 rutas, CSP, Budgets...). `apagar-app.sh`/`encender-app.sh` paran también la cola de fotos.
- **Privacidad:** `docs/producto.md` ("Tickets"): a Bedrock solo la imagen; se procesa en alguna región de la UE del perfil; registro de invocaciones desactivado; foto e ítem 30 días; logs sin `sub` ni datos leídos.
- **Revisores:** seguridad sin bloqueantes (aplicadas R1, errores sin la clave de la foto en los logs, y R6). Arquitectura: **B1** (la transacción de un ticket no escribía la guarda `TXID#`: con otra fecha se duplicaba), corregido con tests que lo reproducían, desplegado y confirmado en una segunda revisión; aplicada también su mejora (una cancelación por otro motivo da 5xx y no 409). El resto, en "Pendiente".
- **Tests:** backend 1.233 unitarios, 731 de integración y 382 de contrato; frontend 258. E2E `scripts/probar-tickets.sh` con 0 fallos (dos veces) y prueba real desde el móvil con un ticket de verdad.
- **Decisiones del usuario:** D1 (sin concurrencia reservada: `MaximumConcurrency`), D2 (confirmar por evento), D3 (Nova 2 Lite tras probar los dos), cupo de 10, los cuatro ajustes del contrato (descartar con `DELETE`, mismo id, lista sin filtro, 429 por día UTC), sin vista previa de la foto y aviso fijo en vez de consentimiento guardado.

## Etapa 9: qué quedó hecho
- **Resumen con IA (ADR 0026):** contexto `resumen_ia` hexagonal. `finanzas-copia-resumen-ia` guarda su copia de cada `ResumenMensualRecalculado` (`RESUMENIACOPIA#`, solo agregados, `versionResumen < :v`, GSI1 `RESUMENIAMES#<mes>`), sin leer los `SUMMARY#` de informes. `finanzas-generador-resumen-ia` (Scheduler, día 1 a las 08:00, `{"programadoPara": ...}`): ¿ya enviado? → la IA redacta → marca `RESUMENIA#` condicional → SNS; si el envío falla se quita la marca, y si es incierto se deja. **La IA comenta y el código pone las cifras**; el puerto no recibe el usuario; comentario revalidado (sin enlaces, dominios, emails, teléfonos ni HTML). Nova 2 Lite por el perfil `eu.`.
- **Borrado (ADR 0027):** `plataforma/borrado` + `scripts/borrar-usuario.sh`, en local. Simula por defecto; con `--confirmar` y `BORRAR`: desactiva la cuenta, da de baja su suscripción (solo la de filtro exacto), borra `<sub>/` en los buckets, ítems por rondas, verificación final a los 5 min y la cuenta lo último. Avisa de colas con mensajes y suscripciones no propias, y dice cuándo repetir la simulación (1 h y 24 h).
- **Corrección de la etapa 7:** el `aws:SourceArn` de la confianza de los roles del Scheduler debe ser el ARN del **grupo**; con el de las programaciones, los recurrentes no se generaron del 09/12 al 13/12 (sin recuperar: datos de prueba). Comprobado con una programación `at(...)`.
- **AWS:** copia y generador con sus roles, logs, colas y configuración asíncrona; regla con destino y DLQ; programación mensual con su rol; corte de Budgets con 20 roles; suscripción de email de prueba (`+prueba`, filtrada a prueba-a). Todo en el registro y en `docs/comandos/etapa-9.sh`.
- **Tests:** backend 1.394 unitarios, 792 de integración y 392 de contrato; frontend 258. E2E `probar-resumen-ia.sh` (un solo envío en dos ejecuciones; email recibido con cifras correctas) y `probar-borrado.sh` (34 ítems en 2 rondas, nada al final) con 0 fallos, **antes** de las correcciones de la revisión. Las correcciones (verificación final del borrado, envío incierto, `programadoPara`...) están desplegadas y probadas con tests, **sin repetir las E2E** (decisión del usuario, para ahorrar).
- **Revisores:** arquitectura, **B1** (el borrado terminaba antes de que llegaran los reintentos), corregido con la verificación final, el aviso de colas de trabajo y la repetición de la simulación; aplicadas también sus R1 a R7. Seguridad sin bloqueantes: aplicadas R1, R4, R5, R9 y parte de R2; R3, R6 y el resto de R2 aceptados en los ADR; R7 descartada (X-Ray no guarda `ExclusiveStartKey`). **Sin segunda pasada de los revisores** tras las correcciones (decisión del usuario).
- **Decisiones del usuario:** D1 a D6 del plan; no recuperar los días perdidos de recurrentes; cerrar sin repetir las pruebas.

## Mantenimiento 01: plan aprobado (13/12/2026)
- [x] **A1** Redesplegar `finanzas-publicador-eventos` con el código actual (`JAJntJBw…`).
- [x] **A2** Alarma `finanzas-scheduler-errores` (`TargetErrorCount`) en lugar de `finanzas-contador-usos-plantillas-fallidos`.
- [x] **A3** Probar `apagar-app.sh` / `encender-app.sh` (lo ejecutó el usuario el 13/12/2026; después, endpoint, notificación de S3, los dos mapeos y las dos programaciones activos).
- [x] **A4** Limpiar este archivo.
- [x] **B1** Privacidad y validación (desplegado en las 20 Lambdas): borrar la foto del ticket en cuanto la IA la ha leído; `Cache-Control: no-store` en las respuestas con datos personales; caracteres de control C1 en `compartido/texto.py`; `sub` con forma de UUID en los lectores de eventos y de S3.
- [x] **B2** (desplegado: 7 Lambdas y la web) Importaciones y tickets atascados en `PROCESANDO`: un plazo (`procesandoDesde`) tras el que la web los muestra como fallidos y se pueden descartar o reintentar.
- B3 y B4 pasan al mantenimiento 02.

## Versión 2 (plan aprobado el 13/12/2026)
Interfaz más moderna, con un tema de color que tiña toda la app, publicada sin cortar el uso, con CI/CD. Decisiones del usuario:
- **Staging**: solo la web (bucket y CloudFront nuevos) contra la misma API.
- **Producción**: con una etiqueta `vX.Y.Z`. Al fusionar en `main` se despliega solo en staging.
- **CI/CD**: CI de todo y CD solo de la web. Las Lambdas siguen a mano.
- **Agentes**: cinco, y el revisor absorbe a los dos anteriores.

Orden: 01 agentes → 02 CI/CD (primera salida `v1.0.0`, la interfaz actual, como punto de vuelta atrás) → 03 interfaz (maquetas para que el usuario elija la dirección y `v2.0.0`).

### Mejora 01: cinco agentes (ADR 0031) (14/12/2026, PR #16 fusionado)
- [x] **1** Hooks de los agentes (`solo-rutas`, `bash-permitido`, `exigir-verde`, `ejecutar-test-editado`, `exigir-veredicto`, `validar-adr`, `sin-secretos`) y su prueba sin Claude, `scripts/probar-hooks-agentes.sh`: 117/117.
- [x] **2** Los cinco agentes (`arquitecto`, `tester`, `implementador`, `revisor` y `documentador`), con su frontmatter YAML validado. `/cerrar-etapa` usa `revisor` y `documentador`.
- [x] **3** `make lint` y `make test` divididos en `lint-backend`, `lint-frontend`, `test-backend` y `test-frontend`. ADR 0031.
- [x] **4** El usuario mueve los archivos a `.claude/`, borra los dos revisores antiguos y edita CLAUDE.md, sección 6 (14/12/2026), y quita las líneas que se colaron al pegar.
- [x] **5** Barreras en vivo (14/12/2026).
  - **Primera ronda:** funcionaron las de rutas y comandos de los cinco agentes, el formato de ADR y la detección de secretos. **Fallaron** el veredicto del revisor y el "no terminar en rojo" del implementador: los agentes entregan su informe con la herramienta `SubagentHandback` y el Stop hook llega tarde. Además, `sin-secretos` actuaba después de escribir.
  - **Corrección:** PreToolUse sobre `SubagentHandback` y `sin-secretos` antes de escribir. `scripts/probar-hooks-agentes.sh`: 128/128. La movió el usuario.
  - **Segunda ronda, las tres en verde:**
    - El revisor tuvo que añadir el veredicto (1 bloqueo).
    - El implementador no pudo entregar con 9 tests en rojo; volvió a `"verde"` sin tocar tests (1 bloqueo; 277/277 después).
    - El documentador no llegó a escribir ni la clave falsa ni el email real.
  - **Fricción encontrada:** el implementador no pudo pasar los tests por su cuenta. Probó `make -C`, rutas absolutas y tuberías, que la lista blanca no admite. Y el clasificador del modo auto le denegó `npm --prefix frontend run test`.
- [x] **6** Revisión por el `revisor` (14/12/2026). Tres revisiones con bloqueantes (5, 3 y 2), todas puertas laterales en los hooks, los permisos y el aislamiento de credenciales, y todas corregidas de raíz. **Pasada final del revisor el 14/12/2026: `Veredicto: SIN BLOQUEANTES`.**
  - `scripts/probar-hooks-agentes.sh`: **260/260**; ahora prueba también el guardián de comandos (225/260 con los hooks anteriores).
  - Los tests del backend y `scripts/empaquetar-lambda.sh` ya no pueden usar credenciales reales de AWS.
  - **Recuento real del 14/12/2026 con `make lint test contratos`:** 1.482 unitarios, 807 de integración, 399 de contrato y 277 del frontend, todos en verde. La documentación del cierre pasó también el revisor sin bloqueantes.
  - **8 mejoras no bloqueantes pendientes**, listadas en el ADR 0031, "Comprobado".
  - Detalle de cada revisión y de las correcciones: [ADR 0031](decisiones/0031-harness-de-cinco-agentes.md).
- [x] **7** Commits y PR #16, fusionado por el usuario (14/12/2026). Commits `58fa6f3` y `d95cece`.
- **Aprendido:** una lista negra de opciones siempre deja variantes (Git acepta abreviaturas y opciones agrupadas), la solución es una lista blanca. Los hooks de entrega van en PreToolUse de `SubagentHandback`, no en Stop. Las barreras se prueban sin Claude (script) y en vivo. Y se cierra con `/cerrar-etapa`, no a mano.

### Mejora 02: CI/CD y staging (cerrada el 14/12/2026, PR #17 y #18 fusionados)
Ramas `mejoras/02-cicd`, `mejoras/02-cicd-oidc` y `mejoras/02-cierre`. CI de todo en GitHub Actions; CD solo de la web: staging al fusionar en `main`, producción con una etiqueta `vX.Y.Z` (primera, `v1.0.0`). Credenciales por OIDC, sin claves en GitHub.
- [x] **0** Harness: mejoras pendientes 1 a 4 del ADR 0031 (14/12/2026). Las movió el usuario.
  - Grep y Glob **no llegan a quien tiene Bash**: ni al hilo principal ni a `revisor`, `tester` e `implementador`. El `arquitecto` (sin Bash) sí los usó en el paso 1 (26 y 4 llamadas, sin errores). Por eso los agentes con Bash buscan con `git grep -n --untracked` y listan con `git ls-files -co --exclude-standard`. Corregido el 14/12/2026: antes se creyó que no existían.
  - `solo-rutas.sh` bloquea Git anidado (`.git`, `.gitattributes`, `.gitmodules`).
  - El guardián bloquea `:.env`, `~/.aws` y `~/.ssh`, y no distingue mayúsculas en los comandos (sí en las opciones de Git).
  - `scripts/probar-hooks-agentes.sh`: **316/316**.
  - En vivo, el revisor y el tester ejecutaron sus 16 comandos (Git de lectura, lint, Vitest, pytest y make) sin un solo bloqueo. Detalle en el ADR 0031.
  - Contrapartida: más falsos positivos del guardián con "AWS " o "Git " dentro de un texto entre comillas.
- [x] **1-3** Plan y ADRs 0032 y 0033 aceptados (D1-C privado con Free, sub por ref; D2-A `pylock.linux.toml`; E2E en dos partes). 319 tests nuevos en `backend/tests/contratos/test_ci_*.py`; código del implementador (4 workflows, `deploy-frontend.sh` con destino, `cors-desarrollo.sh` desde `infra/`, 9 JSON). `make lint test` en verde; `make contratos` 717/719 (en rojo solo los dos de `pylock.linux.toml`, hasta que el usuario lo commitee).
- [x] **4** Recursos AWS (14/12/2026, con confirmación; `docs/comandos/mejora-02.sh` y registro): proveedor OIDC; bucket `finanzas-web-staging-5edb5483`; OAC `E1ZZNW3XYACT6Y`; distribución `E13NVG9NCN8ZIB` (**https://ds81h50kdlr13.cloudfront.net**); política del bucket; roles `finanzas-github-staging` y `finanzas-github-produccion` (aislamiento comprobado con `simulate-principal-policy`); CORS de la API y de los buckets de importaciones y tickets con el origen de staging (releído: igual a `infra/`; preflight comprobado). **Pendiente del usuario en GitHub:** variables del repositorio y ajustes de Actions (plan, sección 8).
- [x] **5** E2E parte A, antes de fusionar (14/12/2026):
  - **`bloqueo-linux`:** no se disparó al publicar la rama (filtro `paths`); se forzó con el commit `c2d25bc`, que toca el workflow. Su artefacto, al compararlo, fijaba jsonpath-ng 1.18.0 frente a 1.17.0 de `pylock.toml` (transitiva de `moto[events]`, solo desarrollo): lo detectó el test de paridad. Se regeneró `pylock.toml` en macOS con 1.18.0 y se commitearon los dos bloqueos en `e74f65b`. `make lint-backend`, test-unit (1.482), integración (807) y contratos (823/823) en verde.
  - **CI en verde** en `e74f65b`: 2 min 12 s.
  - **CI en rojo:** rama temporal `prueba/ci-rojo` con un test roto; falló el job de backend. Rama borrada en local y en GitHub.
  - **Despliegue local a staging** (`finanzas-admin`, invalidación `IEMQHVOZTDGW1B6VDAI9OPZC7Y`): 4 objetos (assets con `max-age` de un año e `immutable`; `ejemplo-importacion.csv` e `index.html` con `no-cache`). Cabeceras de seguridad idénticas a producción (diff). El usuario entró en staging y Inicio y Resumen funcionan. Rutas como `/resumen` dan 403 igual que en producción (la web no tiene router).
  - **Preflight CORS:** API, staging con `allow-origin` y un origen ajeno sin cabecera; buckets, staging 200 con `POST` y origen ajeno 403.
  - **`cors-desarrollo.sh activar` y `desactivar`:** localhost permitido en los tres sitios y luego 403 o sin cabecera; estado final igual a `infra/`. La relectura de `get-bucket-cors` justo tras `put-bucket-cors` puede mostrar la configuración anterior unos segundos (consistencia eventual); es solo informativa.
  - **Mejora menor pendiente:** reintentar esa relectura en `cors-desarrollo.sh`.
  - La parte B, tras la fusión, está en el paso 9.
- [x] **6** `revisor` (14/12/2026): primera pasada `SIN BLOQUEANTES` con 11 mejoras; aplicadas las 9 aprobadas (plan, sección 12) y las 2 de documentación. Segunda pasada sobre esa ronda: `SIN BLOQUEANTES`. `make contratos` 820/823 (en rojo solo los 3 de `pylock.linux.toml`). CORS real comprobado: igual a `infra/` salvo los orígenes. **Mejoras menores pendientes:** en `cors-desarrollo.sh`, distinguir un error de `jq` (o un jq sin `walk`) de "difiere de infra/"; un test de fallo de lectura de un bucket (hoy solo falla la de la API); alinear la numeración de pasos de la cabecera de `deploy-frontend.sh` con sus `echo`.
- [x] **7** `documentador` (14/12/2026): estado, `uso.md` (publicar y volver atrás, staging y CI), CHANGELOG y borrador del PR.
- [x] **8** Commits y PR #17, fusionado por el usuario el 14/12/2026 (commit de fusión `cb73840`).
- [x] **9** E2E parte B, tras fusionar (14/12/2026):
  - [x] **Staging desde GitHub** (14/12/2026). Dos fallos antes del verde:
    - `AccessDenied` en `AssumeRoleWithWebIdentity` (CloudTrail): GitHub envía el `sub` con los ID de la cuenta y del repositorio (`repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:...`). Confianza de los dos roles corregida en AWS (con confirmación) y en el repositorio (rama `mejoras/02-cicd-oidc`: tests, `infra/`, ADR 0032, plan y registro).
    - La variable `WEB_BUCKET_STAGING` tenía un salto de línea final y `deploy-frontend.sh` la rechazó sin llamar a AWS. Corregida en GitHub.
    - Después: rol asumido y `CreateInvalidation` (`IAL4I77BH4Y333TJIOGYJO4MF9`) con `finanzas-github-staging`, y staging sirve el mismo asset que el despliegue local (build determinista).
  - [x] **Segundo despliegue de staging** al fusionar el PR #18 (`b18a1fb`), sin intervención: rol asumido a las 22:09:32 UTC e invalidación `IUEKDGJ9SD4Q75P800QGLNUFT`.
  - [x] **Barreras OIDC:** rama temporal `prueba/oidc` con un workflow que pide los dos roles sin comprobar la ref; CloudTrail, 22:13:36 UTC: dos `AccessDenied` con el `sub` `...:ref:refs/heads/prueba/oidc`. Rama borrada en local y en GitHub.
  - [ ] **`cd-produccion` a mano desde `main`:** **no ejecutado, aceptado por el usuario** (plan, sección 13, punto 3; lanzar workflows a mano es del usuario y no aporta más). Lo cubren el paso que exige `refs/tags/vN.N.N` y la confianza de IAM, que `prueba/oidc` ya demostró.
  - [x] **`v1.0.0`** sobre `b18a1fb`: `cd-produccion` en verde; rol `finanzas-github-produccion` asumido a las 22:23:23 UTC con `...:ref:refs/tags/v1.0.0` (el `sub` con ID también funciona en producción); invalidación `I9QZ8RYLE0OV61ENGKBAIIWXL2`; producción sirve el mismo asset que staging (`index-TmK6WfrG.js`), cabeceras idénticas y `ejemplo-importacion.csv` ya da 200.
  - [ ] **Repetir `v1.0.0` y vuelta atrás con Run workflow:** **no ejecutados, aceptados por el usuario** (plan, sección 13, punto 3). La idempotencia se vio en staging (desplegado tres veces con el mismo build); con una sola versión no hay adónde volver. La vuelta atrás real se ensaya en la mejora 03 (`v2.0.0` → `v1.0.0`).
- [x] **10** Cierre (14/12/2026): `make lint test contratos` en verde (1482 unitarios, 807 integración, 277 Vitest, 831 contratos); registro completo (12 filas v2-02; etiquetas en bucket, distribución, proveedor OIDC y roles; OAC y políticas no admiten etiquetas); sin secretos; ADR 0032 y 0033; revisor final SIN BLOQUEANTES.
- **Aprendido:**
  - OIDC sin claves: la barrera real es la confianza de IAM (el `sub`), no los workflows.
  - El `sub` de GitHub lleva los ID inmutables de la cuenta y del repositorio. Solo lo destapó la prueba real, y CloudTrail fue la herramienta clave.
  - Validar las entradas al principio del script hizo evidente el salto de línea de una variable, antes de llamar a AWS.
  - Build determinista: el mismo asset en staging y en producción.

### Mejora 03: interfaz v2 (cerrada el 17/12/2026, PR #20 fusionado)
Ramas `mejoras/03-interfaz` y `mejoras/03-cierre` (PR de cierre del usuario, solo documentación). Interfaz más moderna con un tema que tiñe toda la app (no solo el acento), distintivo visual en staging, publicación como `v2.0.0` y ensayo real de la vuelta atrás a `v1.0.0`. Plan aprobado por el usuario el 15/12/2026. **Hecha del todo: código revisado (`SIN BLOQUEANTES`), E2E partes A y B, `v2.0.0` en producción y vuelta atrás ensayada.**
- [x] **0** Pendientes de la mejora 02 (14/12/2026): `cors-desarrollo.sh` distingue un error de `jq` de una diferencia y relee hasta 5 veces `get-bucket-cors` (informativa); test de fallo de lectura de cada bucket; cabecera de `deploy-frontend.sh` numerada como sus `echo`. Con esto queda hecha toda la lista "Pendiente para la mejora 03" que había aquí. `make contratos` 872/872.
- [x] **1** `arquitecto` (15/12/2026): tres maquetas en `docs/v2/maquetas/` (A Libreta, B Hucha, C Cuadro); **el usuario eligió B · Hucha**. Plan `docs/v2/03-interfaz.md`, ADR 0034 y enmiendas a 0013 y 0033, **aceptados el 15/12/2026**. Por defecto y reversibles: fuente del sistema (D2) y sin "Hoy puedes gastar" en Inicio (D3). Paso 0 del plan: regla de ESLint contra el atributo `style` en JSX y `test.css.include` en `vite.config.ts`.
- [x] **2-3** `tester` e `implementador`, en ocho tandas (15 y 16/12/2026), cada una con `make lint-frontend test-frontend` en verde. Sin recursos de AWS ni dependencias nuevas.

  | Tanda | Qué quedó | Frontend |
  |---|---|---|
  | 1, tokens y capas | `estilos.css` en 5 capas con los tokens del plan (3.1), teñida por el tema; tests A (contraste calculado desde los tokens, `src/tema/contraste.test.ts`) y B (estructura, `src/estilos.test.ts`). Letra `ui-rounded` | 618 |
  | 2, tarjetas | `.tarjeta` en las 6 vistas; listas con separadores `--linea`; nada de `opacity` para atenuar texto (`--texto-2`); marca "En pausa" en recurrentes; `src/tarjetas.test.tsx` | 631 |
  | 3, navegación | `nav.barra` flotante con iconos SVG (Inicio, Resumen, Tickets, Más); hoja "Más" en `<dialog>` modal (`navegacion/HojaMas.tsx`) con Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir; foco a `<main>` al cambiar de vista; barra oculta con el teclado en táctiles (`:has()`); `.barra-grafico` separado de `.barra`; `App.test.tsx` reescrito | 673 |
  | 4, formulario | `dominio/categoriasFrecuentes.ts` (función pura, sin llamadas nuevas), importe grande, interruptor Gasto/Ingreso, chips de categoría (4 más "Otras…") y de método, `<details>` con fecha, fijo/variable, etiquetas y nota. Envío idempotente, doble toque, 409 y 422 intactos | 741 |
  | 5, Inicio | Lista del mes agrupada por día (`tituloDelDia` en `fechas.ts`, prop `hoy`), inicial de la categoría en círculo, aviso en píldora (`.avisos:has(.acciones)`), baldosas de plantilla. Probado en `Europe/Madrid`, `UTC` y `America/New_York` | 769 |
  | 6, Resumen y Mi cuenta | `informes/AnilloTasa.tsx` (prop `puntosBasicos`, ADR 0017), cifras en mini tarjetas, proyección en tarjeta, muestras del tema derivadas, guardas de `tema.ts` (vuelta a v1.0.0) | 813 |
  | 7, distintivo | `src/entorno.ts`, `src/pluginEntorno.ts` (el hilo principal lo registró en `vite.config.ts`), "Staging · datos reales" (`role="note"`, ámbar fijo), `cd-staging.yml` con `VITE_ENTORNO: staging` literal y `deploy-frontend.sh` con su guarda. Contratos 912/912 | 888 |
  | 8, ajustes | Todo `forced-colors` en `ajustes`; par `error` sobre `superficie-2` en el test de contraste; foco visible en `.grupo-mes` (los gráficos no lo tenían desde la v1); 44 px; `src/estilosAjustes.test.ts` | 964 |

  - **Pruebas de mutación del hilo principal (tanda 4):** desempate al revés (1 rojo), recalcular los chips tras registrar (2 rojos) y no abrir el `<details>` con un error (3 rojos); restaurado.
  - **Dos builds reales comparados (tanda 7):** solo difiere `index.html` (`<html lang="es" data-entorno="staging">`); con `VITE_ENTORNO=Staging` el build falla.
  - `make lint test contratos` al cerrar la tanda 8 (16/12/2026): 1.482 unitarios, 807 de integración, 964 del frontend y 912 de contratos.
  - El `arquitecto` puso al día el plan (14.2) y el ADR 0034 con las correcciones de las tandas 4 a 8; aprobado el 16/12/2026.
- [x] **Revisor, primera pasada (16/12/2026): `Veredicto: 1 BLOQUEANTES`.** Seguridad y CI/CD sin hallazgos que impidan publicar.
  - **Bloqueante:** `.importe-grande` (52 px) dentro de `form { display: grid }` no encogía por debajo de su ancho propio (~500 px) y ensanchaba la página en el móvil. Corrección: `form { grid-template-columns: minmax(0, 1fr) }`.
  - **Siete mejoras**, aprobadas por el usuario el 16/12/2026: hoja "Más" a 3 columnas con `minmax(0, 1fr)` y corte de palabras; foco en el destino actual tras `showModal()` (`autoFocus` no sirve con la hoja siempre montada); relleno de la hoja en un hijo `.hoja-mas-cuerpo` (un toque en el relleno ya no la cierra); alto contraste que distingue lo elegido del foco; anillo con `aria-hidden` (la cifra se leía dos veces); la guarda de `deploy-frontend.sh` ve `data-entorno=staging` sin comillas; menores de tests y plan.
  - Ronda de correcciones aplicada el 17/12/2026. `make lint test contratos`: 1.482, 807, 1.017 y 935, en verde.
- [x] **Revisor, segunda pasada (17/12/2026): `Veredicto: SIN BLOQUEANTES`**, con 7 mejoras ya aplicadas en una ronda corta: lo elegido en alto contraste pasa a borde `Highlight` (el foco conserva su `outline` `CanvasText`, así no se pisan); `minmax(0, 1fr)` en `form details[open]` y `.nuevo-presupuesto`; la guarda de `deploy-frontend.sh` no distingue mayúsculas, ve la marca pegada al atributo anterior y **falla cerrada** si no puede leer `index.html` (antes un `grep` con "Permission denied" se tomaba como "sin marca" y subía); limpieza de tests y de dos frases del plan. En `estilosCorrecciones.test.ts` se borró el test que exigía quitar la regla de alto contraste de los campos: la regla **se mantiene** (es inocua) y el plan 14.3, punto 8, lo dice.
  - **Cifras finales (17/12/2026), `make lint test contratos` en verde:** 1.482 unitarios, 807 de integración, 1.033 del frontend y 952 de contratos.
- [x] **4** AWS: ningún recurso nuevo ni cambiado (CSP, cabeceras, CORS y roles sin cambios). Solo despliegues de la web.
- [x] **5A** E2E parte A, staging desde el equipo (17/12/2026; `docs/comandos/mejora-03.sh`): `deploy-frontend.sh` hacia `finanzas-web-staging-5edb5483` y `E13NVG9NCN8ZIB`, invalidación `IB1CMHBSL41BSF5N7J2HZK7SD6`. Staging sirve `<html lang="es" data-entorno="staging">` con `index-D0brO-o9.js`; producción sigue en `index-TmK6WfrG.js` (v1.0.0), sin tocar. **El usuario la revisó en el móvil y el ordenador: "está muy bien".**
- [x] **6-7** `revisor` hasta `SIN BLOQUEANTES` (arriba) y `documentador` (este apartado, `uso.md`, CHANGELOG, `producto.md` y `arquitectura.md`, 17/12/2026). El `arquitecto` puso al día el plan (paso 8, 14.3, 14.4 nueva, 3.4, 5.2 y 8.2 H4) y el ADR 0034, y escribió el borrador del PR en `docs/v2/03-interfaz-pr.md` (17/12/2026), porque `docs/v2/` no es del documentador.
- **Errores del plan que salieron al implementar** (corregidos en el plan, secciones 14.1 a 14.3, y en el ADR 0034):
  - La razón de prohibir `style` en JSX no es la CSP (React aplica `style` por CSSOM y `style-src 'self'` lo permite), sino que se salta los tokens, el tema y el test de contraste.
  - `?raw` devolvía `""` en Vitest: hizo falta `test.css.include`.
  - Los fondos claros de rosa y azul se salen de sRGB hasta 1,054: el contraste se calcula sobre el color recortado (tope 0,06). El par prohibido `acento` sobre `superficie-2` da 4,58:1, no 4,50.
  - `dialog::backdrop` necesitó el token `--velo`.
  - El ejemplo de D1 daba `VIVIENDA, OCIO, SALUD, ROPA`; el orden del catálogo da `OCIO, VIVIENDA, SALUD, ROPA`.
  - `open` del `<details>` es estado, no se deriva (si no, no se podía cerrar).
  - El aviso no es `role="status"` sino `role="region"` con `<p aria-live="polite">`, y su clase es `.avisos`.
  - La API da la tasa en puntos básicos (2340, 15000), no "23,4" ni "150".
  - Los módulos del distintivo son `src/entorno.ts` y `src/pluginEntorno.ts`.
- **Solo lo comprueba la E2E (jsdom no pinta CSS):** barra oculta con el teclado en Android, inerte del fondo con la hoja abierta, `Tab` sin salir de la hoja, 360 px sin desplazamiento horizontal, alto contraste (elegido frente a foco), sombras y `prefers-contrast`.
- **Harness:**
  - `exigir-verde` agotó sus 3 bloqueos dos veces (tandas 3 y 4) y dejó entregar en rojo con aviso. Las dos veces con razón: el test estaba mal (navegaba antes de cargar la sesión; copiaba el ejemplo errado de D1) y lo corrigió el `tester`.
  - Los agentes heredan el directorio de trabajo del hilo principal: con `backend/` como directorio, la lista blanca del implementador no le dejó ejecutar nada (paso 0). Lanzarlos siempre desde la raíz del repo.
- **Decisiones del usuario:** dirección B · Hucha; fuente del sistema y sin "Hoy puedes gastar" (por defecto, reversibles); aprobó el plan, las correcciones de 14.1 a 14.3 y las 7 mejoras de la primera pasada.
- **Aprendido:**
  - Un revisor independiente encontró lo que más de mil tests en verde no veían: la rejilla del formulario (bloqueante) y el foco frente a lo elegido en alto contraste.
  - Una guarda de seguridad tiene que fallar cerrada (si `grep` no puede leer, no se sube).
  - Calcular el contraste y comparar dos builds reales corrigió dos veces a los agentes.
  - Un mismo build para los dos entornos y el distintivo solo en `index.html` hace segura la vuelta atrás. El build es determinista (mismas fuentes y dependencias dan los mismos bytes y el mismo nombre con *hash*), así que volver a `v1.0.0` reconstruye `index-TmK6WfrG.js` idéntico al del 14/12/2026 y `v2.0.0` vuelve con el mismo SHA-256. "Mismo asset" es lo que permite volver atrás sin sorpresas, y el ensayo del 17/12/2026 lo comprobó.
  - Los ejemplos de un plan se comprueban contra el código: el de D1 (categorías frecuentes) y varios datos más del plan estaban mal (secciones 14.1 a 14.4) y los encontraron los tests o la implementación.
  - `exigir-verde` dejó entregar en rojo con razón las dos veces que agotó sus bloqueos: el test estaba mal, no el código. Un freno que avisa, y no solo bloquea, ayuda a ver que el fallo puede estar en el test.
  - Un ensayo real de la vuelta atrás vale más que afirmar que es segura: los documentos pasaron de "es seguro" a "ensayado el 17/12/2026".
- [x] **5B** E2E parte B (17/12/2026): staging desde GitHub, `v2.0.0` en producción y ensayo de vuelta atrás. Detalle en el apartado siguiente.
- [x] **8** Commits y PR #20, fusionado por el usuario (17/12/2026, `c27644e`).
- **Pendientes menores (mejoras opcionales del revisor, sin aplicar):**
  - `contornoHighlightEn` (`frontend/src/pruebas/cssAjustes.ts`) solo busca `3px solid Highlight` exacto.
  - No hay test de la compensación del relleno con `calc()` en el borde `Highlight` de lo elegido en alto contraste.
  - Comentarios que atribuyen el `border: 0` a `.barra button` y `.hoja-mas button`, cuando viene de la regla `button` de `base`: `frontend/src/estilos.css` (~1069), `frontend/src/pruebas/cssAjustes.ts` (~146) y `frontend/src/estilosCorrecciones.test.ts` (~442).
  - Imports sin extensión en `vite.config.ts` y `pluginEntorno.ts`, incompatibles con un futuro `configLoader: 'native'` de Vite (hoy no rompe nada).
- **Siguiente:** nada pendiente de la versión 2. Queda el PR de cierre (`mejoras/03-cierre`) y el resumen de lo aprendido.
- **ADRs:** 0034 (sistema de diseño de la v2), con enmiendas al 0013 (tema como paleta completa) y al 0033 (distintivo de staging), aceptados el 15/12/2026.

### Mejora 03, E2E parte B (17/12/2026, tras fusionar el PR #20)
- [x] **PR #20 fusionado** por el usuario (commit de fusión `c27644e`, 17/12/2026 a las 00:18 UTC), con el CI en verde (backend y frontend). Commits `1203a62` (frontend), `365d81e` (CI) y `7aa757b` (docs).
- [x] **Staging desde GitHub:** `cd-staging` en verde; invalidación `I5I49RW4PJOWY4K8PIW04IBV63` (00:22 UTC). Sirve `data-entorno="staging"` con `index-D0brO-o9.js`, el mismo asset que el despliegue local (build determinista).
- [x] **`v2.0.0`** (etiqueta anotada del usuario sobre `c27644e`): `cd-produccion` en verde; invalidación `I67558H9X7W3YSZSGZWPF4FQXX` (00:26 UTC). Producción sirve `<html lang="es">` sin `data-entorno`, con `index-D0brO-o9.js` e `index-DBTmFek-.css`, **idénticos byte a byte a staging** (SHA-256 `a017a6de...` y `d52f76b8...`); CSP y `no-cache` del `index.html` sin cambios; el asset de la v1 (`index-TmK6WfrG.js`) ya no se sirve (403).
- [x] **Ensayo de vuelta atrás `v2.0.0` → `v1.0.0` → `v2.0.0` con *Run workflow*** (17/12/2026, lo lanzó el usuario; pendiente desde la mejora 02):
  - `cd-produccion` desde la etiqueta `v1.0.0`, en verde: invalidación `I5DL1863HGKIGASGWXP1YGIGWD` (09:59 UTC). Producción vuelve a servir `index-TmK6WfrG.js`, **el mismo asset que publicó la v1.0.0 el 14/12/2026** (build determinista con el workflow y el script de la etiqueta, que no conocen el distintivo), sin `data-entorno`.
  - `cd-produccion` desde `v2.0.0`, en verde: invalidación `I1ZHCRGG6MQ97D5H16SJD2FIIV` (10:05 UTC). Vuelve `index-D0brO-o9.js` con el mismo SHA-256 (`a017a6de...`).
  - El asset de la otra versión sigue respondiendo 200 un tiempo por la caché `immutable` de CloudFront; no importa, porque el `index.html` servido no lo pide.
- **`/cerrar-etapa` en curso (17/12/2026):**
  - [x] 1. `make lint test contratos` en verde: 1.482, 807, 1.033 y 952.
  - [x] 2. Criterios de la sección 12 del plan: **todos cumplidos**, también el ensayo de vuelta atrás (17/12/2026).
  - [x] 3. Sin recursos de AWS nuevos (ninguno etiquetado con la mejora 03; solo despliegues, en `docs/comandos/mejora-03.sh`).
  - [x] 4. Sin secretos en comandos ni registro.
  - [x] 5. ADR 0034 y enmiendas a 0013 y 0033, aceptados.
  - [x] 6. Pasada final del `revisor` (17/12/2026): **`Veredicto: SIN BLOQUEANTES`**. La ronda corta está bien (borde `Highlight` con relleno compensado, rejillas, guarda que falla cerrada) y los identificadores son coherentes en todos los documentos. Mejoras, casi todas de documentación, **para el `documentador` en el paso 7**:
    - Este archivo: líneas de cabecera (producción ya está en v2.0.0, no en v1.0.0) y apartados de la mejora 03 que aún dicen "falta la parte B" o dejan 5B y 8 sin marcar.
    - `CHANGELOG.md`: `[Sin publicar]` pasa a `[2.0.0] (17/12/2026)`, etiqueta sobre `c27644e`.
    - Ensayo de vuelta atrás: `uso.md` ("previsto en la parte B"), ADR 0034 y CHANGELOG ("volver a v1.0.0 es seguro") lo afirman sin ensayo. Si se aplaza, decir "diseñado para ser seguro; ensayo pendiente" y anotarlo también en el plan (sección 12 o una 14.5, como en la mejora 02).
    - Plan: la E2E A (líneas ~429 y ~435) aún habla del contorno `Highlight` hacia dentro (sustituido por el borde en la 14.4), y la línea ~248 describe la guarda solo para destinos de producción (el código la aplica a todo destino que no sea staging, más seguro).
    - Comentarios que atribuyen el `border: 0` a `.barra button` y `.hoja-mas button`; viene de la regla `button` de `base` (`estilos.css`, `cssAjustes.ts`, `estilosCorrecciones.test.ts`, plan línea ~116).
    - Opcionales: `contornoHighlightEn` solo busca `3px solid Highlight` exacto; sin test de la compensación del relleno con `calc()`.
  - [ ] 7. `documentador` hecho (17/12/2026): estado cerrado, `[2.0.0] (17/12/2026)` en el CHANGELOG, ensayo anotado en `uso.md` y en el ADR 0034. **Pendiente del usuario:** rama `mejoras/03-cierre` con estos cambios y `docs/comandos/mejora-03.sh`, y PR de cierre. Quedan para el `arquitecto` las dos correcciones del plan (`docs/v2/`).
  - [ ] 8. Resumen de lo aprendido (y `~/Documents/resumen_mejora03.txt`).

### Mantenimiento 05: el ZIP rehecho por el Mac (cerrado el 21/12/2026, PR #26)

Origen: en la primera prueba real, Safari descomprimió la descarga y el Finder la recomprimió en una carpeta con entradas `__MACOSX/`; el lector seguro la rechazaba ("entradas que no se pueden leer con seguridad"). Enmienda del ADR 0036.
- [x] 1. Tests en rojo (`test_lector_zip.py`): aceptar el ZIP rehecho por el Mac y una única carpeta; seguir rechazando `..`, `\`, rutas absolutas, carpetas anidadas o distintas y mezclas.
- [x] 2. `lector_zip.py`: ignora `__MACOSX/` y acepta una carpeta común. `make lint test contratos` en verde (unitarios 1.938). El ZIP real del usuario se acepta en local con el mismo recuento que su exportación (30 movimientos, 2 plantillas, 0 descartes).
- [x] 3. 6 Lambdas redesplegadas (portabilidad y plataforma, 3 de cada una) con copia en `dist/vuelta-atras-m05/` (6 de 6); deriva 29 de 29; alarma en OK. `docs/comandos/mantenimiento-05.sh` y fila `m-05` del registro.
- [x] 4. Prueba real superada (21/12/2026): el usuario vuelve a subir en staging el mismo ZIP rehecho por el Mac y llega a `BORRADOR` con 30 movimientos y 2 plantillas.
- [x] 5. Revisor acotado: `Veredicto: SIN BLOQUEANTES` (añadidos los dos casos límite que propuso; la carpeta `.` se acepta, es inocua sin disco).
- [x] 6. Commits (3, usuario), PR #26 fusionado (merge `81cd03f`) y `/cerrar-etapa` (21/12/2026): `make lint test contratos` en verde sobre `main`, deriva 29 de 29, sin recursos nuevos ni secretos.
- [ ] 7. Etiqueta `v2.2.0` sobre `81cd03f` (usuario).

### Mejora 05: exportar e importar los datos (cerrada el 21/12/2026, PR #25)
Rama `mejoras/05-exportar-datos` (desde `main` en `1612484`). Comandos en `docs/comandos/mejora-05.sh`.

**Objetivo:** que cada persona descargue todos sus datos desde "Mi cuenta" y los vuelva a cargar en otra instalación de la app sin duplicar nada. Motivo: la cuenta de AWS se usará hasta agotar los créditos (hacia 03/2027) y la app seguirá en una cuenta nueva; cada persona se lleva sus datos, como en una app real (portabilidad, RGPD).

**Diseño aprobado:** contexto nuevo `portabilidad` (dueño de `EXPORT#` e `IMPORTCOMPLETA#` y del bucket `finanzas-portabilidad-<sufijo>`). Exportar: 202 y consulta del estado; `ExportacionSolicitada` y cada contexto dueño escribe su parte en S3 (scatter-gather); una montadora disparada por S3 genera el ZIP; descarga con URL prefirmada; ciclo de vida de 1 día. Importar: subida con `POST` prefirmado; validadora disparada por S3 (JSON Schema) que deja un resumen en `BORRADOR`; al confirmar, `ImportacionConfirmada` y cada contexto crea sus ítems con los IDs originales (`attribute_not_exists`); las transacciones, por `TransaccionSolicitada` (ADR 0005). Step Functions descartado (los contextos solo se hablan por eventos).

**Decisiones del usuario (20/12/2026, las recomendadas):** D1 ZIP con `datos.json` (versionado) y `transacciones.csv`; D2 se exportan perfil, transacciones, plantillas, presupuestos y recurrentes (fuera tickets, historial de importaciones CSV y resúmenes); D3 importar en una cuenta con datos fusiona y gana lo existente; D4 sin avisos de presupuesto por meses importados; D5 bucket nuevo; D6 cupo de 3 exportaciones y 3 importaciones al día por persona.

**ADRs previstos:** 0036, portabilidad de datos. Enmiendas: ADR 0027 (el borrado vacía `<sub>/` del bucket nuevo) y ADR 0005 (`portabilidad` también pide transacciones).

**Plan:**
- [x] 1. `arquitecto`: plan detallado en `docs/v2/05-exportar-datos.md`, contratos (`openapi.yaml` con 5 rutas, `ExportacionSolicitada` v1, `ImportacionConfirmada` v1, `TransaccionSolicitada` ampliado de forma compatible, `contratos/portabilidad/archivo.v1.json`) y ADR 0036 (aceptado), con enmiendas a los ADR 0005 y 0027. Aprobado el 20/12/2026 con D7 = A (7 Lambdas nuevas, 29 en total), D8 = A (5.000 transacciones por archivo) y D9 = A (formato v1 sin perfil: ningún código escribe `PROFILE`; el documentador corrige `docs/modelo-datos.md`).
- [x] 2. `tester` (20/12/2026): 372 tests nuevos en 21 archivos (unit, moto, contratos, arquitectura FF-27 a FF-30 y ajustes de FF-12, FF-22 y FF-25, y 25 de Vitest), en rojo por falta del código; los 3.590 que ya existían siguen en verde. Quedan para cuando existan los adaptadores: integración de DynamoDB y S3, handlers de archivos y eventos, las cadenas completas y el test del borrado con 3 buckets. Pendiente de valorar: la API no expone los `motivos` de las filas no importadas (solo cuántas).
- [x] 3. `implementador` (20 y 21/12/2026): contexto `portabilidad` (dominio, 10 casos de uso, adaptadores, 3 handlers y traductor), partes de exportar e importar en transacciones, plantillas, presupuestos y recurrentes, publicador, borrado con 3 buckets, pantalla "Tus datos" en "Mi cuenta" y `infra/` (7 roles, `infra/s3/portabilidad/`, reglas de EventBridge, stage, CSP, `cors-desarrollo.sh`). Bucket elegido: `finanzas-portabilidad-5b8e2c71`; archivo de descarga `mis-datos-finanzas.zip` (el nombre anterior chocaba con la tabla en FF-05). Una ronda extra del `tester` añadió 247 tests de integración (cadenas completas, ida y vuelta de A a B, borrado con 3 buckets). `make lint test contratos` en verde: backend 191 + 1.864 + 1.110 + 1.090, frontend 1.058.
- [x] 4. Recursos de AWS (21/12/2026, con confirmación, en las 6 fases de la sección 13.3 del plan; `docs/comandos/mejora-05.sh` y 24 filas `v2-05` en el registro): bucket `finanzas-portabilidad-5b8e2c71` con su configuración y 3 notificaciones; 5 colas de fallidos; 7 roles, 7 grupos de logs y 7 Lambdas (29 en total); 5 reglas de EventBridge; integración `ix8cn6g` y 5 rutas con el authorizer (sin token, 401); límites del stage (real = repositorio); regla de solicitudes con `finanzas.portabilidad`; filtro del publicador con 4 patrones; CSP con el bucket nuevo; corte de Budgets con 29 roles (`STANDBY`). Las 22 Lambdas existentes redesplegadas con copia de vuelta atrás en `dist/vuelta-atras-05/` (11 por código nuevo y 11 porque `compartido/partes_portables.py` va en todos los zips, con aprobación del usuario). Deriva 29 de 29; alarma de errores en `OK`. La API queda con 10 s (como las otras 7), no los 29 s del plan.
- [x] 5. E2E hecho (21/12/2026). `scripts/probar-portabilidad.sh`: la primera pasada dio 93/110 por un fallo de permisos IAM (faltaba `dynamodb:GetItem` en plantillas, presupuestos y recurrentes; moto no evalúa IAM), corregido junto con `s3:DeleteObject` de `*.import.json` en `finanzas-portabilidad-eventos`. **Segunda pasada, tras las correcciones del revisor (D10): 111/111 en 209 s**, con limpieza completa; 0 `AccessDenied`, 0 avisos del 403 y 0 `ERROR` en los 7 grupos de logs, y colas de fallidos vacías. Las 15 Lambdas afectadas (portabilidad, plantillas, presupuestos, recurrentes y plataforma, 3 de cada una) se redesplegaron con copia de vuelta atrás en `dist/vuelta-atras-05b/`; deriva 29 de 29 y alarma `finanzas-lambda-errores` en `OK`. Cuentas `prueba-a` y `prueba-b` borradas por el usuario (21/12/2026; el pool vuelve a 6 cuentas). **Pendiente (usuario):** exportar su propia cuenta desde la web como prueba real, tras publicar la `v2.2.0`.
- [x] 6. `revisor`: **segunda pasada (21/12/2026) con `Veredicto: SIN BLOQUEANTES`** (2 menores sin aplicar: `extra=` en el aviso de los logs y un texto de motivo que nunca se muestra). Primera pasada y correcciones: **ver abajo.** **Primera pasada (21/12/2026): 1 bloqueante** (`# noqa` sin motivo en dos tests), 7 importantes (falso éxito cuando una parte "no existe" y la API sin `motivos`; exportación que falla entera con más de 5.000 transacciones o un ítem inválido; borrado de una persona durante una importación grande; `apagar-app.sh`/`encender-app.sh` sin las notificaciones del bucket nuevo; pantalla bloqueada si la importación pasa de 15 min; segunda pasada E2E con comprobación de `AccessDenied` en los logs) y menores. IAM revisado llamada a llamada: correcto. El usuario aprueba corregirlo todo salvo la menor de la respuesta de `url-subida` guardada en idempotencia (mismo precedente que importación y tickets). **D10 (usuario, 21/12/2026):** la exportación siempre sale completa; la importación es tolerante por ítem (importa lo válido y cuenta lo inválido con su motivo visible) y solo rechaza el archivo entero si está roto o pasa de 5.000 transacciones. En lugar de simular el validador sobre datos de otras personas, el usuario exportará su propia cuenta como prueba real.
  - **Cómo quedó D10:** la exportación siempre sale completa. La importación carga lo válido y descarta por elemento con motivo visible (`datos-no-validos`, `repetido`, `mes-posterior`, `limite-alcanzado`, `parte-no-encontrada`); solo rechaza el archivo entero si está roto o tiene más de 5.000 movimientos. `IMPORTCOMPLETA#` pasa a `schemaVersion` 2 (`resumen.descartes`) con upcaster v1 a v2. La web avisa al exportar si hay más de 5.000 movimientos y muestra una alerta si un tipo no se pudo leer. Cada contexto escribe un aviso `warning` en los logs (solo el código de S3) si recibe un 403 al leer su parte.
  - **Excepción al ADR 0031 en esta ronda** (aprobada por el usuario para ahorrar tokens): el hilo principal escribió los tests y el código de las correcciones, sin `tester` ni `implementador`.
  - **Verificación:** `make lint test contratos` en verde: arquitectura 191, unitarios 1.929, integración 1.130, contratos 1.091 y Vitest 1.064.
- [x] 7. `documentador` (21/12/2026): estado, CHANGELOG `2.2.0` (sin publicar), `docs/uso.md` (sección "Exportar e importar tus datos" con el aviso previo a 03/2027), `docs/modelo-datos.md` y borrador del PR (en el informe del documentador, no en un archivo).
- [x] 8. Commits (5, usuario), PR #25 fusionado (merge `b1b3650`) y `/cerrar-etapa` (21/12/2026): `make lint test contratos` en verde sobre `main`, 25 recursos etiquetados `v2-05` todos en el registro, sin secretos, ADRs aceptados y revisor `SIN BLOQUEANTES` (no se relanza sobre el bloque entero: la primera pasada lo cubrió y el código no ha cambiado desde la segunda). **Pendiente (usuario):** etiqueta `v2.2.0` y PR de cierre desde `mejoras/05-cierre` con este estado.

### Mejora 04: actualización v2.1 (cerrada el 20/12/2026, PR #23 fusionado)
Rama `mejoras/04-actualizacion-v2.1` (desde `main` en `1b78cb5`, tras fusionar el PR #22 del mantenimiento 04). Comandos en `docs/comandos/mejora-04.sh`.

**Objetivo:** demostrar con pruebas comprobables (código `archivo:línea`, tests o salida de comandos de AWS de solo lectura) que la app cumple las buenas prácticas, arreglar lo que el usuario elija y publicar la `v2.1.0`. Marco: AWS Well-Architected (seis pilares) y Serverless Lens.

**Rúbrica (12 principios):** 1 SRP · 2 bajo acoplamiento · 3 fácil de cambiar · 4 versionado de datos · 5 idempotencia · 6 rate limit y abuso · 7 harness agéntico · 8 observabilidad · 9 seguridad en AWS · 10 fiabilidad · 11 coste y plan gratuito · 12 privacidad. La auditoría no lee ítems de personas; en los logs solo cuenta coincidencias de nombres de campo, sin imprimir contenido.

**Plan (pasos 1 a 9 hechos; cerrada el 20/12/2026):**
- [x] 1. `arquitecto`: plan y rúbrica en `docs/v2/04-actualizacion-v2.1.md`. Aprobado el 17/12/2026 con las decisiones D1 a D5 (sección 13.1 del plan).
- [x] 2. Auditoría de solo lectura (17/12/2026): tres `revisor` en paralelo (los tres `SIN BLOQUEANTES`) y comandos de AWS de solo lectura del hilo principal. Informe `docs/v2/04-auditoria.md`: 25 hallazgos, 0 bloqueantes; con H-07 aceptado y H-22 pasado a CITADO (ADR 0016, 4 días de retención por privacidad) queda lo que resume la sección final del informe. El usuario eligió qué se arregla (H-02 solo documentado, H-07 fuera, D2 = B más FF-22 a FF-26). Logs Insights: 0 coincidencias de campos sensibles. CI: 10 últimas ejecuciones `completed success` (14/12 a 17/12/2026, push y pull request, de 1 min 50 s a 2 min 49 s).
- [x] 3. `tester`: 20 fitness functions en `backend/tests/arquitectura/` (`test_reglas_de_capas.py` movido ahí), dentro de `make test` y del CI (ADR 0035). Cuatro nacieron en rojo (FF-18, FF-23, FF-25 y FF-26) y se pusieron en verde con las correcciones.
- [x] 4. `implementador`: correcciones del grupo (i): `if-none-match` en `cors.json` (H-01), `stage.json` (H-16), `resumen_del_error` a `compartido/errores_en_logs.py` y `logger.error` en los 7 sitios (H-09), `log_event=False` explícito (H-10), `dia_de_la_invocacion` al dominio de recurrentes (H-06), métrica `CupoAgotado` (H-17), comentarios (H-08), traductores con `glob` (H-05), job `harness` en el CI (H-13) y `scripts/comprobar-deriva.sh` (H-04).
- [x] 5. Cambios en AWS (20/12/2026, con confirmación; `docs/comandos/mejora-04.sh` y registro): CORS de la API con `if-none-match` (H-01); Block Public Access de la cuenta, los 4 en `true` (H-23); analizador `finanzas-acceso-externo` con su rol vinculado y la regla de archivo `github-oidc-esperado` (H-24); las **22 Lambdas redesplegadas** con copia de vuelta atrás previa (H-04), `scripts/comprobar-deriva.sh` da 22 de 22 (deriva 0). Retención de las colas de fallidos: sin cambio (H-22 CITADO). La carga de trabajo de Well-Architected Tool **se aplazó** (no existe en `eu-south-2`; se haría en `eu-west-3`).
- [x] 6. E2E contra producción (20/12/2026), con dos cuentas de prueba recreadas para la ocasión (sin email) y borradas después con `scripts/borrar-usuario.sh` (0 ítems, 0 archivos y 0 suscripciones): **122/122** (transacciones 48, presupuestos 32, recurrentes 28, cupo 14), con la misma `Idempotency-Key`, `If-Match` antiguo (412) y CORS con `if-none-match`. La métrica `CupoAgotado` existe en CloudWatch con la dimensión `tipo` y sin `sub`. H-01 comprobado también por el usuario: crea un presupuesto desde la web.
- [x] 7. `revisor` final: segunda pasada con `Veredicto: SIN BLOQUEANTES`.
- [x] 8. `documentador` (20/12/2026): estado, CHANGELOG `[2.1.0] (sin publicar)`, `docs/uso.md`, `docs/arquitectura.md`, `docs/modelo-datos.md`, resultado en la auditoría y borrador del PR (`docs/v2/04-actualizacion-v2.1-pr.md`). **No se ha escrito `docs/buenas-practicas.md`** (resumen para el portfolio que citaba el paso 8 del plan): no se escribe, porque repetiría el informe; la pieza de portfolio es `docs/v2/04-auditoria.md` (anotado en el plan, 20/12/2026).
- [x] 9. Hecho por el usuario (20/12/2026): commits agrupados en 7 más `fix(ci)` (`7e291a3`, el job `harness` omite el caso de Vitest cuando no hay `frontend/node_modules`), PR #23 con el CI en verde (backend, frontend y `harness`), fusión en `main` (`7bffea7`) y etiqueta `v2.1.0` sobre ese commit. Producción sirve el mismo build que la v2.0.0 (`index-D0brO-o9.js` e `index-DBTmFek-.css`; SHA-256 del JS empieza por `a017a6de`), lo esperado porque la v2.1 no toca el frontend.
- **`/cerrar-etapa` (20/12/2026):**
  1. `make lint test contratos` en verde en `main` (152 de arquitectura, 1.519 unitarios, 814 de integración, 1.033 del frontend y 960 de contratos).
  2. E2E (paso 6) y criterios de la sección 14 del plan cumplidos.
  3. Recursos `Etapa=v2-04` comparados con el registro: correctos (solo el analizador admite etiquetas; las 4 filas sin etiquetas están registradas como tales).
  4. Sin secretos en docs, comandos ni registro.
  5. ADR 0035 y enmiendas escritas.
  6. `revisor` de cierre: `Veredicto: SIN BLOQUEANTES`.
  7. `documentador`: este estado, el CHANGELOG `[2.1.0] (20/12/2026)` y `docs/uso.md`.
  8. Resumen de lo aprendido en `~/Documents/resumen_etapa_mejora04.txt` (fuera del repositorio).

**Verificación (20/12/2026):** `make lint test contratos` en verde con **4.478 tests** (152 de arquitectura, 1.519 unitarios, 814 de integración, 1.033 del frontend y 960 de contratos) y `scripts/probar-hooks-agentes.sh` **354/354** (32 casos nuevos: `calidad-tras-editar.sh`, `contexto-sesion.sh` y los `PROHIBIDOS` de NAT, KMS, WAF, `.tfstate` y `.tfvars`, H-14). H-21 se resolvió sin cambio (las tres APIs ya fijan `service` en el código).

**Pruebas de mutación del hilo principal:** `scripts/comprobar-deriva.sh` se probó con un zip alterado (3 funciones con `DERIVA` y salida 1) y reconstruido (22 de 22 y salida 0).

**ADRs:** 0035, fitness functions de arquitectura en CI (aceptado). Enmiendas: ADR 0001 (vía 0035), ADR 0005 (H-08) y ADR 0017 (H-02). Sin ADR 0036 (H-07 fuera). Resultado y valoración por principio: `docs/v2/04-auditoria.md`, sección "Resultado de la v2.1".

**Recursos de AWS creados o modificados:** CORS de la API, Block Public Access de la cuenta, analizador `finanzas-acceso-externo` (más el rol vinculado `AWSServiceRoleForAccessAnalyzer` y la regla `github-oidc-esperado`) y código de las 22 Lambdas. Detalle en `docs/registro-recursos.md` (filas `v2-04`).

**Decisiones del usuario:** D1 = A, D2 = B más FF-22 a FF-26, D3 = B (coste del mes en Billing, pendiente), D4 = A, D5 = C con la carga de Well-Architected aplazada; H-02 solo documentado; H-07 fuera de la v2.1 (mejor duplicar que una abstracción equivocada); H-03 como test en el CI.

## Mantenimiento 03: registro con código de invitación (13/12/2026, PR #15 fusionado)
Pasar el enlace de la app y un código, y que la persona se dé de alta sola (ADR 0030).
- [x] **1** Ejemplos de los eventos de los triggers de Cognito (`contratos/cognito/`).
- [x] **2** `backend/plataforma/alta/`: dominio (hash y tope), casos de uso, adaptadores (SSM, Cognito, SNS) y handlers `finanzas-pre-registro` y `finanzas-tras-confirmar`, con tests.
- [x] **3** Web: `PantallaRegistro` (email, contraseña, código, nota de privacidad y verificación por código).
- [x] **4** AWS (con confirmación, 13/12/2026; `docs/comandos/mantenimiento-03.sh`): parámetro SSM del hash, las dos Lambdas con roles, logs y permisos, triggers y registro abierto en el User Pool (leer y reenviar la configuración completa), `email` escribible en el cliente, acción de Budgets y `apagar`/`encender`.
- [x] **5** E2E: alta real de una persona invitada (con su consentimiento; cuenta, suscripción con su filtro y logs limpios) y tope (bajado a 2 un momento: "no quedan plazas", ninguna cuenta nueva; vuelto a 8). Sin código configurado, rechazo comprobado invocando la Lambda.
- [x] **6** Docs (ADR 0030, producto, uso, arquitectura, registro, comandos) y revisores (13/12/2026). **Arquitectura:** sin bloqueantes; aplicadas las recomendaciones (origen en el caso de uso, `TypeGuard` en vez de `assert`, filtro SNS compacto, reenviar el código al volver otro día, mensaje de cuenta sin confirmar, `codigo-invitacion.sh` respeta el apagado, test que une los mensajes de la web y del backend). **Seguridad:** 1 bloqueante corregido (la nota de privacidad prometía que solo la persona ve sus datos; ahora dice que el administrador podría, y avisa de la IA de los tickets en la UE; `producto.md` al día). Riesgos aceptados en el ADR 0030 (enumeración de emails, cupo de emails de Cognito, cuentas sin confirmar, `ListUsers`, cambio de email). Hash 60 s en memoria. Alarma `finanzas-lambda-errores` con expresión (~0,20 $/mes, decidido por el usuario); contraseña mínima de 8 (decidido por el usuario).
- [x] **7** Commits, PR #15 y fusión (el usuario); CLAUDE.md, sección 4, actualizado por el usuario (ADR 0030).
Decisiones del usuario: **un solo código de invitación, el mismo para todas las personas** (el código de 6 cifras de verificación del email lo envía Cognito a cada una; el usuario no lo comparte); **tope de 8 personas** (`MAX_PERSONAS=8`); el código se da aparte, nunca en el enlace.

## Mantenimiento 02: cierre del proyecto (13/12/2026, PR #13 fusionado)
- [x] **A** Descartar la etapa 10 (ADR 0028): `etapas.md`, `producto.md`, `arquitectura.md`, README y registro. CLAUDE.md lo edita el usuario.
- [x] **B3** Reconciliación de informes: `scripts/reconciliar-informes.sh` (`migraciones/reconciliar_informes/`, ADR 0017, punto 7). Simula por defecto, aplica con `--aplicar` y se puede volver a ejecutar.
- [x] **B4** Etiquetas en los recurrentes (ADR 0023): desplegadas `finanzas-recurrentes-api`, `finanzas-ejecutor-recurrentes`, el publicador y la web.
- [x] **C1** PITR en `finanzas-datos` (35 días).
- [x] **C2** Cuentas de prueba borradas con `borrar-usuario.sh` (13/12/2026, a petición del usuario): 3 cuentas, 21 ítems y 1 foto; 0 usuarios y 0 ítems `USER#` después. La suscripción pendiente era de un alias del propio usuario: SNS la borra sola. Repetir la simulación el 13/12 a partir de las 18:16 y el 14/12 a partir de las 17:16. El usuario se invitó con `scripts/invitar-persona.sh` y confirmó su suscripción (filtro comprobado).
- [x] **C3** Sin `http://localhost:5173` en el CORS de la API y de los buckets de importaciones y tickets (`scripts/cors-desarrollo.sh activar|desactivar`).
- [x] **C4** ~~Pedir más concurrencia de Lambda~~: no se pide por ahora (decisión del usuario: pocas personas al principio).
- [x] **C5** Factura: API Gateway a 0 $ en diciembre (2.450 peticiones, dentro de la capa gratuita); los 401 no costaron nada.
- [x] **C6** Guía de uso `docs/uso.md` y `scripts/invitar-persona.sh` (cuenta de Cognito con invitación y suscripción a los avisos con su filtro).
- [x] **C7** Revisores (13/12/2026). **Arquitectura:** 3 bloqueantes, corregidos: la reconciliación no recalculaba un mes con resumen y solo lápidas (ahora lee también los `SUMMARY#`); la simulación decía "al día" con etiquetas sin indexar (ahora las cuenta, y tras una alarma se aplica siempre); la web daba por guardado tras un 412 un cambio que solo tocaba etiquetas de un recurrente (`mismasEtiquetas` en la relectura). **Seguridad:** 1 bloqueante, corregido: PITR frente al derecho a borrar (ADR 0029, `producto.md`, ADR 0027 y `uso.md`); y R2 a R9 aplicados (email validado y confirmado en `invitar-persona.sh`, `sub` comprobado, repetible, no se ejecuta reconciliar a la vez que borrar, recordatorio de CORS).
- [x] **Cierre:** PR #13 fusionado y CLAUDE.md actualizado por el usuario. Antes: ~~redesplegar la web con la corrección de la relectura~~ (hecho, invalidación `I89S00117E5MEAVEN3QN61K93N`); ~~C2~~ (hecho); ~~commits~~ (hechos), PR y fusión; ediciones de CLAUDE.md (las hace el usuario).
- **Para más adelante (recomendaciones no bloqueantes de esta revisión):** montar los repositorios de la reconciliación en `__main__.py` e inyectarlos (Arch 1); test de la carrera "lápida frente a algo más nuevo" con un monkeypatch entre `calcular` y `_aplicar` (Arch 2); que `desindexar` reciba la clave y no un `Movimiento` de relleno (Arch 3); que la 0002 use `leer_transacciones` (Arch 5); tests de integración de la marca del ejecutor sobre un `REC#` v1 y de un `PUT` que lo sube a v2 (Arch 7).

## Etapa 10: Terraform por importación (en curso)
Plan aprobado el 23/12/2026 (`docs/etapas.md`, ADR 0038). El usuario no conoce Terraform: cada paso va con una mini lección.
- **10.0 Base (hecho, falta el commit del usuario):** ADR 0038, etapas y CLAUDE.md; `make terraform` (`fmt -check`, `init -backend=false`, `validate`); `infra/terraform/` (`versions.tf` con AWS `~> 6.0`, lock en 6.75.0; `providers.tf` con perfil `finanzas` y `default_tags`; `variables.tf`; `backend.tf` parcial + `entornos/produccion.backend.hcl`); bucket `finanzas-terraform-estado-81810f4e` (CLI, registrado, `docs/comandos/etapa-10.sh`). E2E: `init` con backend (lo escribió el usuario), `plan` "No changes", `apply` vacío → `produccion/terraform.tfstate` versionado y el `.tflock` borrado al terminar.
- **Lección (10.0):** el hook guardián bloquea cualquier comando Bash cuyo texto contenga la palabra del estado (`tfstate`) o "AWS" seguido de espacio, aunque sea texto de documentación: por eso el bucket se llama `terraform-estado`, y esos textos se escriben con Write/Edit. Tampoco analiza bien `--query` con paréntesis (`length(...)`).
- **Falta (usuario, harness):** hoy el hook deja pasar `terraform apply` sin preguntar; conviene que `settings.json` pida confirmación en `terraform apply|destroy|import|state rm|state mv`. Valorar también que el hook bloquee solo la lectura de archivos de estado locales, no la palabra en cualquier texto.
- **10.0 commiteado** por el usuario (`b069cfc`, `9768251`).
- **10.1 Datos (hecho, commit `cee2f9b`), 23/12/2026:** tres rondas de importación, cada una con "N to import, 0 to add, 0 to change, 0 to destroy", `apply` y plan sin cambios (exit 0) tras borrar `importar.tf`. DynamoDB (2, `datos.tf`), SQS (18 colas + 15 políticas, `colas.tf`), S3 (5 buckets con 26 piezas + bloqueo público de la cuenta, `buckets.tf`) y SNS (2 temas, `temas.tf`): **69 recursos**. Notificaciones de S3 → 10.4; ARNs de reglas y distribuciones aún literales → 10.4 y 10.5.
- **Decisiones (en el ADR 0038):** protección del lado de AWS (`deletion_protection_enabled`, `force_destroy`) con `var.proteger_datos`, porque `prevent_destroy` no admite variables; políticas con `jsonencode` y referencias en vez de `file()` (los JSON de `infra/` llevan la cuenta escrita a mano); suscripciones de email fuera (datos personales); `importar.tf` se borra tras cada `apply`.
- **Lecciones (10.1):** el borrador de `-generate-config-out` trae atributos calculados (`arn`, `id`, `tags_all`, `region`) que hay que quitar; un recurso no puede referenciarse a sí mismo dentro de su `for_each` (DLQ y cola de trabajo, dos recursos); **no escribir un argumento significa "el valor por defecto del proveedor"**, no "dejarlo como está" (`max_message_size`: SQS da 1 MiB desde 2025, el proveedor asume 256 KiB); `filter {}` vacío ≠ sin filtro en el ciclo de vida.
- **Fuera del proyecto:** bucket `tf-lab-website-15bc8625` en la cuenta (de un laboratorio anterior); no se toca, decide el usuario.
- **10.2 Lambdas e IAM (hecho, commit `b9d7725`), 24/12/2026:** módulo propio `modules/lambda` (rol, política en línea, logs a 7 días, función, invocación asíncrona) llamado 29 veces con `for_each` (`lambdas.tf`), y los 3 mapeos de eventos (`mapeos.tf`, `ignore_changes = [enabled]` por `apagar-app.sh`). "135 to import, 0 to add, 0 to change, 0 to destroy" → apply → plan sin cambios. Políticas como plantillas `templatefile` generadas desde los documentos reales (idénticos a `infra/politicas/*/permisos.json`); variables de entorno como referencias. Código fuera de Terraform (`ignore_changes` en el paquete; zip provisional con `archive_file`). Estado: **204 recursos**. Permisos de invocación → 10.3/10.4 (con su disparador); alarmas → 10.5; `ID_USER_POOL` y `BUS_EVENTOS` aún literales → 10.3 y 10.4.
- **Lecciones (10.2):** `-generate-config-out` no sirve dentro de módulos (se escribe a mano desde `describe`); `jsonencode` ordena las claves y Lambda guarda el texto del filtro tal cual (dos filtros con `eventName` van literales); `get-event-source-mapping` no devuelve etiquetas ni `metrics_config`, el plan sí.
- **10.3 API Gateway y Cognito (hecho, commit `e7dd84a`), 24/12/2026:** `api.tf` (API, autorizador JWT, 8 integraciones, 34 rutas, 8 permisos de invocación, stage con throttling por `dynamic` en las 17 GET, log de acceso) y `cognito.tf` (pool con `deletion_protection` por `var.proteger_datos`, 2 clientes con `for_each`, 2 permisos de los triggers). "59 to import, 0 to add, 0 to change, 0 to destroy" → apply → plan sin cambios. Estado: **263 recursos**. `ID_USER_POOL` ya es referencia. Fuera: parámetro SSM del hash del código (ADR 0038). URL de la web en el email de invitación y orígenes de CORS aún literales → 10.5.
- **Lecciones (10.3):** ciclo de dependencias pool ↔ triggers, roto construyendo los ARNs de Lambda como texto (el lado predecible); el formato del log de acceso va literal (jsonencode ordena claves); `-generate-config-out` sirvió para el pool (sin bloque `schema`, que fuerza reemplazo).
- **10.4 Eventos (hecho, commit `243b989`), 24/12/2026:** `eventos.tf` (bus, 13 reglas con `jsonencode` del patrón, 13 destinos con reintentos 24 h y DLQ, 12 permisos), `programaciones.tf` (grupo, 2 programaciones con `ignore_changes = [state]`, 2 roles con sus políticas en `jsonencode`) y `notificaciones.tf` (3 notificaciones de S3, la de importaciones con `ignore_changes` por `apagar-app.sh`, y 2 permisos). "51 to import, 0 to add, 0 to change, 0 to destroy" → apply → plan sin cambios. Estado: **314 recursos**. Ya son referencias: el ARN de las reglas en las 15 políticas de colas y `BUS_EVENTOS`.
- **Lecciones (10.4):** `event_pattern` se compara como JSON (vale `jsonencode`), pero el `input` del Scheduler como texto y `jsonencode` escapa `<` y `>`; un `dynamic` sobre un mapa recorre las claves en orden alfabético y S3 guarda las reglas en orden (lista, no mapa).
- **10.5 Web y coste (hecho, commit `d8a952e`), 25/12/2026:** `web.tf` (2 distribuciones y 2 OAC con `for_each` sobre las claves de los buckets, política de cabeceras con la CSP construida con referencias), `coste.tf` (presupuesto, acción de corte con los 29 roles por referencia al módulo, `finanzas-cortar-app`, rol de Budgets, suscripción de anomalías), `github.tf` (OIDC y 2 roles) y `vigilancia.tf` (10 alarmas y Access Analyzer). "27 to import, 0 to add, 2 to change" (las etiquetas que le faltaban a la acción de corte y la marca de sensible de los avisos, comprobado con `plan -out` + `show -json`: ningún valor cambia) y después la suscripción de anomalías (1 import, 0 valores). **Importación completa: 342 recursos; `plan -detailed-exitcode` de toda la cuenta = 0;** lo etiquetado `Proyecto=finanzas-app` fuera del estado es solo el bucket del estado y el parámetro SSM. Ya son referencias: distribuciones en las políticas de los buckets web, orígenes de CORS y URL de la invitación de Cognito.
- **Emails (datos personales):** variables `sensitive` (`emails_presupuesto`, `email_corte`) en el archivo local `infra/terraform/avisos.auto.tfvars` que creó el usuario (ignorado por Git; plantilla `.example`). Hoy los avisos del presupuesto y el corte van a direcciones distintas.
- **Lecciones (10.5):** segundo ciclo (API ↔ CloudFront ↔ CSP), roto con la URL de la API literal; `sensitive` marca bloques y el primer plan lo cuenta como update sin cambiar valores; cruzar `resourcegroupstaggingapi` con `terraform show -json` encontró la suscripción de anomalías que faltaba.
- **Para el 10.7 (réplica):** va a la **misma cuenta**, y muchos nombres son globales (roles de IAM, buckets, proveedor OIDC, presupuesto, OAC y política de cabeceras de CloudFront, suscripción de anomalías, bloqueo público de la cuenta): hará falta un sufijo de nombres y no crear en la réplica lo que es de cuenta. También: la URL de la API en la CSP, y si Cognito exige que existan los triggers al crear el pool.
- **10.6 Etiquetas y documentación (hecho, falta el commit del usuario), 25/12/2026:** `default_tags` con `GestionadoPor=terraform`. Plan analizado con `show -json`: 159 `update`, solo `tags`/`tags_all`, único valor nuevo `GestionadoPor=terraform` (antes se añadió `publish` al `ignore_changes` del módulo: la importación lo dejaba vacío y salía `null → false` en las 29 Lambdas). `apply`: 159 cambiados; plan después = 0. En la cuenta: 118 recursos con `terraform` y 2 con `cli` (el bucket del estado y el parámetro SSM, que sí son de la CLI). Prueba de humo: web y staging 200 con CSP y HSTS, API 401 sin token, CORS 204, 10 alarmas en OK. Los usuarios de prueba no existen desde el mantenimiento 02 (`probar-api-transacciones.sh` no se puede usar sin recrearlos); el camino autenticado lo prueba el usuario en la web. Docs: CLAUDE.md (secciones 2, 4, 5, 6 y 7: todo con Terraform, inventario = código), README, `arquitectura.md` (IaC; 29 Lambdas, no 22), `uso.md` y ADR 0038 (`comprobar-deriva.sh` **no** se sustituye: vigila el código, que Terraform ignora).
- **Falta (usuario, harness):** borrar la skill `.claude/skills/registrar-recurso/` (Claude no puede editar `.claude/skills/`) y revisar que `/cerrar-etapa` no exija filas en el registro; y la confirmación de `terraform apply|destroy|import|state rm|state mv` en `settings.json`.
- **Siguiente: 10.7 Réplica** en otra región (ver "Para el 10.7").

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
- (Etapa 8) **La IA extrae y el código interpreta:** un modelo puede "normalizar" mal (05/12 → 12 de mayo). Se le pide el texto tal cual y lo que debe ser determinista lo hace el dominio, con tests. Y su salida se vuelve a validar siempre.
- (Etapa 8) **Bedrock:** perfiles de inferencia `eu.` (la petición puede ir a 6 regiones), la condición IAM `bedrock:InferenceProfileArn`, la verificación de la cuenta en el primer uso, las cuotas que pueden estar a 0 en cuentas nuevas y el registro de invocaciones, que debe estar desactivado.
- (Etapa 8) **Limitar la concurrencia sin reservarla:** S3 → SQS → Lambda con `MaximumConcurrency` en el mapeo. El simulador de IAM devuelve el detalle por recurso en `ResourceSpecificResults` cuando se le pasan varios.
- (Etapa 8) **Una clave con la fecha dentro no garantiza un id único:** `attribute_not_exists` sobre `TX#<fecha>#<id>` no ve el mismo id en otra fecha; hace falta una guarda sin fecha (`TXID#`) en la misma transacción. Un test con "la misma fecha" no lo habría detectado nunca: lo vio la revisión.
- (Etapa 8) Una presigned POST fija clave, tamaño y tipo; recodificar una foto en un canvas quita el EXIF. Una CSP estricta obliga a decidir cada origen (`connect-src` para la subida; sin `blob:`, sin vista previa).

- (Etapa 9) **Un modelo de lectura propio evita romper la propiedad de ítems:** resumen-ia copia lo que necesita del evento (con `versionResumen < :v`) y encuentra a las personas con un GSI de su copia.
- (Etapa 9) **"Como mucho una vez" frente a "al menos una vez":** marcar antes de enviar y compensar si falla; si el envío es incierto (timeout de lectura), **no** compensar, y quitar los reintentos del SDK que podrían duplicar.
- (Etapa 9) **Borrar con consistencia eventual:** borrar dispara a los proyectores, que escriben después (34 ítems en 2 rondas para 24 iniciales); y los reintentos llegan minutos u horas tarde: rondas, verificación final y repetir la simulación.
- (Etapa 9) **El `aws:SourceArn` de un rol del Scheduler es el del grupo**, nunca el de una programación ni un prefijo: con `schedule/finanzas-app/*` el Scheduler no puede asumir el rol y descarta las invocaciones **en silencio** (tampoco llegan a la DLQ, que escribe el mismo rol). Access Analyzer lo dio por válido: un cambio de confianza se prueba de extremo a extremo con una programación `at(...)` de un solo uso. Las métricas `AWS/Scheduler` (`InvocationDroppedCount`, `TargetErrorCount`, `InvocationsFailedToBeSentToDeadLetterCount`) lo cuentan.

- (Mejora 04) **Un test que fotografía el estado protege también sus errores:** `test_ci_cors.py` y `probar-api-transacciones.sh` fijaban el CORS sin `if-none-match`, así que daban verde con el fallo dentro. Una fitness function debe comparar con la fuente (el contrato), no con una copia de lo que hay.
- (Mejora 04) **Comparar lo desplegado con lo que usa el cliente** encontró un fallo (H-01: no se podía crear un presupuesto desde la web) que ni los tests, ni las E2E, ni los revisores habían visto: moto y `apiFalsa.ts` no simulan CORS.
- (Mejora 04) **Las fitness functions encontraron huecos el primer día:** FF-12 vio un `tipoEntidad` sin documentar y una `GuardaDeId` sin cadena de upcasters; FF-18, FF-23, FF-25 y FF-26 nacieron en rojo por fallos reales.
- (Mejora 04) **Una auditoría también se equivoca:** H-22 proponía 14 días en las colas de fallidos y contradecía el ADR 0016 (4 días por privacidad). Leer los ADR antes de proponer.
- (Mejora 04) **Un script de control debe fallar cuando debe:** `comprobar-deriva.sh` se probó con una mutación (un zip alterado debe dar `DERIVA` y salida 1). Un `$?` leído después de una tubería engaña: da la salida del último comando, no la del script que importa.

## Pendiente
- **De la mejora 06 (accesibilidad, menores):** al cerrar el formulario de edición (Guardar, Cancelar o 412) el foco no vuelve al botón Editar de la fila; el título del formulario es `h2` dentro de un día `h3` (convendría un nivel configurable en `FormularioRapido`).
- **De la mejora 05 (aplazados el 21/12/2026, ADR 0036, "Consecuencias"):**
  - **Borrar a una persona durante una importación grande:** `borrar-usuario.sh` no espera a que se vacíe la cola de solicitudes. Mientras tanto, no borrar a nadie mientras importa.
  - **Notificaciones del bucket de portabilidad en `apagar-app.sh` y `encender-app.sh`:** no se desactivan al apagar (paso manual, anotado en `docs/uso.md`).
  - **Pantalla "Tus datos":** falta el estado "Sigue importándose" con "Comprobar de nuevo", la región `role="status"` siempre montada, conservar la clave de `url-subida` ante un fallo de red y cancelar el sondeo al salir. Recargar la página lo resuelve.
  - **403 en `finanzas-portabilidad-archivos` (`almacen_s3.py`):** se sigue tratando como "no está", sin aviso en los logs (los tres contextos sí avisan; nunca hay falso éxito).
  - **`PedirTransaccionesImportadas`:** no relee la importación cada 100 solicitudes; solo importa si se borra a la persona a mitad.
- **Riesgo aceptado (ADR 0028), permisos por atributo (revisión de seguridad de la etapa 9, R2):** `LeadingKeys USER#*` no limita la SK: un fallo de código de cualquier rol con acceso a `finanzas-datos` podría leer o tocar otros ítems de la persona. Valorar para **todos** los roles condiciones `dynamodb:Attributes` / `dynamodb:Select = SPECIFIC_ATTRIBUTES` al codificar los roles en la etapa 10 (ADR 0038) (en resumen-ia ya hay defensas en el código, ADR 0026).
- ~~**Publicador desplegado con código antiguo (visto en la etapa 9):** `finanzas-publicador-eventos` tiene `xkb0upE+…`; el zip de hoy da `JAJntJBw…`. Difieren 7 archivos de `recurrentes` (correcciones de la etapa 7) y `transacciones` (validación de `TICKET` en la API, etapa 8) que el publicador no ejecuta: las E2E de las etapas 7 y 8 pasaron con él. Redesplegarlo (`update-function-code`, con confirmación) antes de la etapa 10, para que lo desplegado coincida con el repositorio. Desde la etapa 9 el zip de plataforma excluye `plataforma/borrado`.~~ **Hecho en el mantenimiento 01 (A1).**
- ~~**Alarma del Scheduler (etapa 9):** una alarma sobre `InvocationDroppedCount` y `TargetErrorCount` de `AWS/Scheduler` habría detectado el primer día que los recurrentes no se ejecutaban (09/12 a 13/12, ver ADR 0023). Hay 10 alarmas (las gratuitas): decidir cuál se cambia por esta.~~ **Hecho en el mantenimiento 01 (A2).**
- **Revisión del cierre de la etapa 8 (recomendaciones no bloqueantes, para más adelante):**
  - ~~**Seg R2:** borrar la foto en cuanto la IA la ha leído (nadie la vuelve a usar); hoy se queda 30 días. Actualizar `producto.md` y el ADR 0024 si se hace.~~ **Hecho en el mantenimiento 01 (B1).**
  - ~~**Seg R3:** `compartido/texto.py` no bloquea los caracteres de control C1 (`\x80-\x9f`, salvo `\x85`) en textos de una línea. Afecta al comercio leído por la IA y a nombres y notas. Ampliar el rango y añadir un test.~~ **Hecho en el mantenimiento 01 (B1).**
  - ~~**Seg R4:** `leer_clave` y el consumidor de eventos de tickets: exigir que el usuario tenga forma de UUID, como `identidad.py`.~~ **Hecho en el mantenimiento 01 (B1)**, en los 7 lectores de eventos y las 2 claves de S3 (`compartido.ids.es_sub`).
  - **Arch R1:** `crear_con_cupo` da 409 `conflicto` si el `TransactionConflict` es del cupo (dos fotos distintas a la vez): distinguir la posición y reintentar.
  - **Arch R2:** firmar la URL antes de crear el ticket (si la firma fallara, el reintento daría 409 sin URL).
  - **Arch R3:** el contador `RECEIPTQUOTA#` (como `IMPORTCUPO#`) no lleva `schemaVersion` ni fechas: añadirlos o documentar la excepción de los contadores en `modelo-datos.md`.
  - **Arch R4:** `item_ticket.desde_item` no comprueba que `id` coincida con la SK; test "sin `schemaVersion`".
  - **Arch R5:** métrica `LecturasImposibles` por motivo: un `ID_MODELO` mal escrito deja todos los tickets `FALLIDO` sin aviso.
  - **Arch R6:** guardar el `correlationId` de la petición en `RECEIPT#` y usarlo en el procesador; unificar si se registra el id del ticket.
  - **Arch R9:** filtrar de la lista los tickets ya caducados (`expira_en <= ahora`).
  - **Arch R10:** tests de `29/02` (bisiesto y no) y del límite de un año con un 29 de febrero de por medio.
  - ~~**Arch R11 / ADR 0024:** un ticket en `PROCESANDO` sin salida (foto que no llegó o mensaje en fallidos): un plazo (`procesandoDesde`) tras el que la web deje descartarlo.~~ **Hecho en el mantenimiento 01 (B2)**: plazo de 30 min calculado al leer y, en la web, rellenar a mano a los 20 s (ADR 0024).
  - **Segunda revisión de arquitectura (B1 resuelto):** test de que `PLANTILLA` no deja guarda (aplicado, junto con el de `TICKET`); la transacción de la prueba real desde el móvil del 10/12/2026 se creó antes de la corrección y **no tiene guarda `TXID#`** (su ticket ya está `CONFIRMADO`: riesgo nulo; si se quiere, escribir su guarda a mano).
  - **(Lo edita el usuario)** CLAUDE.md, sección 4 "Coste": "concurrencia reservada 2" → `MaximumConcurrency = 2` en el mapeo de la cola (ADR 0025).
  - ~~**Probar `apagar-app.sh` / `encender-app.sh`** con la cola de fotos (lo ejecuta el usuario).~~ **Hecho en el mantenimiento 01 (A3).**
- **De la etapa 4 (abiertos):**
  - **Editar un movimiento** desde la lista (fuera de la etapa por decisión del usuario).
  - **MFA:** la pantalla de activación y el reto TOTP existen y tienen tests, pero no se han probado contra Cognito: el propietario no quiere activarlo aún. Probarlo cuando alguien lo active.
  - Si caduca una invitación (3 días): `admin-create-user --message-action RESEND`.
- **CSP (revisión de seguridad de la etapa 4, R2):** añadir `trusted-types 'none'` a la política de cabeceras, tras comprobar en Safari y Chrome que ni React ni Amplify crean ninguna política de Trusted Types. Si Amplify crea una, `trusted-types <nombre>`.
- **Frontend (revisión de seguridad de la etapa 4):** `esErrorDeRed` toma cualquier `TypeError` por un fallo de red; un fallo de programación de ese tipo acabaría en reintentos (inocuos, con la misma clave, pero esconden el error). Marcar los errores que salen de `fetch`.
- ~~**API (etapa 5, C3):** ninguna ruta envía `Cache-Control`. Valorar `Cache-Control: no-store` en todas las respuestas con datos de la persona (transacciones, plantillas, informes), para que no queden en la caché del navegador ni de un proxy.~~ **Hecho en el mantenimiento 01 (B1)**: `compartido/sin_cache.py` en las 7 APIs.
- ~~**CORS (R4 de seguridad):** valorar quitar `http://localhost:5173` de `AllowOrigins` cuando no se desarrolle (riesgo aceptado en el ADR 0014).~~ **Resuelto en la API** (mantenimiento 02, C3; comprobado en la auditoría de la mejora 04). El CORS del bucket de importaciones (Sec R6, más abajo) no se comprobó en esa auditoría.
- **Cada servicio de AWS nuevo:** añadir su `mypy_boto3_<servicio>` a `banned-api`, con los imports dentro de `if TYPE_CHECKING:`.
- **De la etapa 5 (abiertos):**
  - ~~**Contador `usos` de las plantillas** (ADR 0018)~~: hecho en la etapa 6.
  - Cada Lambda nueva que use idempotencia: su propio prefijo fijo (`key_prefix`) y su `LeadingKeys` en `finanzas-idempotencia`.
  - ~~Los techos de capacidad de las tablas y el throttling de la API~~: resuelto en la etapa 6 (ADR 0019).
  - **(Lo edita el usuario)** CLAUDE.md: `backend/plataforma/` en la estructura (sección 5) y la excepción de importación en la 3.2 (solo `plataforma/` y `migraciones/` importan `contextos.<x>.publicacion`, ADR 0015).
- **Antes de la primera migración que reescriba datos:** ~~comprobar la cuenta esperada y pedir `[s/N]` (R1)~~ hecho en la etapa 5 (C4); exigir una copia (`create-backup`) en las migraciones que reescriben, p. ej. `REESCRIBE_DATOS = True` + `--copia <arn>` (seguridad, R2); ~~que sus errores no incluyan ítems, importes ni `sub`; una migración no hace nada al importarse~~ (hecho en C4).
- ~~**Antes de la etapa 6 (importación):**~~ resuelto con la guarda `TXID#` (ADR 0020, E7). IDs deterministas reutilizados tras un borrado: informes ocultaría la transacción recreada durante 30 días (ADR 0017, "Limitación conocida"). Decidir una clave de orden que no se reinicie.
- **Concurrencia de Lambda** (para la etapa 8, **decidido: D1**, `MaximumConcurrency` en lugar de reservar; lo demás sigue abierto): la cuenta tiene **10** de concurrencia de Lambda y Lambda exige dejar siempre 10 sin reservar, así que hoy **no se puede reservar concurrencia** (CLAUDE.md pide 2 en las Lambdas de Bedrock). Pedir el aumento en Service Quotas (`L-B99A9384`, gratis) o decidir otra protección de coste (comprobado el 2026-12-03 con `get-account-settings`). **Etapa 6:** la importación de 500 filas frenó hasta 7 invocaciones asíncronas (reintentadas sin pérdidas) y la limpieza masiva de la prueba, cientos: con más concurrencia desaparecería el riesgo de 503 en la API durante una importación.
- ~~**Etapa 9:** `borrar-usuario.sh` no puede borrar los registros de `finanzas-idempotencia` (su clave es un hash, no se buscan por usuario). Caducan solos en 24 h más el retraso del TTL; ya está explicado en `docs/producto.md`, "Privacidad".~~ **Resuelto en la etapa 9** (el borrado lo recuerda; ADR 0027).
- ~~**Etapa 9 (revisión de seguridad de la etapa 7, R4):** `borrar-usuario.sh` debe dar de baja la suscripción de la persona al tema `finanzas-avisos` (su email vive ahí, no en DynamoDB).~~ **Hecho en la etapa 9** (ADR 0027).
- **Cuando convenga:** ~~un test que falle si el `Logger` se crea con `log_event=True` o el `Tracer` con `capture_response=True` (seguridad, R9; la prohibición ya está en el ADR 0008)~~ **hecho en la mejora 04 (FF-18, `log_event=False` y `capture_response=False` explícitos)**; test de la paginación del registro de migraciones; capturar en `__main__.py` los errores de AWS y de upcasters (incluida la llamada a STS) con un mensaje claro; renombrar `CadenaDeUpcasters.actualizar` a `a_version_actual`.
- **Revisión de la etapa 3 (cuando convenga):** `"authorizerError":"$context.authorizer.error"` en el formato de los logs de acceso (sin claims); regla TID251 que impida importar `compartido.identidad` desde `dominio/` y `aplicacion/`; **(lo edita el usuario)** añadir `identidad`, `mes`, `etag` y `enteros` a la lista de `compartido/` de CLAUDE.md, sección 5.
- **Recurrentes (ADR 0023), para más adelante:** ~~etiquetas en los recurrentes~~ (hecho en el mantenimiento 02, B4); "recurrentes pendientes" en la proyección de informes (D4: hacen falta eventos de recurrentes y una copia en informes); la limitación de cambiar `diaDelMes` a un día ya pasado de un mes sin generar (se recupera con `{"hoy": ...}`).
- **Guardián (lo edita el usuario):** también da falso positivo con `"cron(...)"` y `at(...)` entre comillas (se esquivó con `--cli-input-json`) y con `$((...))` (etapa 7).
- **(Lo edita el usuario) CLAUDE.md 3.5, "Avisos y emails":** cambiar el ejemplo `ultimoAvisoMes` por `AVISOPRES#<categoria>#<YYYY-MM>` (ADR 0022, punto 2).
- **Harness (lo edita el usuario):**
  - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
  - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - El guardián da falsos positivos con `aws`/`git` como palabras sueltas (también entre comillas invertidas dentro de un texto) y con comandos `aws` partidos con `\` en varias líneas. También con un **paréntesis dentro de un texto entre comillas** (`--description "... (etapa 2)"`): lo toma por una subexpresión y corta el comando antes de `--profile` (etapa 2), y con `aws login` entre comillas invertidas dentro de un heredoc. También con la aritmética de la shell (`$((...))`, etapa 2). También con un **`;` dentro de un texto entre comillas** (el mensaje de invitación de Cognito, etapa 3): lo toma por un separador de comandos y corta antes de `--profile`.
- **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
- **Revisión de arquitectura de la etapa 5:**
  - ~~**B1 (resuelto documentándolo):** el relleno (migración 0002) no recupera borrados ni etiquetas quitadas que se pierdan. **Reconciliación pendiente** (una migración 0003 o un script): por usuario y mes, lápida en cada `INFTX#` viva sin `TX#` y en cada `TAG#` que no esté en las etiquetas actuales de su `TX#`, con `versionTx` y `<=`, y recálculo del mes. Hacerla antes de depender de informes para algo que importe, o en cuanto la cola `finanzas-publicador-fallidos` reciba un mensaje.~~ **Hecho en el mantenimiento 02 (B3)**: `scripts/reconciliar-informes.sh`.
  - **R2 (opcional):** mover `leer_cambio` de `informes/entrada/` a `informes/aplicacion/` (lo usa también la migración 0002).
- **Revisión de seguridad de la etapa 5:**
  - ~~**Etapa 9:** `borrar-usuario.sh` debe tener en cuenta las colas de fallidos de los proyectores (excepción en `producto.md`, "Privacidad"): como mínimo, avisar si no están vacías; con datos solo de prueba, `purge-queue`.~~ **Hecho en la etapa 9** (avisa de las colas con mensajes, ADR 0027).
  - **M4:** sin concurrencia reservada, una ráfaga de eventos (una importación CSV en la etapa 6 o 7) podría dejar sin capacidad a las APIs (429). Reservar 1 o 2 a cada proyector cuando la cuenta lo permita (ver "Antes de la etapa 8").
  - **M5:** la limpieza E2E de informes espera 15 s fijos: si un evento llegara más tarde, quedaría un ítem de prueba (el script imprime el recuento). Valorar una segunda espera y un error si quedan.
- **Revisión de la etapa 6 (recomendaciones no bloqueantes, para más adelante):**
  - **Arch R2:** nombres de atributos poco uniformes entre contextos (`creadaEn`/`creadoEn`, `actualizadaEn`/`actualizadoEn`). Unificarlos solo con una migración y subiendo `schemaVersion`, no a mano.
  - **Arch R3:** `IMPORT#` no lleva `version` (bloqueo optimista). Hoy no hace falta (solo cambia por transiciones condicionales de estado); añadirla si alguna vez se edita.
  - ~~**Arch R4:** una importación que se quede en `PROCESANDO` (la Lambda muere y los reintentos se agotan) no tiene salida: valorar un "plazo" (`procesandoDesde`) tras el que la web la muestre como fallida y se pueda reintentar.~~ **Hecho en el mantenimiento 01 (B2)**: plazo de 90 min calculado al leer (ADR 0020).
  - **Arch R6:** si se pierde la respuesta de `POST /v1/importaciones/url-subida`, el reintento con otra `Idempotency-Key` da 409 (`ImportacionYaExiste`) y gasta otro cupo con otro id. Valorar devolver la URL de nuevo si la importación sigue esperando el archivo.
  - **Arch R7:** más tests de cambio de fecha en los consumidores de eventos (huellas y usos). La solicitud repetida tras mover ya está cubierta (A-B1).
  - ~~**Sec R3:** validar que el `sub` de la PK es un UUID en los lectores de eventos y de S3 (hoy se confía en que viene de nuestra propia clave o del token).~~ **Hecho en el mantenimiento 01 (B1).**
  - **Sec R4:** el informe de una importación con muchos errores y posibles duplicadas podría acercarse a los 400 KB de un ítem de DynamoDB. Acotar la lista (p. ej. las 100 primeras y un total).
  - **Sec R6:** el CORS del bucket de importaciones admite `http://localhost:5173`, como la API (riesgo aceptado del ADR 0014). Quitarlo cuando no se desarrolle.
  - **Sec R7:** añadir `aws:SourceArn` (la acción de Budgets) a la confianza del rol `finanzas-budgets-accion`, si Budgets lo envía (comprobarlo en la documentación).
  - **Segunda revisión (07/12/2026), sin bloqueantes. Aplicado:** la guarda toma la hora de la transacción (Arch R4), la fila del ADR 0020 (Arch R5), el caso límite documentado en E6 (Arch R3), los docstrings precisados y el lector de `IMPORT#` sin valores en los errores (Sec R1 y R3). Para más adelante:
    - **Arch R1 y R2:** condiciones de `schemaVersion` en las escrituras parciales (`empezar_proceso`, `terminar`: `AND schemaVersion = :actual`) y en las escrituras a ciegas de huellas y marcas de uso (`schemaVersion <= :actual`), para que un código viejo no mezcle ni rebaje un ítem más nuevo. Hoy solo hay v1: hacerlo antes de la primera v2.
    - **Sec R1 (con Arch R4):** una reserva con plazo (`procesandoDesde`) para que un evento duplicado del mismo archivo no procese en paralelo y una importación atascada pueda reintentarse.
  - ~~**Rol del procesador sin `s3:ListBucket`**~~ (segunda revisión de seguridad, R2): aplicado el 08/12/2026 con la aprobación del usuario, solo sobre el bucket de importaciones. Commit en la rama de la etapa 7.
  - **Factura:** a partir del 08/12/2026, comprobar si se cobraron los 401 del experimento del 07/12 (peticiones de HTTP API facturadas frente a `Count`). Cierra el bloque A.
  - ~~**Probar de nuevo** `apagar-app.sh` / `encender-app.sh` (lo ejecuta el usuario): ahora también la notificación de S3 y el mapeo de la cola, con sus comprobaciones.~~ **Hecho en el mantenimiento 01 (A3).**
  - **Sec R8:** inyección de fórmulas en CSV: **no aplica**, la app solo lee CSV y nunca genera uno. Revisarlo si algún día exporta.
- **Guardián (casos de prueba):** ~~casos de `scripts/probar-hooks-agentes.sh` para `calidad-tras-editar.sh`, `contexto-sesion.sh` y los `PROHIBIDOS` existentes~~ **hecho en la mejora 04 (H-14)**, 354/354.
- **Colas de fallidos sin alarma (ADR 0016), sigue abierto (la mejora 04 no lo tocó; 6 colas sin alarma propia por el tope de 10 alarmas gratuitas):** valorar una alarma de CloudWatch sobre `ApproximateNumberOfMessagesVisible` de las tres colas `…-fallidos` (con aviso por SNS cuando exista `finanzas-avisos`, etapa 7).
- ~~**Cost Anomaly Detection**~~: hecho en la etapa 6.
- **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.
- **De la mejora 04 (v2.1), abiertos:**
  - **Rama de Vitest del hook `ejecutar-test-editado.sh` sin probar en el CI:** el job `harness` no instala el frontend, así que esa rama solo se prueba en local. Riesgo bajo, aceptado. `scripts/probar-hooks-agentes.sh` ahora informa de los casos omitidos: 355/355 con 0 omitidos en local y 353/353 con 2 omitidos en el CI.
  - **Retirar el índice `TAG#` y `finanzas-proyector-etiquetas`** en una mejora propia (H-02, ADR 0017 enmendado): migración que borra los `TAG#`, y quitar proyector, regla, rol, cola y alarma, con copia previa (PITR) y su revisión. Libera una de las 10 alarmas.
  - **Well-Architected Tool:** carga de trabajo con la lente Serverless en `eu-west-3` (no existe en `eu-south-2`), en un bloque posterior, contestando el cuestionario con las evidencias de `docs/v2/04-auditoria.md`. Gratis, solo para el portfolio.
  - **Activar C90 en `backend/pyproject.toml`** cuando el usuario lo apruebe: con el umbral 10 marca 8 funciones sobre 10 (las `crear_app` de informes, plantillas, presupuestos, recurrentes, tickets y transacciones, `Ticket.__post_init__` y `leer_solicitud`). Mientras, vigila el trinquete de `test_complejidad.py` (ADR 0035).
  - **Regla de archivo `github-oidc-esperado` (Access Analyzer):** filtra solo por tipo y nombre de rol, así que archivaría también un hallazgo futuro de esos dos roles si su confianza se ampliara en AWS. La deriva de IAM (plan 6.2) sigue siendo manual: valorar añadir `principal.Federated` al filtro o una comprobación de IAM a `scripts/comprobar-deriva.sh`.
  - **Para el usuario (harness y CLAUDE.md, grupo ii):** quitar Grep y Glob de los agentes (H-19); quitar `aws s3 ls:*` del `allow` (H-20); decidir sobre el bucket ajeno `tf-lab-website-15bc8625` (H-25); la excepción de contadores y marcas con TTL en CLAUDE.md 3.4 (ADR 0035, punto 7); el texto "Una etapa a la vez" de `contexto-sesion.sh` (ahora son bloques); y que el hook de rutas del `implementador` le deje ejecutar desde `backend/` (en esta mejora no pudo ejecutar nada y sobrescribió `calendario.py`: lo detectó mypy y lo reconstruyó el hilo principal).
  - **D3:** mirar el coste del mes en la consola de Billing (solo lectura, gratis) y anotarlo.
  - **Documentación aceptada (grupo iii):** H-11 (contadores sin `schemaVersion`, ADR 0035), H-12 (guarda `TXID#`), H-18 (`correlation_id` de importación, junto al riesgo de tickets) y el trail de CloudTrail (el historial de 90 días es el control detective aceptado).
