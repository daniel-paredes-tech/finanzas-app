# Mejora 04: auditoría de buenas prácticas (17/12/2026)

- **Rama:** `mejoras/04-actualizacion-v2.1`. Plan y rúbrica: `docs/v2/04-actualizacion-v2.1.md` (secciones 3 y 4).
- **Fuentes:** tres `revisor` en paralelo (grupos A, B y C, los tres con `Veredicto: SIN BLOQUEANTES`), los comandos de AWS de solo lectura de la sección 6 del plan (hilo principal, 17/12/2026) y la verificación local.
- **Reglas que se han cumplido:** solo lectura; ningún ítem `USER#` leído; en los logs solo recuentos; sin emails, `sub` ni ID de cuenta en este documento (se escribe `<CUENTA>` y `<API>`).
- **Marco:** AWS Well-Architected Framework (seis pilares) y Serverless Applications Lens, adaptados a una cuenta del plan gratuito (plan, sección 2.4).
- **Identificadores:** cada hallazgo tiene un ID estable `H-NN` que no cambia aunque se reordene el documento (sustituye al formato `H-P<n>-<m>` del borrador del plan). Lo que ya estaba aceptado en un ADR o en "Pendiente" se marca **CITADO** y no cuenta como hallazgo.

## 1. Resumen

**En una frase:** ningún bloqueante, 4 importantes y 21 menores en 25 hallazgos; 7 principios cumplen, 5 quedan en parcial (2 de ellos solo por riesgos ya aceptados). El único fallo con efecto visible para las personas usuarias es H-01 (CORS sin `if-none-match`: no se puede **crear** un presupuesto desde la web).

**Tras la decisión del usuario (17/12/2026):** H-07 pasa a riesgo aceptado (sección 4), así que quedan **4 importantes y 20 menores**; la fila P3 y el total ya lo reflejan. Lo aprobado está en la sección 6 y en el plan, sección 13.1.

**Durante la v2.1 (20/12/2026):** H-22 pasa a **CITADO** (el ADR 0016, punto 4, ya elegía 4 días), así que la auditoría queda en **4 importantes y 19 menores**.

**Dos valoraciones en la tabla:** la columna "Auditoría (17/12/2026)" es la valoración de la auditoría, antes de cualquier corrección, y no se reescribe; la columna "Cierre v2.1 (20/12/2026)" es la **vigente**, tras las correcciones (detalle en la sección "Resultado de la v2.1"). La evidencia y los recuentos B / I / M son los de la auditoría.

| # | Principio | Pilar WA | Auditoría (17/12/2026) | Cierre v2.1 (20/12/2026) | Evidencia principal | B / I / M | Riesgos aceptados citados |
|---|---|---|---|---|---|---|---|
| P1 | Responsabilidad única | Excelencia operativa | **Cumple** | **Cumple** | un `ejecutar` por archivo (`plantillas/aplicacion/crear_plantilla.py:20`); handlers que traducen (`transacciones/entrada/api.py:122-193`); 22 Lambdas, una por contexto y disparador (6.3) | 0 / 0 / 1 | catálogos copiados con test; `reloj.py` por contexto; `compartido/cupo.py` (ADR 0019) |
| P2 | Bajo acoplamiento | Fiabilidad | **Cumple** | **Cumple** | ruff TID251/TID252 (`backend/pyproject.toml:63-97`); `test_reglas_de_capas.py:28, 86, 104, 163, 181`; frontend solo con tipos de openapi (`frontend/src/api/cliente.ts:1-9`) | 0 / 0 / 1 | `plataforma` importa `publicacion/` (ADR 0015); migraciones y borrado (ADR 0027); staging contra producción (ADR 0033); `leer_cambio` en `entrada/` (etapa 5 R2) |
| P3 | Fácil de cambiar | Excelencia operativa | **Parcial** | **Cumple** (H-01 y H-04 arreglados, H-02 documentado) | `os.environ` solo en `entrada/` y `__main__.py`; 27/27 roles idénticos a `infra/politicas/` (6.2); 99/99 recursos en el registro (6.13); 4.274 tests en verde | 0 / 3 / 2 (H-07 aceptado) | sin Terraform (ADR 0028); Lambdas a mano (ADR 0032); boto3 del runtime (ADR 0010) |
| P4 | Versionado de datos | Fiabilidad | **Parcial (aceptado)** | **Parcial (aceptado)** | upcasters que rechazan lo desconocido (`compartido/upcasters.py:79-94`); `version = :esperada` (`transacciones/infraestructura/repositorio_dynamodb.py:141`); 412 probado (`tests/integracion/transacciones/test_api.py:518`); `migrar.sh --simular`: nada que aplicar | 0 / 0 / 2 | `RECEIPTQUOTA#`/`IMPORTCUPO#` (etapa 8 Arch R3); `IMPORT#` sin `version`; `If-None-Match` (ADR 0022) |
| P5 | Idempotencia | Fiabilidad | **Cumple** | **Cumple** | 5 POST con `clave_de_idempotencia` y 422 con otro cuerpo (`test_api.py:177`); guarda `TXID#` en la misma transacción (`repositorio_dynamodb.py:153-235`); recálculo sin `ADD`; marca antes del efecto | 0 / 0 / 0 | perder uno o mandar dos (ADR 0022, 0026); 409 de `crear_con_cupo`; `esErrorDeRed` |
| P6 | Rate limit y abuso | Fiabilidad, Seguridad, Coste | **Cumple** | **Cumple** | 1/5 por defecto y 15/15 GET a 5/10 (6.5); cupo en 7/7 APIs con 429 y `Retry-After` (`compartido/cupo.py:84-89`); techos en las tablas (6.6); `MaximumConcurrency` 2 (6.4); Budgets con 22/22 roles (6.12) | 0 / 0 / 1 | atacante sin token (ADR 0019); sin WAF; concurrencia 10 (ADR 0025) |
| P7 | Harness agéntico | Excelencia operativa | **Parcial** | **Cumple** (H-19 y H-20 pendientes del usuario) | `probar-hooks-agentes.sh` 322/322; CI con `permissions: {}`, acciones por SHA, OIDC solo en el despliegue (`test_ci_workflows.py`) | 0 / 1 / 4 | hooks frente a un agente decidido (ADR 0031); sin protección de ramas (ADR 0032); `PROHIBIDOS` y falsos positivos ("Pendiente") |
| P8 | Observabilidad | Excelencia operativa | **Parcial (aceptado)** | **Parcial (aceptado)** | Logger con `correlation_id` 22/22; Tracer con `capture_response=False` 20/20; propagación por el outbox (`plataforma/publicador/aplicacion/evento_de_dominio.py:33`); 21 métricas; 10 alarmas OK (6.12) | 0 / 0 / 2 | 6 colas de fallidos sin alarma propia (ADR 0016, "Pendiente"); `correlationId` del ticket (etapa 8 Arch R6) |
| P9 | Seguridad en AWS | Seguridad | **Parcial** | **Parcial (aceptado)** (H-23 y H-24 hechos) | root con MFA y sin claves, admin sin claves (6.1); 28 políticas sin avisos de Access Analyzer (6.2); 21 `Resource: "*"` todos justificados; 29 rutas JWT (6.5); identidad del access token (`compartido/identidad.py:33-43`) | 0 / 0 / 3 | `LeadingKeys` sin SK (ADR 0028); TLS de CloudFront (ADR 0014); budgets-accion sin `SourceArn` (Sec R7); tag `v*` en GitHub (ADR 0032); `trusted-types` |
| P10 | Fiabilidad | Fiabilidad | **Cumple** | **Cumple** | PITR 35 días y protección contra borrado (6.6); 10 consumidores asíncronos con reintentos y `OnFailure` (6.4); 13 colas con 0 mensajes (6.9); publicador que se para en el primer fallo (`publicar_cambios.py:57-61`) | 0 / 0 / 1 (0 con H-22 CITADO) | una región (ADR 0028); concurrencia 10; PITR sin ensayar |
| P11 | Coste y plan gratuito | Coste, Rendimiento, Sostenibilidad | **Cumple** | **Cumple** | 22 Lambdas arm64 256 MB (6.3); 23/23 grupos a 7 días (6.7); TTL y ciclo de vida (6.6, 6.10); Bedrock sin registro (6.11); nada prohibido en el inventario (6.13) | 0 / 0 / 1 | alarma con expresión (mantenimiento 03); 401 que quizá se cobran (ADR 0019) |
| P12 | Privacidad | Seguridad | **Cumple** | **Cumple** | **0 coincidencias** en 9 consultas de Logs Insights sobre 23 grupos (6.8); a la IA solo imagen y agregados (`extractor_bedrock.py:54-60`, `datos_para_la_ia.py:15-43`); borrado de toda la PK (`plataforma/borrado/infraestructura/datos_dynamodb.py:33-48`) | 0 / 0 / 2 | PITR conserva 35 días (ADR 0029); Bedrock en la UE (ADR 0024, 0025); `sub` en el ítem de cupo |
| | **Total** | | 7 cumplen, 5 parciales | **9 cumplen, 3 parciales aceptados** (P4, P8, P9); ninguno en "falta" | | **0 / 4 / 20** (21 antes de aceptar H-07; 19 con H-22 CITADO) | |

Pendiente del usuario (no cambia la valoración): **coste del mes** (D3, consola de Billing). El historial del CI ya está comprobado (5, fila 6.14).

### Por qué cada "Parcial" (auditoría del 17/12/2026; al cierre, ver "Resultado de la v2.1")
- **P3:** el contrato y lo desplegado no coinciden en CORS (H-01), 8 contextos (19 Lambdas) no llevan el código de `main` (H-04) y hay un índice que nadie lee (H-02).
- **P4 (aceptado):** solo faltan excepciones ya aceptadas (contadores sin `schemaVersion`) y dos de la misma familia sin documentar (H-11, H-12).
- **P7:** la regla "sin secretos en docs, registro, ADRs y tests" solo la vigilan los hooks de los subagentes, no el CI (H-03).
- **P8 (aceptado):** 6 colas de fallidos sin alarma propia por el tope de 10 alarmas gratuitas (ADR 0016).
- **P9:** falta el bloqueo de acceso público **a nivel de cuenta** (H-23), gratis y de un comando.

## 2. Evidencia positiva por principio

Lo que demuestra que la app está bien construida. Todo es comprobable: una ruta con línea, un test o la salida de un comando de la sección 6 del plan.

### P1. Responsabilidad única
- Un caso de uso por archivo, una clase con `ejecutar` que se llama como el archivo: `plantillas/aplicacion/crear_plantilla.py:20`, `transacciones/aplicacion/registrar_transaccion.py:15`.
- Los handlers solo traducen: `transacciones/entrada/api.py:122-193` y `tickets/entrada/procesador.py:55-94` convierten la entrada en una llamada al caso de uso; la validación del borde vive aparte, en `peticion.py`.
- Un `handler` por módulo de `entrada/` y 22 Lambdas desplegadas, una por contexto y tipo de disparador, cada una con su rol y su grupo de logs (6.3).
- `compartido/` sin reglas de negocio (revisor A).

### P2. Bajo acoplamiento
- Arquitectura hexagonal vigilada por el linter en cada `make lint` y en el CI: ruff TID251 (`dominio/`, `aplicacion/` y `compartido/` sin AWS) y TID252 (`backend/pyproject.toml:63-97`).
- Reglas entre contextos con tests: `backend/tests/unit/test_reglas_de_capas.py:28` (ningún contexto importa otro, con el test del propio comprobador en la línea 40) y las de las líneas 86, 104, 163 y 181.
- Outbox por DynamoDB Streams: el publicador solo usa la puerta pública de cada contexto (`plataforma/publicador/entrada/dependencias.py:28-33`).
- Puertos con dobles de prueba: `ProcesarFoto` depende de `ExtractorDeTickets` (`tickets/aplicacion/procesar_foto.py:28`), con `ExtractorFalso` (`tests/unit/tickets/dobles.py:99`) y `RedactorFalso` (`tests/unit/resumen_ia/dobles.py:133`). Cambiar Bedrock es escribir otro adaptador.
- Propiedad de los datos: cada `PREFIJO*` está en la `infraestructura/` de su dueño; `TX#` y `TXID#` solo en transacciones (ADR 0005).
- El frontend solo conoce la API: tipos generados desde `openapi.yaml` (`frontend/src/api/cliente.ts:1-9`), ninguna clave `USER#`, Amplify detrás de un puerto (`frontend/src/autenticacion/servicio.ts:26`).

### P3. Fácil de cambiar
- Configuración por entorno: `os.environ` solo en `entrada/` y en los `__main__.py`; ningún `arn:aws` en el código (revisor A). En AWS, las variables de entorno solo llevan nombres de recursos y ajustes de Powertools, ningún secreto (6.4).
- Sin deriva de IAM: los 27 roles `finanzas-*` son **idénticos** a `infra/politicas/` en permisos y confianza (`jq -S` + `diff`), una sola política en línea, ninguna adjunta, las 4 etiquetas (6.2).
- Sin deriva de inventario: 99 recursos etiquetados `Proyecto=finanzas-app` en las dos regiones, todos con las 4 etiquetas y **99/99 en `docs/registro-recursos.md`** (6.13).
- 29 rutas en API Gateway = las 29 de `openapi.yaml` (6.5).
- Empaquetado reproducible: el zip de `plataforma` coincide byte a byte con el publicador y los 2 triggers de Cognito (6.4).
- Red de seguridad: `make lint test contratos` en verde, ruff sin avisos, mypy strict sin errores en 573 archivos, **4.274 tests** (1.482 unitarios, 807 de integración, 1.033 del frontend, 952 de contratos).
- Vuelta atrás de la web ensayada (`v2.0.0` → `v1.0.0` → `v2.0.0`, mejora 03).

### P4. Versionado de datos
- Nivel 1, upcasters: rechazan un ítem sin versión o de una versión futura y no mutan el original (`compartido/upcasters.py:79-94`; tests `tests/unit/compartido/test_upcasters.py:125` y `:134`). 15 cadenas; recurrentes ya hizo un paso real v1 → v2 (`recurrentes/infraestructura/item_recurrente.py:44`).
- Nivel 2, migraciones: registro con `attribute_not_exists` (`migraciones/motor/registro_dynamodb.py:68`); `scripts/migrar.sh --simular` en AWS: "Nada que aplicar. Ya aplicadas antes: 2".
- Nivel 3, bloqueo optimista: `ConditionExpression` con `version = :esperada` (`transacciones/infraestructura/repositorio_dynamodb.py:141, 243, 272`; también en tickets), `If-Match` en cada `PUT`/`DELETE` y 412 probado (`tests/integracion/transacciones/test_api.py:518` y `:601`).

### P5. Idempotencia
- Los 5 `POST` usan `clave_de_idempotencia` (por ejemplo `transacciones/entrada/api.py:147`) con Powertools, clave `[usuario, clave]`, TTL de 24 h y 422 con otro cuerpo (`test_api.py:177`). Cada prefijo de idempotencia coincide con el `LeadingKeys` de su rol (`infra/politicas/finanzas-transacciones-api/permisos.json:34-35`).
- La guarda `TXID#` va en la misma `TransactWriteItems` que la transacción (`repositorio_dynamodb.py:153-235`, con `ALL_OLD` en `:111-112`): crear dos veces no duplica.
- Consumidores naturalmente idempotentes y proyecciones recalculadas, nunca con `ADD` (`informes/infraestructura/repositorio_copias_dynamodb.py:33-34`, `proyectar_transaccion.py:46-47`; tests `test_repositorios_comportamiento.py:95, 104` y `test_proyector_resumen.py:163`).
- Marca condicional **antes** del efecto externo (`avisar_presupuestos_superados.py:61-67`, `generar_resumenes_del_mes.py:100-108`); una foto ya leída no vuelve a llamar a la IA (`procesar_foto.py:57-61`).
- Importación sin duplicados: hash SHA-256 de la lista JSON de la fila (`compartido/ids.py:41`, `importacion/dominio/identificador.py:26-29`).
- El frontend conserva `id` y clave al reintentar (`frontend/src/comun/useEnvioIdempotente.ts:46-58`, `frontend/src/api/reintentos.ts:28`).

### P6. Rate limit y abuso
- Throttling en el stage: por defecto 1 rps / ráfaga 5 y las **15 rutas GET** a 5/10 (6.5).
- Cupo diario por persona en **las 7 APIs** (`importacion/entrada/api.py:60` y equivalentes), contador atómico condicional (`plataforma/cupo/infraestructura/contador_dynamodb.py:35-36`), 429 con `Retry-After` (`compartido/cupo.py:84-89`); tests `tests/unit/compartido/test_cupo.py` y `tests/integracion/plataforma/test_cupo_http.py`.
- Límites en el borde: cuerpo de 16 KB como máximo (`compartido/peticion_http.py:19-23, 55`); subidas firmadas con `content-length-range` y 300 s (`tickets/infraestructura/almacen_s3.py:23, 38`).
- Techos de capacidad bajo demanda: `finanzas-datos` 50 R / 25 W, GSI1 25/25, `finanzas-idempotencia` 25/25 (6.6). `MaximumConcurrency` 2 en las colas de solicitudes y de tickets (6.4).
- Freno de emergencia: `scripts/apagar-app.sh:66-99` con verificación y acción de Budgets que cubre **22/22 roles** de Lambda, en `STANDBY`, automática (6.12; `infra/politicas/finanzas-budgets-accion/permisos.json:12-38`).

### P7. Harness agéntico
- Barreras con pruebas propias: `scripts/probar-hooks-agentes.sh` **322/322** correctas (17/12/2026).
- Permisos `deny` de secretos y del propio harness en `.claude/settings.json`; el guardián falla cerrado; hooks por agente (ADR 0031).
- CI endurecido: `permissions: {}`, acciones fijadas por SHA, `persist-credentials: false`, OIDC solo en el job de despliegue; lo comprueban `backend/tests/contratos/test_ci_workflows.py` y `test_ci_politicas_github.py`.
- Papeles separados (tester, implementador, revisor de solo lectura con veredicto obligatorio); esta misma auditoría se hizo con tres revisores en paralelo.

### P8. Observabilidad
- Logger de Powertools con `correlation_id` en las 22 Lambdas; Tracer con `capture_response=False` en las 20 que lo usan; X-Ray `Active` en 20 (las 2 de Cognito en `PassThrough`, ADR 0030) (6.3).
- El `correlation_id` viaja de la petición al outbox y a los consumidores (`transacciones/entrada/api.py:285-286`, `plataforma/publicador/aplicacion/evento_de_dominio.py:33`).
- 21 métricas de negocio; 10 alarmas, todas `OK` y con acciones (6.12); logs de acceso de la API sin `sourceIp` (6.5).

### P9. Seguridad en AWS
- Identidad: se trabaja como `finanzas-admin`, nunca root; root con MFA y sin claves; el único usuario IAM **no tiene claves de acceso** (`aws login`, ADR 0004) y lleva un `Deny` de pago (6.1).
- Mínimo privilegio: un rol por Lambda; los 21 `"Resource": "*"` están todos en un `Sid` `*NoAdmiteRestringirPorRecurso` (X-Ray, `ListStreams`); Access Analyzer `validate-policy` **sin avisos** en las 28 políticas de identidad y en las confianzas salvo GitHub (CITADO, ADR 0032) (6.2).
- Invocaciones con `SourceArn` concreto (API por ruta, reglas, bucket, user pool) (6.4); confianzas del Scheduler con el ARN del grupo; OIDC con `sub` exacto.
- Datos: 4 buckets con Block Public Access completo, `BucketOwnerEnforced`, cifrado; CloudFront con OAC, solo HTTPS y la política de cabeceras igual a `infra/cloudfront/cabeceras-seguridad.json` (6.10). Cognito con protección contra borrado, `PreventUserExistenceErrors`, revocación de tokens y solo SRP (6.11). SSM guarda el **hash** del código de invitación, no el código.
- El usuario sale siempre del access token, con `token_use=access` y formato UUID (`compartido/identidad.py:33-43`).

### P10. Fiabilidad
- `finanzas-datos` con PITR de 35 días y protección contra borrado; `finanzas-idempotencia` con protección y sin PITR (datos de 24 h, coherente) (6.6).
- Stream del publicador con bisect, 3 reintentos, destino de fallos y `ReportBatchItemFailures`; el publicador se para en el primer fallo y respeta el orden (`publicar_cambios.py:57-61, 71-81`, `publicador/entrada/handler.py:80-84`); `PutEvents` parcial tratado (`publicador_eventbridge.py:46-53`).
- 10 consumidores asíncronos con 2 reintentos, edad máxima acotada y `OnFailure` a su cola (6.4); 8 reglas y 2 cronogramas con DLQ propia (6.9); **13 colas con 0 mensajes**.
- Estados atascados con salida: 30 min en tickets (`tickets/dominio/ticket.py:120`), 90 min en importación (`importacion/dominio/importacion.py:76`).

### P11. Coste y plan gratuito
- Inventario sin nada prohibido: ni NAT, VPC, KMS propio, Secrets Manager, WAF, Route 53, EC2 ni RDS (6.13).
- 22 Lambdas `python3.13`, arm64, 256 MB (6.3); 23/23 grupos de logs con 7 días (6.7); TTL en las dos tablas (6.6); ciclo de vida de 1 día (importaciones) y 30 días (tickets) (6.10); Bedrock sin registro de invocaciones (6.11).
- Presupuesto de 3 $ sin créditos y corte automático a 10 $ (6.12).

### P12. Privacidad
- **Evidencia directa en producción:** 9 consultas de Logs Insights (`stats count(*)`, sin imprimir mensajes) sobre los 23 grupos de los últimos 7 días (913 KB): **0 coincidencias** de `"importeCentimos"`, `"nota"`, `"comercio"`, `"concepto"`, `"email"`, `Bearer `, `eyJ`, `"authorization"` y `"event":` (6.8).
- Test de privacidad de logs (`tests/integracion/transacciones/test_api.py:683-687`); ningún `console.` en el frontend; tokens en `sessionStorage` (`frontend/src/autenticacion/amplify.ts:25`).
- A la IA solo le llega lo mínimo: la imagen en tickets (`extractor_bedrock.py:54-60`) y agregados en el resumen (`resumen_ia/infraestructura/datos_para_la_ia.py:15-43`).
- Derecho al olvido: el borrado recorre toda la partición `USER#<sub>` (`plataforma/borrado/infraestructura/datos_dynamodb.py:33-48`); los buckets de subida están vacíos (6.10).

## 3. Hallazgos

Severidad según el plan (sección 7): **bloqueante** rompe una regla de CLAUDE.md (secciones 3 o 4), la seguridad o la privacidad, o puede perder o duplicar datos; **importante** degrada un principio con un riesgo real no aceptado; **menor** es documentación, deuda o estilo sin riesgo inmediato. Esfuerzo: S (menos de una hora), M (unas horas), L (un día o más).

**No hay bloqueantes.**

### Importantes

#### H-01: CORS no admite `If-None-Match`: no se puede crear un presupuesto desde la web
- **Severidad:** importante (el único hallazgo con efecto visible para las personas usuarias).
- **Principio y pilar:** P3 (lo desplegado debe coincidir con el contrato) y P2 (el frontend solo conoce el contrato); Fiabilidad.
- **Evidencia:** `infra/apigateway/cors.json:6-11` y la API desplegada (6.5) tienen `AllowHeaders` = `authorization, content-type, idempotency-key, if-match`. El frontend crea un presupuesto con `PUT` + `If-None-Match: *` (`frontend/src/api/presupuestos.ts:33`, ADR 0022, `openapi.yaml:1106`). Comprobado con `curl -X OPTIONS` imitando al navegador: con `Access-Control-Request-Headers` que incluye `if-none-match`, la API responde 204 **sin** `access-control-allow-origin` ni `access-control-allow-headers`; con `if-match`, sí. El navegador bloquea la petición: crear un presupuesto nuevo falla, cambiar uno existente funciona. Probablemente desde la etapa 7 (09/12/2026); `cors.json` nació el 14/12/2026 (mejora 02) copiando la lista de la etapa 4.
- **Por qué nadie lo vio:** `apiFalsa.ts` del frontend no simula CORS, los tests del backend no pasan por API Gateway y ninguna regla relaciona las cabeceras del contrato con `cors.json`.
- **Qué incumple:** CLAUDE.md 3.2 (el frontend solo conoce la API por el contrato) y el ADR 0022 (la creación con `If-None-Match` no funciona desde la web).
- **Propuesta:** añadir `if-none-match` a `AllowHeaders` en `cors.json` (implementador) y aplicarlo con `aws apigatewayv2 update-api --cors-configuration file://infra/apigateway/cors.json` (hilo principal, **con confirmación**, gratis); E2E desde la web de staging: crear un presupuesto nuevo. Esfuerzo S. Sin ADR nuevo.
- **¿Cambio en AWS?:** sí (`update-api`).
- **¿Fitness function?:** **FF-23** (nueva): toda cabecera de petición que declare `openapi.yaml` (`Idempotency-Key`, `If-Match`, `If-None-Match`) está en `AllowHeaders`, y toda cabecera de respuesta que el frontend lea (`ETag`, `Location`) en `ExposeHeaders`.

#### H-02: el índice `TAG#` se escribe pero nadie lo lee
- **Severidad:** importante.
- **Principio y pilar:** P3 y P2; Optimización de costes y Excelencia operativa.
- **Evidencia:** `con_etiqueta` solo existe en el puerto `backend/contextos/informes/aplicacion/repositorio_indice_etiquetas.py:14, 44` y en su adaptador `informes/infraestructura/repositorio_indice_etiquetas_dynamodb.py:66`; ningún caso de uso ni ruta lo usa. La web filtra con `GET /v1/transacciones?etiqueta=` (`frontend/src/api/transacciones.ts:24`). El ADR 0017 (línea 44, "Lo leerá la API de etiquetas (etapa 6)") y `docs/arquitectura.md:56` ("lee etiquetas") están desactualizados. No está en "Pendiente".
- **Coste de mantenerlo:** la Lambda `finanzas-proyector-etiquetas`, su regla, su rol, su cola de fallidos, una de las 10 alarmas gratuitas (`proyector-etiquetas-fallidos`) e ítems `TAG#` con importes de cada persona (más datos que borrar, P12).
- **Qué incumple:** CLAUDE.md 3.3 (los ADRs no se contradicen con el código) y el ADR 0017.
- **Propuesta (DECISIÓN DEL USUARIO, sección 5):**
  - **(a) Documentar:** enmienda del ADR 0017 (arquitecto), corregir `arquitectura.md:56` (documentador) y una línea en "Pendiente". Esfuerzo S, sin AWS.
  - **(b) Retirar:** migración idempotente que borra los `TAG#`, quitar el proyector, la regla, el rol, la cola y la alarma (que queda libre para otra cola de fallidos), con copia previa (PITR) y ADR nuevo que sustituye al 0017 en esa parte. Esfuerzo M, con AWS y con datos reales.
- **¿Cambio en AWS?:** solo en (b).
- **¿Fitness function?:** no (es una cuestión de uso, no de estructura).
- **Decisión (17/12/2026):** (a). Enmienda del ADR 0017 escrita; la retirada queda para una mejora propia.

#### H-03: la regla "sin secretos en el repositorio" solo la vigilan los hooks de los subagentes
- **Severidad:** importante.
- **Principio y pilar:** P7 y P9; Seguridad.
- **Evidencia:** CLAUDE.md 4 prohíbe secretos en `docs/comandos/`, el registro, los ADRs y los tests. Solo lo comprueba `.claude/hooks/agentes/sin-secretos.sh`, en los 4 subagentes que escriben. Ni lo que escribe el hilo principal, ni lo que edita el usuario a mano, ni el CI pasan por ese filtro.
- **Qué incumple:** criterio "Parcial" de P7: "una regla de CLAUDE.md que solo vigila el hook y no el CI".
- **Propuesta:** un test de contratos que aplique los mismos patrones de `sin-secretos.sh` a `docs/**`, `infra/**`, `scripts/**` y `backend/tests/**` (tester; leer los patrones del propio hook para que haya una sola fuente). Esfuerzo M, sin AWS. Alternativa del usuario: añadir el hook al `PostToolUse` del hilo principal en `.claude/settings.json` (no cubre las ediciones a mano ni el CI).
- **¿Cambio en AWS?:** no.
- **¿Fitness function?:** **FF-24** (nueva).

#### H-04: 8 contextos (19 Lambdas) no llevan el código de `main` (deriva de código)
- **Severidad:** importante. Sin cambio de comportamiento hoy, pero es la segunda vez que pasa (el publicador en la etapa 9) y nada lo detecta.
- **Principio y pilar:** P3; Excelencia operativa.
- **Evidencia:** 6.4. `make empaquetar` es reproducible, pero los zips de los 8 contextos (19 Lambdas) no coinciden con lo desplegado. Descargados con `get-function` y comparados, la única diferencia es `compartido/ids.py` (anotación `-> TypeGuard[str]` en `es_sub`, en vez de `-> bool`, mantenimiento 03, 13/12/2026) y, en recurrentes, un comentario movido en `item_recurrente.py`.
- **Qué incumple:** rúbrica de P3 ("`CodeSha256` de cada Lambda igual al zip reproducible"); el riesgo aceptado del ADR 0032 es desplegar a mano, no desplegar sin saber qué hay.
- **Propuesta:** redesplegar los 8 zips con `update-function-code` (hilo principal, **con confirmación**, gratis), juntándolo con el resto de correcciones de código de la v2.1 para desplegar una sola vez; y un `scripts/comprobar-deriva.sh` de solo lectura (implementador) que empaqueta, calcula el SHA-256 y lo compara con el `CodeSha256` de cada función. Esfuerzo S.
- **¿Cambio en AWS?:** sí (código de 19 Lambdas).
- **¿Fitness function?:** no puede serlo (los tests no tienen credenciales, ADR 0031); el script se añade a la lista de comprobaciones de `/cerrar-etapa` (lo edita el usuario).

### Menores

| ID | Principio | Hallazgo | Evidencia | Propuesta | Esfuerzo | Quién | AWS |
|---|---|---|---|---|---|---|---|
| H-05 | P2 | El test de traductores públicos no carga los de recurrentes ni importación | `test_reglas_de_capas.py:142-144`; faltan `recurrentes/publicacion/traductor.py:27` e `importacion/publicacion/traductor.py:16` (ADR 0015:19) | Descubrir los traductores con `glob` en vez de una lista fija | S | tester | no |
| H-06 | P1 | Reglas de calendario en un handler | `recurrentes/entrada/ejecutor.py:74-104` (`dia_de_la_invocacion`) | Moverlo a `recurrentes/dominio/calendario.py` con sus tests sin mocks | S | tester + implementador | redespliegue |
| H-07 | P3 | Ayudas HTTP copiadas en las 7 APIs. **Aceptado (decisión del usuario, 17/12/2026)**: duplicación a propósito, ver sección 4 | `_json`, `_problema`, `_a_texto`, `_responder_con`, `usuario_del_token` y el log de arranque (p. ej. `transacciones/entrada/api.py:243-270`, `presupuestos/entrada/api.py:142-167`); `_variable` en cada `dependencias.py` | ~~Pieza `plataforma/http/entrada/` con ADR nuevo~~. No se hace: cada contexto evoluciona y se despliega por separado, y "mejor duplicar que una abstracción equivocada". Se retoma si hay que cambiar el formato de respuesta de todas las APIs a la vez | - | - | no |
| H-08 | P3 | Comentarios y ADRs desfasados | `plataforma/cupo/entrada/cupo_http.py:3-4` ("cuatro APIs", son 7); `informes/aplicacion/recurrentes_pendientes.py:3-4` y `informes/infraestructura/recurrentes_pendientes_cero.py:3` ("hasta la etapa 7"); ADR 0005:48 dice `<>` y el código usa `<` (`recurrentes/infraestructura/generacion_dynamodb.py:46`, como el ADR 0023) | Corregir comentarios (implementador) y nota en el ADR 0005 que remite al 0023 (arquitecto) | S | implementador + arquitecto | no |
| H-09 | P12 | `logger.exception` registra la cadena de excepciones ajenas (botocore) | `transacciones/entrada/api.py:216`, `importacion/entrada/api.py:105`, `informes/entrada/api.py:99`, `plantillas/entrada/api.py:173`, `presupuestos/entrada/api.py:119`, `recurrentes/entrada/api.py:170`, `transacciones/entrada/solicitudes.py:94`. Tickets ya lo hace bien (`tickets/entrada/errores_en_logs.py:4-13`). Hoy 0 coincidencias en logs (6.8) | Llevar `resumen_del_error` a una pieza común y usarlo en los 7 | S | tester + implementador | redespliegue |
| H-10 | P12 | `log_event` implícito en los 7 handlers de API | `inject_lambda_context` sin `log_event` (transacciones:289, importacion:160, informes:145, plantillas:240, presupuestos:182, recurrentes:237, tickets:195); depende de que nadie ponga `POWERTOOLS_LOGGER_LOG_EVENT` (hoy ninguna lo tiene, 6.4). Los consumidores ya lo ponen explícito. Relacionado con estado.md R9, "Cuando convenga" (CITADO el test) | `log_event=False` explícito | S | implementador | redespliegue |
| H-11 | P4 | El contador `cupo#<sub>#<día>` sin `tipoEntidad` ni `schemaVersion` | `backend/plataforma/cupo/infraestructura/contador_dynamodb.py:32-43`. Misma familia que `RECEIPTQUOTA#` e `IMPORTCUPO#` (CITADO, etapa 8 Arch R3) | Documentar la excepción "contadores de uso con TTL" en `modelo-datos.md` (documentador) y en CLAUDE.md 3.4 (usuario); declararla en `EXCEPCIONES` de FF-12 | S | documentador + usuario | no |
| H-12 | P4 | La guarda `TXID#` sin `actualizadoEn` y con `creadaEn` | `transacciones/infraestructura/repositorio_dynamodb.py:374-382` | Documentar la excepción en `docs/modelo-datos.md:25` | S | documentador | no |
| H-13 | P7 | Las pruebas del harness no corren en el CI | `.github/workflows/ci.yml:21-58`; fuera de alcance en `docs/v2/02-cicd.md:489` sin ADR | Job `harness` que ejecuta `scripts/probar-hooks-agentes.sh`, y su caso en `test_ci_workflows.py` | S | implementador (con visto bueno del usuario) | no |
| H-14 | P7 | Barreras sin caso de prueba | Sin casos para `calidad-tras-editar.sh`, `contexto-sesion.sh` ni la mayoría de `PROHIBIDOS` (NAT, KMS, WAF, `.tfstate`, `.tfvars`) | Añadir los casos de lo que ya existe; ampliar `PROHIBIDOS` sigue CITADO ("Pendiente") | S | tester | no |
| H-15 | P9 | La CSP estricta no tiene test | `infra/cloudfront/cabeceras-seguridad.json:7` | Test que exige `default-src 'none'` o `'self'`, `style-src 'self'` sin `unsafe-inline`, sin `unsafe-eval` | S | tester | no |
| H-16 | P6 | El throttling por ruta y el formato de los logs de acceso solo están en `docs/comandos/` | `docs/comandos/etapa-2.sh:86`, `etapa-6.sh:55, 132`. Lo desplegado es correcto (6.5) | `infra/apigateway/stage.json` (a partir de `get-stage`) y un test que exige 5/10 en cada `GET` del contrato y que el formato no lleve `sourceIp` | M | implementador + tester | no (solo leer) |
| H-17 | P8 | El 429 `cupo-agotado` no emite métrica | `backend/plataforma/cupo/entrada/cupo_http.py:82-89`; tickets sí (`CupoDeFotosAgotado`) | Métrica `CupoAgotado` con dimensión del tipo (lectura o escritura), sin `sub` | S | tester + implementador | redespliegue |
| H-18 | P8 | Importación usa el `id_importacion` como `correlation_id` | `importacion/entrada/procesador.py:62` | Ampliar el riesgo CITADO de tickets (etapa 8 Arch R6) a importación; arreglar los dos juntos más adelante | S | documentador | no |
| H-19 | P7 | Los agentes declaran herramientas que no existen (Grep, Glob) | `.claude/agents/implementador.md:4` y otros; solo se comprueba en `revisor` | Limpiar el frontmatter | S | usuario | no |
| H-20 | P7 | `aws s3 ls:*` permitido sin preguntar | `.claude/settings.json:39`; las claves de los buckets de subida llevan el `sub` | Quitarlo de `allow` (que pregunte) | S | usuario | no |
| H-21 | P3 | Variables de entorno poco uniformes | 6.4: `TEMA_AVISOS` en `plataforma/alta` frente a `ARN_TEMA_AVISOS`; `POWERTOOLS_SERVICE_NAME` solo en 4 de las 7 APIs | Comprobar si el código fija `service` en esas 3; si no, añadir la variable. Renombrar `TEMA_AVISOS` queda para "Pendiente" | S | hilo principal en AWS | sí |
| H-22 | P10 | **CITADO (20/12/2026), no es hallazgo.** Colas de fallidos con 4 días | 6.9; el ADR 0016, punto 4, elige 4 días por privacidad y descarta 14 | Sin cambio. Lección: leer los ADR antes de proponer | - | - | no |
| H-23 | P9 | Sin Block Public Access a nivel de cuenta | 6.10: `NoSuchPublicAccessBlockConfiguration`. Los 4 buckets sí lo tienen | `s3control put-public-access-block` con los 4 en `true` (gratis; no afecta a OAC ni a las URL firmadas) | S | hilo principal en AWS | sí (1 comando) |
| H-24 | P9 | Sin analizador de Access Analyzer ni trail de CloudTrail | 6.1: solo el historial de eventos de 90 días | Analizador de acceso externo de tipo `ACCOUNT` (D5, gratis, con regla de archivo para las confianzas OIDC de GitHub). El trail no se crea: el historial de 90 días es el control detective aceptado en el plan (2.4); se documenta | S | hilo principal en AWS + documentador | sí (si D5 = C) |
| H-25 | P11 | Bucket ajeno al proyecto en la cuenta | 6.10: `tf-lab-website-15bc8625` (us-east-1, de un laboratorio de Terraform, vacío, con su propio Block Public Access) | Decidir si se borra; fuera del registro del proyecto | S | usuario | sí (si se borra) |

Correcciones hechas en el plan durante la auditoría (no son hallazgos): el nombre de la política en línea de los roles de GitHub (6.2), la excepción de `migraciones/reconciliar_informes/__main__.py` en FF-04 y las fitness functions nuevas FF-22 a FF-26 (sección 8.2 del plan).

## 4. Riesgos aceptados citados (no cuentan como hallazgo)

| Principio | Riesgo | Dónde está aceptado | ¿Sigue igual? |
|---|---|---|---|
| P1 | Catálogos y etiquetas copiados entre contextos; un `reloj.py` por contexto | Etapa 4 (`test_etiquetas_iguales.py`) | Sí |
| P3 | Ayudas HTTP copiadas en las 7 APIs (H-07): cada contexto evoluciona y se despliega por separado; mejor duplicar que una abstracción equivocada. Se retoma si hay que cambiar el formato de respuesta de todas las APIs | Decisión del usuario, 17/12/2026 (plan, sección 13.1) | Nuevo |
| P2 | `plataforma/` importa `publicacion/`; migraciones y borrado tocan todos los contextos | ADR 0015, 0027 | Sí |
| P2 | Staging usa la misma API y los mismos datos | ADR 0033 | Sí |
| P3 | Sin Terraform; Lambdas desplegadas a mano | ADR 0028, 0032 | Sí (pero ver H-04: falta detectar la deriva) |
| P4 | `RECEIPTQUOTA#` e `IMPORTCUPO#` sin `schemaVersion` | estado.md, etapa 8 Arch R3 | Sí; H-11 y H-12 son de la misma familia |
| P4 | `IMPORT#` sin `version` (solo transiciones condicionales) | estado.md, etapa 6 Arch R3 | Sí |
| P4 | Escrituras parciales sin condición de `schemaVersion` hasta la primera v2 | Etapa 6, Arch R1 y R2 | Sí |
| P4 | `PUT` de presupuestos con `If-None-Match: *` | ADR 0022:14 | Sí en el backend; en la web no funciona (H-01) |
| P4 | IDs deterministas reutilizados tras un borrado | ADR 0017 | Sí |
| P5 | "Perder uno o mandar dos" en los emails; resumen atrasado | ADR 0022, 0026 | Sí |
| P5 | 409 de `crear_con_cupo` si el conflicto es del cupo | Etapa 8 Arch R1 | Sí |
| P5 | `esErrorDeRed` toma cualquier `TypeError` | estado.md, etapa 4 | Sí |
| P5 | Idempotencia no borrada por persona (caduca en 24 h) | ADR 0027 | Sí |
| P6 | Atacante sin token sin techo propio; sin WAF | ADR 0019 | Sí |
| P6, P10 | Concurrencia de la cuenta 10, sin reservar | ADR 0019, 0025 | Sí (6.3: 10) |
| P10 | Colas de fallidos con 4 días de retención (H-22), por privacidad; 14 días descartado | ADR 0016, punto 4 | Sí (citado el 20/12/2026) |
| P7 | Los hooks no frenan a un agente decidido; falsos positivos del guardián; ampliar `PROHIBIDOS` | ADR 0031; estado.md "Pendiente" | Sí |
| P7, P9 | Sin protección de ramas en GitHub Free | ADR 0032 | Sí |
| P8 | Colas de fallidos sin alarma propia (6: alertas-presupuesto, contador-usos-plantillas, copia-resumen-ia, ejecutor-recurrentes, generador-resumen-ia, tickets), mitigado en parte por `finanzas-lambda-errores` | ADR 0016; estado.md "Colas de fallidos sin alarma" | Sí; si se elige H-02 (b), queda una alarma libre |
| P8 | `correlationId` del ticket | estado.md, etapa 8 Arch R6 | Sí; H-18 lo amplía a importación |
| P8, P9 | Alta (Cognito) sin X-Ray | ADR 0030 | Sí (6.3: `PassThrough`) |
| P9 | `LeadingKeys` no limita la SK | ADR 0028 | Sí |
| P9 | Rol de producción de GitHub por `refs/tags/v*` (aviso `SPECIFIC_GITHUB_REPO_AND_BRANCH_RECOMMENDED`) | ADR 0032 | Sí (6.2) |
| P9 | TLS mínimo `TLSv1` de CloudFront: lo impone el certificado `*.cloudfront.net`; subirlo exige dominio propio y ACM (Route 53 y dominios prohibidos por coste) | ADR 0014; mantenimiento 02, C3 | Sí (6.10) |
| P9 | Confianza de `finanzas-budgets-accion` sin `aws:SourceArn` | estado.md, etapa 6 Sec R7 | Sí |
| P9 | `trusted-types 'none'` pendiente | estado.md, "CSP" | Sí |
| P9 | ID de cuenta en `docs/` | estado.md, "Antes de hacer público el repositorio" | Sí |
| P9 | CORS de desarrollo con `localhost` | ADR 0014 | **Resuelto en la API** (6.5: sin `localhost`); el del bucket de importaciones (estado.md, etapa 6 Sec R6) no se comprobó en esta auditoría |
| P11 | Presupuesto `My Monthly Cost Budget` de 5 $ ajeno al proyecto | Fuera del proyecto | Sí |
| P11 | Alarma con expresión (unos 0,20 $/mes) | Mantenimiento 03 | Sí |
| P12 | PITR conserva 35 días los datos de una persona borrada | ADR 0029 | Sí |
| P12 | Bedrock procesa en alguna región de la UE | ADR 0024, 0025 | Sí |

## 5. Evidencia de AWS (17/12/2026)

| Comando | Qué se esperaba | Qué salió (resumido) | Valoración |
|---|---|---|---|
| 6.1 Identidad | `finanzas-admin`, root con MFA y sin claves | Así; único usuario IAM sin claves de acceso, `AdministratorAccess` + `finanzas-denegar-pago`. Sin trail ni analizador | Cumple (H-24) |
| 6.2 Roles IAM | 27 roles iguales a `infra/politicas/` | 27/27 idénticos; una política en línea, ninguna adjunta, 4 etiquetas. En los roles de GitHub la política se llama `<rol>-despliegue` | Cumple |
| 6.2 `validate-policy` | Sin avisos | 28 políticas de identidad y 4 de bucket sin avisos; GitHub: un `WARNING` (CITADO, ADR 0032) y una `SUGGESTION` de `aud` (ya es `sts.amazonaws.com`) | Cumple |
| 6.3 Lambdas | 22, python3.13, arm64, X-Ray | 22, 256 MB, su rol y su grupo; X-Ray `Active` en 20 y `PassThrough` en las 2 de Cognito (CITADO); concurrencia 10 | Cumple |
| 6.4 Código | `CodeSha256` igual al zip | `plataforma` igual; 8 contextos (19 Lambdas) distintos solo por `compartido/ids.py` | **Deriva (H-04)** |
| 6.4 Fallos y mapeos | Reintentos acotados y destino | 10 consumidores con 2 reintentos y `OnFailure`; stream con bisect y `ReportBatchItemFailures`; `MaximumConcurrency` 2; permisos con `SourceArn` concreto; variables sin secretos | Cumple (H-21) |
| 6.5 API | CORS igual a `cors.json`; throttling; 29 rutas JWT | Igual a `cors.json` (sin `localhost`) pero **sin `if-none-match`**; 1/5 y 15/15 GET a 5/10; logs sin `sourceIp`; 29 rutas = openapi, todas JWT | **H-01** |
| 6.6 DynamoDB | Protección, techos, PITR, TTL | Las dos tablas con protección y techos; PITR 35 días en `finanzas-datos`; TTL en las dos; stream `NEW_AND_OLD_IMAGES` | Cumple |
| 6.6 `migrar.sh --simular` | Nada que aplicar | "Nada que aplicar. Ya aplicadas antes: 2" | Cumple |
| 6.7 Retención | 7 días en todos | 23/23 con 7 días | Cumple |
| 6.8 Logs Insights | 0 coincidencias | 0 en las 9 consultas (913 KB, 23 grupos) | Cumple |
| 6.9 Eventos y colas | DLQ y colas vacías | 8 reglas y 2 cronogramas (Europe/Madrid) con DLQ y 185 reintentos; 13 colas con 0 mensajes, SSE-SQS; retención 4 días salvo el publicador | Cumple (H-22) |
| 6.10 S3 | Block Public Access en cuenta y buckets | 4 buckets bien; **cuenta sin configurar**; bucket ajeno `tf-lab-…` | H-23, H-25 |
| 6.10 CloudFront | Solo HTTPS, cabeceras iguales | `redirect-to-https`, HTTP/2 y 3, OAC, PriceClass_100; cabeceras iguales (más un `XSSProtection` vacío que añade AWS); `TLSv1` (CITADO) | Cumple |
| 6.11 Cognito, SSM, Bedrock | Protección, SSM `Standard`, sin registro | Protección activa, solo SRP y refresh, access token 60 min, revocación activa; SSM `String` `Standard` con el hash; Bedrock sin registro | Cumple |
| 6.12 Alarmas y Budgets | 10 alarmas; acción con 22 roles | 10 `OK` con acciones; 3 $ sin créditos; acción a 10 $ en `STANDBY` con 22 roles | Cumple |
| 6.12 Coste del mes (D3) | Gasto bruto del mes | **Pendiente del usuario** (consola de Billing) | Pendiente |
| 6.13 Inventario | Sin deriva | 99 recursos, 4 etiquetas, 99/99 en el registro | Cumple |
| 6.14 Local | Verde | `make lint test contratos` verde (4.274 tests); `probar-hooks-agentes.sh` 322/322 | Cumple |
| 6.14 CI | Verde en cada push | 10 últimas ejecuciones de `ci.yml`, todas `completed success`, del 14/12 al 17/12/2026, push y pull request, de 1 min 50 s a 2 min 49 s (lo consultó el usuario) | Cumple |

## 6. Propuesta para la v2.1 (la elección es del usuario)

Recomendación del arquitecto. Criterio: arreglar lo que tiene efecto visible o abre un riesgo real, lo que es gratis y de un comando en AWS, y lo que se convierte en una fitness function que lo vigile a partir de ahora; documentar lo demás.

| Grupo | Hallazgos | Esfuerzo total | Cambios en AWS (con confirmación) | Aprobado (17/12/2026) |
|---|---|---|---|---|
| **(i) Arreglar en la v2.1** | **H-01** (CORS + FF-23), **H-03** (FF-24), **H-04** (redespliegue + `comprobar-deriva.sh`), H-02 opción (a), H-05, H-06, ~~H-07~~, H-08, H-09, H-10, H-13, H-14, H-15, H-16, H-17, H-21, H-22, H-23, H-24 (analizador, D5 = C) | M (sin H-07) | `update-api` (CORS), `update-function-code` (una sola vez, al final), variables de entorno de hasta 3 APIs, retención de 12 colas, Block Public Access de cuenta, analizador y carga de trabajo de Well-Architected Tool | **Sí, todo salvo H-07** |
| **(ii) Para el usuario** | H-19 y H-20 (`.claude/`), H-25 (bucket ajeno), CLAUDE.md 3.4 (excepción de contadores, H-11) y las contradicciones de la sección 16 del plan, `comprobar-deriva.sh` en `/cerrar-etapa` (H-04), D3 y `gh run list` | S | Borrar el bucket ajeno, si lo decide | **Sí** |
| **(iii) Aceptar y documentar** | H-11, H-12, H-18, el trail de CloudTrail (H-24), el renombrado de `TEMA_AVISOS` (H-21) y, por decisión del usuario, **H-07** | S | Ninguno | **Sí** (H-07 añadido) |

### Decisiones del usuario (resueltas el 17/12/2026)
- [x] **H-02, índice `TAG#`:** **(a)**, como se recomendó: documentado (enmienda del ADR 0017, 17/12/2026) y retirada en una mejora propia futura, con su migración, su copia previa y su revisión.
- [x] **H-07, ayudas HTTP comunes:** **fuera de la v2.1** (el arquitecto recomendaba incluirlo). Duplicación aceptada a propósito: cada contexto evoluciona y se despliega por separado, y mejor duplicar que una abstracción equivocada. Se retoma si hay que cambiar el formato de respuesta de todas las APIs. Sin ADR 0036.
- [x] **H-03, secretos:** test en el CI (FF-24).
- [x] **D2, fitness functions:** opción B **más FF-22 a FF-26** (20 en total; lista y resultado esperado en el plan, sección 13.1).
- [x] **D5:** C (Well-Architected Tool y analizador de Access Analyzer, con confirmación al crearlos). D3: B (Billing, lo mira el usuario). D4: A (hecho, 0 coincidencias).

### Riesgos y fuera de alcance
- Las correcciones de código obligan a redesplegar Lambdas a mano: se hace **una sola vez al final**, con `comprobar-deriva.sh` antes y después.
- H-01 solo se demuestra arreglado con una E2E desde el navegador (staging): ni moto ni `apiFalsa.ts` simulan CORS.
- No se ha medido el coste del mes (D3, pendiente del usuario); no se ha comprobado el CORS del bucket de importaciones.
- La carga de trabajo de **Well-Architected Tool se aplaza** (decisión del usuario, 20/12/2026): la herramienta no existe en eu-south-2; se haría en eu-west-3, en un bloque posterior.
- Fuera de alcance, como dice el plan: restauración real de PITR, pruebas de carga e intrusión, servicios de pago.

## Resultado de la v2.1 (20/12/2026)

Lo que pasó con cada hallazgo, lo que salió por el camino, cómo se probó y la valoración final. Es la parte de este documento que sirve de **resumen para el portfolio** (no se escribe `docs/buenas-practicas.md`).

### Qué pasó con cada hallazgo

| Resultado | Hallazgos | Evidencia |
|---|---|---|
| **Arreglado** | H-01 | `if-none-match` en `cors.json` y en la API de AWS (20/12/2026); FF-23; E2E de presupuestos con `If-None-Match`; el usuario creó un presupuesto desde la web de producción |
| **Arreglado** | H-03 | FF-24: los patrones de `sin-secretos.sh` sobre `docs/`, `infra/`, `scripts/` y `backend/tests/`, en el CI |
| **Arreglado** | H-04 | 22 Lambdas redesplegadas (20/12/2026); `scripts/comprobar-deriva.sh` da deriva 0 (22 de 22) y se probó con una mutación (zip alterado: 3 funciones con `DERIVA` y salida 1) |
| **Arreglado** | H-05, H-06, H-08, H-09, H-10 | traductores descubiertos con `glob` (FF-03); `dia_de_la_invocacion` en `recurrentes/dominio/calendario.py` con tests sin mocks; comentarios y enmienda del ADR 0005; `compartido/errores_en_logs.py` y `logger.error` en los 7 sitios (FF-26); `log_event=False` explícito (FF-18) |
| **Arreglado** | H-13, H-14 | job `harness` en `ci.yml`; 32 casos nuevos en `probar-hooks-agentes.sh` (355/355 en local, 0 omitidos; 353/353 en el CI, 2 omitidos: Vitest y ruff, sin el frontend ni ruff instalados), escritos por el hilo principal con permiso del usuario |
| **Arreglado** | H-15, H-16, H-17 | FF-22 (CSP); `infra/apigateway/stage.json` y FF-25; métrica `CupoAgotado` con dimensión `tipo` y sin `sub`, vista en CloudWatch |
| **Arreglado** | H-23, H-24 | Block Public Access de la cuenta, los 4 en `true`; analizador `finanzas-acceso-externo` (tipo `ACCOUNT`) con la regla de archivo `github-oidc-esperado`. El trail de CloudTrail no se crea (historial de 90 días, aceptado) |
| **Solo documentado** | H-02 | enmienda del ADR 0017; la retirada de `TAG#` queda para una mejora propia |
| **Excepción aceptada** | H-11, H-12, H-18 | contadores con TTL (ADR 0035, punto 7, y `docs/modelo-datos.md`); `TXID#` en `docs/modelo-datos.md`; `correlation_id` de importación junto al de tickets |
| **Aceptado** | H-07 | decisión del usuario (17/12/2026): mejor duplicar que una abstracción equivocada |
| **Resuelto sin cambio** | H-21 | las tres APIs ya fijan `service` en el código; `TEMA_AVISOS` queda como nombre inconsistente aceptado (grupo iii) |
| **CITADO** | H-22 | ADR 0016, punto 4 (4 días por privacidad) |
| **Para el usuario** | H-19, H-20, H-25 | frontmatter de los agentes, `aws s3 ls:*` en `allow` y el bucket ajeno |

### Hallazgos que salieron durante el bloque (no estaban en la auditoría)
- **FF-12** detectó que el `tipoEntidad` de Transacción y de Plantilla no estaba documentado en `docs/modelo-datos.md` (corregido) y que `GuardaDeId` no tiene cadena de upcasters (excepción motivada, ADR 0020).
- **Dos comprobaciones antiguas fijaban el CORS con el fallo** de H-01 (`backend/tests/contratos/test_ci_cors.py` y `scripts/probar-api-transacciones.sh`): exigían la lista sin `if-none-match`. Actualizadas. Lección: un test que copia lo desplegado protege también sus errores.

### Cómo se probó
- **E2E contra producción: 122/122** (transacciones 48, con la misma `Idempotency-Key`, 422, `If-Match` antiguo con 412 y aislamiento entre cuentas; presupuestos 32, con `If-None-Match`; recurrentes 28; cupo 14), con dos cuentas de prueba recreadas para la ocasión y borradas después.
- **20 fitness functions** en `backend/tests/arquitectura/`, dentro de `make test` y del CI. Cuatro nacieron en rojo (FF-18, FF-23, FF-25 y FF-26) y se pusieron en verde con las correcciones.
- **`probar-hooks-agentes.sh`: 355/355 en local (0 omitidos) y 353/353 en el CI (2 omitidos: Vitest y ruff, sin el frontend ni ruff instalados).**
- **`make lint test contratos` en verde con 4.478 tests** (152 de arquitectura, 1.519 unitarios, 814 de integración, 1.033 del frontend y 960 de contratos), frente a 4.274 al empezar.
- **CI:** 10 de 10 ejecuciones en verde (5, fila 6.14).
- **`revisor` final:** `Veredicto: SIN BLOQUEANTES` (segunda pasada).

### Valoración final

| Principio | Auditoría (17/12/2026) | Cierre (20/12/2026) | Por qué |
|---|---|---|---|
| P3 | Parcial | **Cumple** | CORS igual al contrato (H-01), sin deriva de código (H-04) y vigilada por un script, índice `TAG#` documentado (H-02) |
| P7 | Parcial | **Cumple** | secretos vigilados en el CI (H-03), pruebas del harness en el CI (H-13) y con más casos (H-14). Quedan H-19 y H-20, del usuario, que son de configuración del harness |
| P9 | Parcial | **Parcial (aceptado)** | H-23 y H-24 hechos; siguen los riesgos aceptados y citados: Budgets sin `SourceArn`, `LeadingKeys` sin limitar la SK, ID de cuenta en el repositorio y TLSv1 por el certificado por defecto de CloudFront |
| P4, P8 | Parcial (aceptado) | **Parcial (aceptado)** | sin cambio: solo excepciones ya aceptadas |
| Resto (P1, P2, P5, P6, P10, P11, P12) | Cumple | **Cumple** | sin cambio |

**Total: 9 principios cumplen y 3 quedan en parcial aceptado (P4, P8 y P9); ninguno en "falta".**

### Lo que queda fuera (bloques propios o del usuario)
- Retirar el índice `TAG#` (H-02), con su migración y su copia previa.
- Carga de trabajo de Well-Architected Tool en eu-west-3 (aplazada).
- Activar C90 en ruff (FF-07), pendiente de que el usuario apruebe la lista de funciones.
- Del usuario: H-19, H-20, H-25, D3 (coste del mes en Billing), la excepción de contadores en CLAUDE.md 3.4 y `comprobar-deriva.sh` en `/cerrar-etapa`.
