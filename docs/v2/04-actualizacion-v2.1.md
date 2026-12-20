# Mejora 04: actualización v2.1 (plan y rúbrica)

- **Rama:** `mejoras/04-actualizacion-v2.1` (desde `main` en `1b78cb5`).
- **Fecha del plan:** 17/12/2026. Plan general aprobado por el usuario el 17/12/2026 (`docs/estado.md`, "Mejora 04"); este documento lo detalla. **Aprobado, con la auditoría y las decisiones D1 a D5, el 17/12/2026** (sección 13.1).
- **ADR:** 0035, fitness functions de arquitectura en CI (**aceptado, 17/12/2026**). Enmiendas: ADR 0001 (vía ADR 0035), ADR 0005 (H-08) y ADR 0017 (H-02). Sin ADR 0036: H-07 queda fuera (13.1).
- **Comandos ejecutados:** `docs/comandos/mejora-04.sh` (sin secretos, sin el ID de cuenta: `<CUENTA>`).

## 1. Objetivo

Demostrar con **pruebas comprobables** (un `archivo:línea`, un test que se puede ejecutar o la salida de un comando de AWS de solo lectura) que finanzas-app cumple las buenas prácticas de diseño y de alojamiento en AWS, convertir las más importantes en **fitness functions** que se ejecutan solas en cada `make test` y en el CI, arreglar lo que el usuario elija y publicar la `v2.1.0`.

Marco: **AWS Well-Architected Framework** (seis pilares) y su **Serverless Applications Lens**, adaptados a nuestro caso: cuenta del plan gratuito, sin Terraform (ADR 0028), pocas personas con datos reales, Lambdas desplegadas a mano y CD solo de la web (ADR 0032).

## 2. Contexto y alcance

### 2.1 Qué se audita
- **Código:** `backend/` (contextos, `compartido/`, `plataforma/`, `migraciones/`, tests), `frontend/src/` (solo arquitectura y privacidad; la interfaz ya pasó la revisión de la mejora 03), `contratos/`, `infra/`, `scripts/`, `.github/workflows/` y el harness (`.claude/`, solo lectura).
- **Documentación frente a la realidad:** `docs/arquitectura.md`, `docs/modelo-datos.md`, `docs/registro-recursos.md` y los ADRs frente al código y a lo que hay desplegado.
- **La cuenta de AWS:** configuración de los recursos (`describe`, `list`, `get`), para comprobar que lo desplegado es lo que dicen `infra/` y el registro (deriva).

### 2.2 Qué no se audita
- La interfaz visual y la accesibilidad (revisadas y aceptadas en la mejora 03, ADR 0034).
- Pruebas de carga o de intrusión: gastan cupo, concurrencia (10 en la cuenta) y dinero.
- La restauración real de PITR (crearía una tabla). Se cita como fuera de alcance en la sección 14.
- Servicios de pago o prohibidos por CLAUDE.md, sección 4 (ver 2.4).

### 2.3 Reglas de la auditoría (obligatorias)
1. **Solo lectura.** Ningún agente ni comando cambia código, configuración ni recursos durante el paso 2. Los revisores no ejecutan `aws` (su lista blanca no lo permite, ADR 0031); los comandos de AWS los ejecuta el hilo principal.
2. **No se leen ítems de personas.** Nada de `scan`, `query` ni `get-item` sobre particiones `USER#`. En DynamoDB solo se lee configuración de las tablas y, como mucho, ítems `SISTEMA` (registro de migraciones).
3. **En los logs solo se cuentan coincidencias de nombres de campo**, con `stats count(*)` de CloudWatch Logs Insights. Nunca se imprime `@message` ni el contenido de un evento (6.8).
4. **Sin datos personales en la salida:** las consultas de SNS no piden `Endpoint` (emails); las de Cognito no listan usuarios; las de S3 no listan claves (contienen el `sub`), solo `KeyCount`.
5. **El ID de la cuenta no se copia** en el informe ni en `docs/comandos/` (pendiente "Antes de hacer público el repositorio"): se escribe `<CUENTA>`.
6. Las salidas de los comandos se guardan, si hace falta compararlas, en una carpeta temporal **fuera del repositorio** y se borran al terminar.

### 2.4 El marco Well-Architected adaptado a esta cuenta

| Pilar | Dónde se evalúa | Adaptación a nuestro caso |
|---|---|---|
| Excelencia operativa | 1, 3, 7, 8 | Sin IaC (ADR 0028): la "infraestructura como código" es `infra/` + `docs/comandos/` + el registro, y la deriva se comprueba a mano con los comandos de la sección 6.13 |
| Seguridad | 6, 9, 12 | Sin KMS propio, WAF, GuardDuty, Security Hub ni AWS Config (de pago o prohibidos). Cifrado en reposo con claves de AWS; control detective con el historial de eventos de CloudTrail (90 días, gratis) |
| Fiabilidad | 2, 4, 5, 10 | Una región (ADR 0003 y 0028). Multi-AZ lo dan de serie DynamoDB, Lambda y S3. Copias con PITR (ADR 0029) |
| Eficiencia del rendimiento | 11 | arm64, memoria fija de 256 MB, CloudFront con `immutable`, tabla única con GSI disperso |
| Optimización de costes | 6, 11 | Plan gratuito, presupuesto de 3 $, corte de Budgets a 10 $ (ADR 0019) |
| Sostenibilidad | 11 | Sin recursos ociosos (todo bajo demanda), TTL, ciclo de vida en S3, logs a 7 días |

**Serverless Lens**, puntos que se comprueban: funciones de un solo propósito, un rol por función, configuración por entorno, validación en el borde, idempotencia, destinos de fallo y DLQ, control de concurrencia y de ráfagas, throttling en la API, logs estructurados, trazas y métricas, arm64 y tiempos de espera ajustados.

**No aplica (y por qué, para que no cuente como "falta"):** VPC y NAT (prohibidos; las Lambdas no están en VPC por diseño), KMS propio, WAF, Secrets Manager (se usa SSM estándar), réplica multirregión (ADR 0028), protección de ramas y entornos de GitHub (no existen en un repositorio privado con GitHub Free, ADR 0032).

## 3. Escala de valoración

| Valor | Significado |
|---|---|
| **Cumple** | Todos los criterios de "cumple" del principio, cada uno con al menos una evidencia comprobable |
| **Parcial** | Algún criterio falla, o solo hay evidencia en parte del sistema |
| **Falta** | El criterio principal no se cumple o no hay ninguna evidencia |
| **Parcial (aceptado)** | Lo que falta es un **riesgo aceptado ya documentado** (ADR o "Pendiente" de `docs/estado.md`). Se **cita**, no se cuenta como hallazgo nuevo |

Reglas:
- Una afirmación sin evidencia no cuenta. "Lo dice un ADR" no es evidencia de que se cumple: la evidencia es el código, el test o la salida de AWS.
- Un riesgo aceptado solo vuelve a ser hallazgo si la realidad ha cambiado (por ejemplo, el riesgo era "con datos de prueba" y ahora hay datos reales) o si la mitigación que el ADR describe no está.
- Cada evidencia lleva su fuente exacta: `ruta:línea`, nombre del test (`archivo::función`) o el comando de la sección 6 con su número.

## 4. Rúbrica de los 12 principios

### P1. Responsabilidad única (SRP)
- **Pilar:** Excelencia operativa (diseñar para cambiar en pasos pequeños). Serverless Lens: funciones de un solo propósito.
- **Cumple:**
  - en cada `aplicacion/`, un caso de uso por archivo (una clase con `ejecutar`, con el nombre del archivo); los demás archivos son puertos (`Protocol`) o constantes;
  - los handlers de `entrada/` solo traducen (sin reglas de negocio: comparaciones de importes, fechas o estados van en `dominio/`);
  - una Lambda por contexto y por tipo de disparador (tabla de `docs/arquitectura.md` igual a lo desplegado);
  - `compartido/` sin reglas de negocio (CLAUDE.md, sección 5).
- **Parcial:** casos de uso agrupados en un archivo, o un handler con alguna regla de negocio, en casos aislados.
- **Falta:** un módulo "cajón de sastre" (`utils.py`, `service.py`) o una Lambda con dos disparadores.
- **Evidencia válida:** lista de `backend/contextos/*/aplicacion/*.py` con lo que define cada uno; lectura de los `entrada/api.py` más grandes (hoy `transacciones/entrada/api.py`, 293 líneas); comando 6.3 (`list-functions`) frente a la tabla de `docs/arquitectura.md`; fitness functions FF-06, FF-07 y FF-08 (sección 8).
- **Riesgos aceptados que se citan:** catálogos y etiquetas **copiados** entre contextos con un test que los mantiene iguales (etapa 4, `test_etiquetas_iguales.py`); un `reloj.py` por contexto (copia deliberada para no acoplar); `compartido/cupo.py` con la lógica pura del cupo (ADR 0019, punto 2).

### P2. Bajo acoplamiento
- **Pilar:** Fiabilidad (dependencias poco acopladas). Serverless Lens: comunicación por eventos, asíncrona.
- **Cumple:**
  - `dominio/` y `aplicacion/` sin AWS; casos de uso que dependen de puertos `Protocol`, con los adaptadores construidos e inyectados en `entrada/`;
  - dependencias en una sola dirección: `entrada → aplicacion → dominio`, `infraestructura → aplicacion/dominio`, nunca al revés;
  - ningún contexto importa otro; entre contextos, solo eventos del bus `finanzas-eventos`; ningún repositorio toca prefijos de SK de otro contexto (`docs/modelo-datos.md`, columna "Dueño"); solo transacciones escribe `TX#` (ADR 0005);
  - outbox por Streams (ningún caso de uso llama a EventBridge);
  - el frontend solo conoce la API (`contratos/api/openapi.yaml`).
- **Parcial:** una dependencia en dirección contraria o un adaptador que escribe un prefijo ajeno con justificación no documentada.
- **Falta:** un contexto que importa otro o que escribe ítems de otro sin ADR.
- **Evidencia válida:** `backend/pyproject.toml:66-97` (TID251) y `:63-64` (TID252); `backend/tests/unit/test_reglas_de_capas.py::test_ningun_contexto_importa_otro` (línea 28) y los de las líneas 86, 104, 134, 163 y 181; comando 6.9 (reglas y destinos del bus) frente a `infra/eventos/`; FF-02 y FF-21.
- **Riesgos aceptados que se citan:** `plataforma/` importa `contextos.<x>.publicacion` (ADR 0015); migraciones y borrado escriben o borran ítems de todos los contextos (ADR 0001, 0006 y 0027); las entradas de API importan `plataforma.cupo.entrada` (ADR 0019); staging usa la misma API y los mismos datos que producción (ADR 0033); `leer_cambio` en `informes/entrada/` y no en `aplicacion/` (estado.md, "Pendiente", etapa 5 R2).

### P3. Fácil de cambiar
- **Pilar:** Excelencia operativa (cambios pequeños, frecuentes y reversibles; documentar las decisiones).
- **Cumple:**
  - configuración por variables de entorno, leídas solo en `entrada/`; ningún valor de infraestructura (ARN, región, nombre de tabla, ID de cuenta) escrito en el código;
  - cambiar de proveedor (DynamoDB, Bedrock, SNS) = un adaptador nuevo detrás de un puerto ya existente (`aplicacion/extractor.py`, `redactor.py`, `notificador.py`, repositorios);
  - cada decisión relevante tiene ADR y los ADRs no se contradicen con el código;
  - tests como red de seguridad (`make lint test contratos` en verde, con recuento);
  - lo desplegado coincide con el repositorio: `CodeSha256` de cada Lambda igual al zip reproducible de `make empaquetar`; políticas IAM y configuración iguales a `infra/` (sin deriva);
  - vuelta atrás ensayada (web: `v2.0.0` → `v1.0.0` → `v2.0.0`, 17/12/2026).
- **Parcial:** deriva en algún recurso, un ADR desactualizado o un valor de infraestructura en el código.
- **Falta:** cambiar un proveedor obliga a tocar dominio o casos de uso.
- **Evidencia válida:** comandos 6.3, 6.4 (código desplegado frente a `make empaquetar`), 6.2 (políticas frente a `infra/politicas/`), 6.13 (inventario frente al registro); FF-04, FF-05; `docs/estado.md`, ensayo de vuelta atrás de la mejora 03.
- **Riesgos aceptados que se citan:** sin Terraform ni réplica automatizada (ADR 0028); Lambdas desplegadas a mano, CD solo de la web (ADR 0032; decisión de la versión 2); boto3 fijado a la versión del runtime (ADR 0010); listas de `compartido/` y `plataforma/` sin actualizar en CLAUDE.md, sección 5 (estado.md, "Pendiente", lo edita el usuario).

### P4. Versionado de datos
- **Pilar:** Fiabilidad (gestión de cambios de datos) y Excelencia operativa.
- **Cumple** (los tres niveles de CLAUDE.md 3.4 y los eventos):
  - todo ítem que se escribe lleva `tipoEntidad` y `schemaVersion`; cada `tipoEntidad` leído tiene su `CadenaDeUpcasters`; un ítem sin `schemaVersion` o de una versión futura da error (`docs/modelo-datos.md`, "Versionado de ítems");
  - migraciones numeradas, contiguas, idempotentes, registradas en `SISTEMA`/`MIGRACION#NNNN`; `scripts/migrar.sh --simular` dice "Nada que aplicar";
  - todo ítem editable con `version`, escrituras con `ConditionExpression` sobre la versión, `ETag` en el `GET` y `If-Match` obligatorio en `PUT`/`DELETE` (412 si no coincide, 428 si falta);
  - eventos con `detail.version` y esquema versionado en `contratos/eventos/`; rutas bajo `/v1`.
- **Parcial:** algún tipo de ítem sin `schemaVersion` o sin `version` siendo editable, sin excepción documentada.
- **Falta:** escrituras de ítems editables sin condición de versión.
- **Evidencia válida:** `backend/compartido/upcasters.py`; las cadenas de upcasters (14 en `contextos/*/infraestructura/` y 1 en `migraciones/motor/registro_dynamodb.py:20`; por ejemplo `recurrentes/infraestructura/item_recurrente.py:44`, la única con un paso v1 → v2); `backend/tests/unit/migraciones/test_migraciones_del_repositorio.py:31`; `backend/tests/contratos/test_openapi.py:179` y `:188`; `test_eventos.py:124`; comandos 6.6 (registro de migraciones) y E2E de la sección 9 (If-Match antiguo → 412); FF-11 y FF-12.
- **Riesgos aceptados que se citan:** `RECEIPTQUOTA#` e `IMPORTCUPO#` sin `schemaVersion` (estado.md, "Pendiente", etapa 8 Arch R3: "añadirlos o documentar la excepción"); `IMPORT#` sin `version` porque solo cambia por transiciones condicionales (etapa 6 Arch R3); condiciones de `schemaVersion` en escrituras parciales antes de la primera v2 (etapa 6, segunda revisión, Arch R1 y R2); nombres poco uniformes `creadaEn`/`creadoEn` (etapa 6 Arch R2); el `PUT` de presupuestos admite `If-None-Match: *` para crear (ADR 0022); IDs deterministas reutilizados tras un borrado (ADR 0017, "Limitación conocida"); copia de seguridad obligatoria antes de una migración que reescriba datos (estado.md, "Pendiente").

### P5. Idempotencia
- **Pilar:** Fiabilidad (operaciones que cambian datos, idempotentes). Serverless Lens: idempotencia con Powertools.
- **Cumple:**
  - todo `POST` exige `Idempotency-Key`, con Powertools, persistencia en `finanzas-idempotencia`, caducidad de 24 h y un `key_prefix` fijo y propio por API, limitado en IAM con `LeadingKeys`; mismo cuerpo → misma respuesta; otro cuerpo → 422;
  - IDs generados por el cliente o deterministas, con `attribute_not_exists(PK)` y la guarda `TXID#` (ADR 0020, E7);
  - consumidores naturalmente idempotentes (`versionTx`, lápidas) o con registro del evento; proyecciones recalculadas, nunca incrementadas;
  - marcas condicionales **antes** de efectos externos (`AVISOPRES#`, `RESUMENIA#`) y compensación si fallan;
  - recurrentes e importación sin duplicados al repetir (ID `REC-<id>-<YYYY-MM>`, hash de fila);
  - el frontend conserva `id` y clave ante la duda (etapa 4, B1).
- **Parcial:** una ruta de escritura o un consumidor que duplica al repetirse en un caso límite no documentado.
- **Falta:** un `POST` sin idempotencia o una proyección con `ADD`.
- **Evidencia válida:** `backend/tests/contratos/test_openapi.py:167`; los `PREFIJO_IDEMPOTENCIA` de `contextos/*/entrada/dependencias.py` (cinco APIs) frente a los `LeadingKeys` de `infra/politicas/*-api/permisos.json`; tests de integración de cada repositorio con moto; E2E con la misma `Idempotency-Key` (sección 9); FF-09b y FF-17.
- **Riesgos aceptados que se citan:** hueco "perder uno o mandar dos" en los emails (ADR 0022 y 0026, elegido y escrito); `crear_con_cupo` da 409 si el conflicto es del cupo (etapa 8 Arch R1); firmar la URL antes de crear el ticket (etapa 8 Arch R2); reintento de `url-subida` de importación con otra clave (etapa 6 Arch R6); `esErrorDeRed` toma cualquier `TypeError` por fallo de red (estado.md, "Pendiente", etapa 4).

### P6. Rate limit y abuso
- **Pilar:** Fiabilidad (gestionar cuotas y limitar peticiones), Seguridad (protección frente a denegación de servicio) y Optimización de costes.
- **Cumple** (ADR 0019):
  - throttling por ruta en el stage `$default`: por defecto y escrituras 1 rps / ráfaga 5; lecturas 5 / 10;
  - cupo diario por persona instalado en **todas** las APIs (300 escrituras, 3.000 lecturas), 429 `cupo-agotado` con `Retry-After`; cupos propios de fotos (10/día) e importaciones (3/día);
  - límites en el borde (tamaño del cuerpo, número de errores y etiquetas, tamaño de las subidas firmadas);
  - techos de capacidad bajo demanda en las tablas; `MaximumConcurrency = 2` en el mapeo de la cola que llama a Bedrock;
  - alarmas tempranas, Cost Anomaly Detection, `apagar-app.sh` y acción de Budgets que cubre **todos** los roles de Lambda.
- **Parcial:** una ruta sin su ajuste de throttling, una API sin cupo o un rol fuera del corte de Budgets.
- **Falta:** sin throttling o sin cupo por persona.
- **Evidencia válida:** comandos 6.5 (stage y rutas), 6.6 (techos de las tablas), 6.4 (mapeos), 6.12 (alarmas y acción de Budgets); `backend/plataforma/cupo/`; FF-16 y FF-20.
- **Riesgos aceptados que se citan:** un atacante sin token no tiene techo propio (el throttling se aplica después del authorizer) y solo lo para `apagar-app.sh` (ADR 0019); sin WAF por coste (ADR 0019); el throttling se comparte entre todas las personas; la concurrencia de la cuenta es 10 y no se puede reservar (ADR 0019 y 0025, estado.md "Concurrencia de Lambda"); la acción de Budgets llega con horas de retraso.

### P7. Harness agéntico
- **Pilar:** Excelencia operativa (barreras automáticas, revisión independiente, pruebas antes de desplegar).
- **Cumple** (ADR 0031, 0032):
  - reglas escritas (CLAUDE.md) y barreras que las hacen cumplir: permisos `deny` de secretos y del propio harness, guardián de comandos, hook de calidad, hooks por agente;
  - las barreras tienen pruebas propias que pasan al 100 % (`scripts/probar-hooks-agentes.sh`) y se ensayaron en vivo;
  - papeles separados (quien escribe los tests no los hace pasar), revisor de solo lectura con veredicto obligatorio;
  - CI de todo en cada push y PR (lint, tests, contratos), acciones fijadas por SHA, `permissions` mínimos, OIDC sin claves;
  - las reglas de arquitectura se comprueban en `make test`, no solo en lo que edita Claude (fitness functions, sección 8).
- **Parcial:** una regla de CLAUDE.md que solo vigila el hook (lo que edita Claude) y no el CI.
- **Falta:** barreras sin pruebas o CI que no ejecuta los tests.
- **Evidencia válida:** `.claude/settings.json`, `.claude/hooks/`, el frontmatter de `.claude/agents/*.md`; salida de `scripts/probar-hooks-agentes.sh` (lo ejecuta el hilo principal); `.github/workflows/ci.yml:38-40`; `backend/tests/contratos/test_ci_workflows.py` y `test_ci_politicas_github.py`; historial de ejecuciones del CI (6.14).
- **Riesgos aceptados que se citan:** "los hooks evitan errores, no a un agente decidido", dependencia de `SubagentHandback`, falsos positivos del guardián y las 8 mejoras pendientes (ADR 0031, "Consecuencias" y "Comprobado"); sin protección de ramas ni entornos en GitHub Free (ADR 0032); ampliaciones de `PROHIBIDOS` en el guardián (estado.md, "Pendiente", las edita el usuario).

### P8. Observabilidad
- **Pilar:** Excelencia operativa (telemetría) y Fiabilidad (monitorizar). Serverless Lens: logs estructurados, trazas y métricas.
- **Cumple:**
  - Powertools Logger en JSON en todas las Lambdas, con `correlation_id` que viaja de la petición HTTP al evento y a sus consumidores;
  - X-Ray activo en todas las Lambdas que lo admiten; métricas de negocio (CLAUDE.md 3.6);
  - logs de acceso de la API sin IP; grupos de logs creados antes que la función, con 7 días;
  - alarmas sobre lo que importa (tráfico, 5xx, errores de Lambda, throttling de la tabla, colas de fallidos, Scheduler) con aviso por SNS.
- **Parcial:** una Lambda sin trazas o sin `correlation_id`, o colas de fallidos sin alarma.
- **Falta:** logs sin estructura o sin alarmas.
- **Evidencia válida:** `inject_lambda_context(correlation_id_path=...)` en cada `entrada/`; comandos 6.3 (`TracingConfig.Mode`, `LoggingConfig`), 6.7 (retención), 6.5 (formato de los logs de acceso), 6.12 (alarmas); `plataforma/publicador/` (propagación del `correlationId`).
- **Riesgos aceptados que se citan:** solo 10 alarmas gratuitas: no todas las colas de fallidos tienen la suya (ADR 0016 y 0019; estado.md, "Colas de fallidos sin alarma"); métrica `LecturasImposibles` por motivo (etapa 8 Arch R5); `correlationId` del ticket (etapa 8 Arch R6); `authorizerError` en los logs de acceso (estado.md, revisión de la etapa 3); métricas detalladas por ruta desactivadas porque se cobran (ADR 0019).

### P9. Seguridad en AWS
- **Pilar:** Seguridad (identidad, detección, protección de la infraestructura y de los datos).
- **Cumple:**
  - root con MFA y sin claves; humanos con MFA y credenciales temporales (`aws login`); `Deny` de pago;
  - un rol por Lambda con acciones y ARNs concretos; `"Resource": "*"` solo donde el servicio no admite otra cosa, justificado en el `Sid`; `LeadingKeys` en DynamoDB; confianzas con `aws:SourceArn` correcto; ninguna política gestionada adjunta a los roles de Lambda (si aparece `finanzas-cortar-app`, la app está cortada);
  - políticas desplegadas iguales a `infra/politicas/` y sin avisos de Access Analyzer;
  - authorizer JWT en todas las rutas; el usuario sale siempre del `sub` del access token;
  - S3 privado con bloqueo de acceso público (cuenta y buckets), OAC, cifrado en reposo; CloudFront solo HTTPS con cabeceras de seguridad (CSP estricta, HSTS);
  - CI con OIDC, un rol por entorno, confianza por ref; sin secretos en el repositorio;
  - Bedrock solo por el perfil `eu.`; SSM estándar para el único valor sensible (hash del código de invitación).
- **Parcial:** deriva entre `infra/` y lo desplegado, un comodín sin justificar o un bucket sin bloqueo de acceso público.
- **Falta:** un rol compartido entre Lambdas, root con claves o una ruta sin authorizer.
- **Evidencia válida:** comandos 6.1, 6.2, 6.5, 6.10, 6.11; `backend/compartido/identidad.py`; `test_ci_politicas_github.py`; FF-14 y FF-15.
- **Riesgos aceptados que se citan:** `LeadingKeys` no limita la SK (ADR 0028; estado.md, "Pendiente", R2); TLS mínimo de CloudFront con el certificado por defecto y CORS de desarrollo con script (ADR 0014; mantenimiento 02, C3); enumeración de emails y cupo de emails de Cognito (ADR 0030); MFA opcional y sin activar (decisión del usuario, etapa 3); `trusted-types 'none'` pendiente (estado.md, "CSP"); `aws:SourceArn` en la confianza de `finanzas-budgets-accion` (etapa 6 Sec R7); `finanzas-admin` con `AdministratorAccess` (etapa 0, humano con MFA y `Deny` de pago); el ID de cuenta en `docs/` (estado.md, "Antes de hacer público el repositorio").

### P10. Fiabilidad
- **Pilar:** Fiabilidad (copias, recuperación, gestión de fallos).
- **Cumple:**
  - PITR de 35 días en `finanzas-datos` y protección contra borrado en las dos tablas y el User Pool;
  - cada consumidor asíncrono con reintentos acotados y destino de fallos o DLQ; Streams con `ReportBatchItemFailures` y bisect; Scheduler con DLQ, reintentos y `OnFailure`;
  - colas de fallidos vacías hoy (o con causa conocida); reconciliación disponible (`scripts/reconciliar-informes.sh`);
  - estados atascados con salida (`procesandoDesde`, mantenimiento 01, B2);
  - vuelta atrás de la web ensayada; procedimiento de recuperación de datos escrito (`docs/uso.md`, "Recuperar datos").
- **Parcial:** un consumidor sin destino de fallos, o una DLQ con mensajes sin explicar.
- **Falta:** sin copias de la tabla de negocio.
- **Evidencia válida:** comandos 6.4 (mapeos y configuración asíncrona), 6.6 (PITR y protección), 6.9 (destinos, DLQ, Scheduler), 6.9 (mensajes en las colas: solo el número).
- **Riesgos aceptados que se citan:** una sola región y sin réplica (ADR 0003 y 0028); concurrencia 10 con riesgo de 503 durante una importación (estado.md, "Concurrencia de Lambda", y etapa 5 M4); espera fija en la limpieza de las E2E (etapa 5 M5); restauración de PITR no ensayada (sección 14).

### P11. Coste y plan gratuito (incluye Eficiencia del rendimiento y Sostenibilidad)
- **Pilar:** Optimización de costes, Eficiencia del rendimiento y Sostenibilidad.
- **Cumple:**
  - ningún servicio prohibido por CLAUDE.md, sección 4 (NAT, VPC, KMS propio, Secrets Manager, WAF, Route 53, EC2, RDS, Organizations);
  - presupuesto con avisos sobre el gasto **bruto** (`IncludeCredit=false`) y Cost Anomaly Detection;
  - logs a 7 días en todos los grupos; TTL en las tablas; ciclo de vida en los buckets de subida;
  - Lambdas arm64 con memoria y tiempo de espera fijados; todo bajo demanda, sin recursos ociosos;
  - registro de invocaciones de Bedrock desactivado; métricas detalladas desactivadas;
  - 10 alarmas (las gratuitas) como máximo, salvo la decidida por el usuario (`finanzas-lambda-errores` con expresión, unos 0,20 $/mes).
- **Parcial:** un grupo de logs sin retención o un recurso sin uso que se cobra.
- **Falta:** un servicio prohibido activo.
- **Evidencia válida:** comandos 6.3, 6.7, 6.11, 6.12, 6.13 (inventario: nada fuera del registro) y, si el usuario lo decide (D3), el coste del mes por servicio.
- **Riesgos aceptados que se citan:** la alarma con expresión (mantenimiento 03, decisión del usuario); los 401 que quizá se cobran (ADR 0019, comprobado a 0 $ en diciembre, mantenimiento 02 C5); sin ajuste fino de memoria (Lambda Power Tuning fuera de alcance).

### P12. Privacidad
- **Pilar:** Seguridad (protección de datos). Criterio propio: datos financieros de personas cercanas (CLAUDE.md, sección 4, y `docs/producto.md`, "Privacidad").
- **Cumple:**
  - en los logs no hay importes, notas, comercios, emails, tokens ni `sub` donde se prometió que no estarían; Powertools sin `log_event=True` y el Tracer sin guardar respuestas;
  - a la IA solo le llega lo mínimo (la foto en tickets; agregados sin métodos de pago en el resumen); registro de invocaciones de Bedrock desactivado;
  - la foto se borra en cuanto la IA la ha leído (mantenimiento 01, B1): `KeyCount` del bucket de tickets cercano a 0;
  - `Cache-Control: no-store` en todas las respuestas de la API; tokens en `sessionStorage`; fotos sin EXIF;
  - `scripts/borrar-usuario.sh` cubre todos los prefijos de `docs/modelo-datos.md`, los buckets, la suscripción y la cuenta;
  - la nota de privacidad del registro dice la verdad (mantenimiento 03).
- **Parcial:** un campo sensible en algún log, o un prefijo que el borrado no cubre.
- **Falta:** datos financieros en los logs de forma sistemática.
- **Evidencia válida:** comando 6.8 (recuento en logs), 6.10 (`KeyCount`), 6.11 (Bedrock); `backend/tests/unit/test_reglas_de_capas.py:193` (`sin_cache`); `backend/tests/integracion/transacciones/test_api.py:686`; FF-18.
- **Riesgos aceptados que se citan:** PITR conserva los datos de una persona borrada hasta 35 días (ADR 0029); Bedrock procesa en alguna región de la UE del perfil `eu.` (ADR 0024 y 0025); el administrador podría leer los datos (mantenimiento 03); el ítem de cupo contiene el `sub` en claro y caduca solo (`docs/modelo-datos.md`, "Cupo diario"); mensajes en colas de fallidos (ADR 0027, el borrado avisa); el ticket de la prueba real sin guarda `TXID#` (estado.md, riesgo nulo).

## 5. Auditoría de código: tres `revisor` en paralelo

### 5.1 Cómo se lanza
- Tres `revisor` a la vez, **desde la raíz del repositorio** (lección de la mejora 03). Cada uno recibe este plan, su grupo y las reglas de 2.3.
- **Modo auditoría:** revisan todo el código de su grupo, no un `git diff`. Buscan con `git grep -n --untracked` y listan con `git ls-files -co --exclude-standard` (no tienen Grep ni Glob). No ejecutan tests ni `aws`: si necesitan un resultado, lo piden en su informe.
- **Formato de cada hallazgo:** `BLOQUEANTE`, `IMPORTANTE` o `MENOR` · principio (P1 a P12) · `archivo:línea` · qué incumple (regla de CLAUDE.md o ADR) · propuesta · si es un riesgo aceptado, **"CITADO"** con su ADR o línea de "Pendiente", y entonces no cuenta como hallazgo.
- Cada informe acaba con la valoración de sus principios (tabla de la sección 3) y la línea que exige el hook: `Veredicto: SIN BLOQUEANTES` o `Veredicto: N BLOQUEANTES` (N = número de `BLOQUEANTE`).

### 5.2 Grupos

| Grupo | Principios | Qué lee | Preguntas que debe responder |
|---|---|---|---|
| **A** | P1, P2, P3 | `backend/contextos/*/{dominio,aplicacion,entrada}/`, `compartido/`, `plataforma/*/`, `migraciones/motor/`, `frontend/src/` (puertos, cliente de la API), `docs/arquitectura.md`, ADR 0001, 0005, 0015 | ¿Algún archivo de `aplicacion/` con dos casos de uso? ¿Reglas de negocio en un handler (cita las 3 más largas)? ¿`compartido/` sin negocio? ¿Alguna dependencia en dirección contraria? ¿Algún adaptador que escribe prefijos de otro contexto? ¿Cambiar Bedrock o DynamoDB obliga a tocar `aplicacion/`? ¿Valores de infraestructura en el código? ¿La tabla de Lambdas de `arquitectura.md` coincide con los `entrada/`? ¿ADRs desactualizados frente al código? |
| **B** | P4, P5, P12 (y la parte de código de P10) | `contextos/*/infraestructura/`, `compartido/{upcasters,etag,peticion_http,ids}.py`, `migraciones/`, los `entrada/api.py` (idempotencia, `If-Match`), consumidores de eventos, `plataforma/{publicador,borrado}/`, `frontend/src/` (envío idempotente, `sessionStorage`), `docs/modelo-datos.md`, `docs/producto.md` "Privacidad", ADR 0006, 0009, 0016, 0017, 0020, 0022, 0026, 0027 | ¿Todo ítem escrito lleva `tipoEntidad` y `schemaVersion`? ¿Toda escritura de un editable es condicional a `version`? ¿Cada consumidor es idempotente y tolera el desorden? ¿Alguna proyección con `ADD`? ¿Marcas antes de efectos externos? ¿Los consumidores con `ReportBatchItemFailures` devuelven el primer fallo? ¿Algún `logger` con importes, notas o `sub`? ¿`borrar-usuario.sh` cubre todos los prefijos de `modelo-datos.md`? ¿A la IA llega algo más que lo mínimo? |
| **C** | P7, P8, P9 (y la parte de código de P6) | `.claude/` (solo lectura), `scripts/` (`probar-hooks-agentes.sh`, `apagar-app.sh`, `encender-app.sh`, `deploy-frontend.sh`), `.github/workflows/`, `infra/` entero, `plataforma/cupo/`, `compartido/identidad.py`, Logger, Tracer y Metrics en `entrada/`, ADR 0011, 0014, 0019, 0031, 0032 | ¿Algún `"Resource": "*"` en un `Allow` sin `Sid` que lo justifique? ¿Confianzas con `aws:SourceArn` y `aws:SourceAccount` correctos (Scheduler: el ARN del grupo)? ¿Todos los roles de Lambda en `finanzas-budgets-accion`? ¿CSP sin relajar? ¿Cada API instala el cupo y valida tamaños en el borde? ¿`correlation_id` en todos los handlers y propagado por el publicador? ¿Métricas de negocio? ¿Alguna regla de CLAUDE.md que solo vigile un hook y no el CI? ¿Las barreras del harness tienen su caso en `probar-hooks-agentes.sh`? |

P6, P10 y P11 dependen sobre todo de la configuración de AWS: los valora el hilo principal con la sección 6, y los revisores aportan la parte de código indicada.

### 5.3 Quién escribe el informe
`docs/v2/` solo lo escribe el `arquitecto` (ADR 0031). El hilo principal le pasa los tres informes y las salidas de la sección 6 **ya resumidas y sin datos personales**, y el `arquitecto` redacta `docs/v2/04-auditoria.md` con el formato de la sección 7.

## 6. Comandos de AWS de solo lectura (hilo principal)

Reglas para todos:
- Cada `aws` lleva `--profile finanzas` (el guardián lo exige). Región: la del perfil (`eu-south-2`), salvo lo global.
- **Sin paréntesis dentro de un texto entre comillas** (el guardián corta el comando antes de `--profile`, estado.md "Pendiente"): las consultas `--query` no usan funciones de JMESPath (`length(...)`, `starts_with(...)`). Si hace falta una, `--cli-input-json file://<ruta-temporal>`.
- En zsh, variables siempre con llaves (`"${N}"`, `"${CUENTA}:..."`): `$N:t` y similares son modificadores (etapa 5).
- Los que no son `describe`, `list` ni `get` llevan la marca **(confirmar)**: el hilo principal pide permiso al usuario antes, aunque no cambien nada.
- Variables de apoyo: `CUENTA=$(aws sts get-caller-identity --profile finanzas --query Account --output text)` y una carpeta temporal fuera del repositorio para las salidas que se comparan.

### 6.1 Identidad y cuenta (P9)
```zsh
aws sts get-caller-identity --profile finanzas --query Arn --output text
aws iam get-account-summary --profile finanzas --query "SummaryMap.[AccountMFAEnabled,AccountAccessKeysPresent]" --output text
aws iam list-users --profile finanzas --query "Users[].UserName" --output text
aws iam list-access-keys --user-name finanzas-admin --profile finanzas --query "AccessKeyMetadata[].Status" --output text
aws iam list-user-policies --user-name finanzas-admin --profile finanzas --output text
aws iam list-attached-user-policies --user-name finanzas-admin --profile finanzas --query "AttachedPolicies[].PolicyName" --output text
aws cloudtrail describe-trails --profile finanzas
aws accessanalyzer list-analyzers --profile finanzas
```
Esperado: `finanzas-admin` (nunca root); `1` y `0` (MFA del root, sin claves de root); `finanzas-admin` sin claves de acceso o con las que el usuario explique.

### 6.2 Roles IAM: políticas y confianzas frente a `infra/` (P3, P9)
Lista de roles: `aws iam list-roles --profile finanzas --query "Roles[].RoleName" --output text` (se queda con los `finanzas-*`). Se esperan 27: los 22 de Lambda (las carpetas de `infra/politicas/` con `confianza.json` de `lambda.amazonaws.com`), `finanzas-scheduler-recurrentes`, `finanzas-scheduler-resumen-ia`, `finanzas-budgets-accion`, `finanzas-github-staging` y `finanzas-github-produccion`. En cada uno (`N` = nombre del rol; la política en línea se llama igual que el rol, **salvo en los dos roles de GitHub, donde se llama `<rol>-despliegue`**: corregido el 17/12/2026 tras ejecutar la auditoría):
```zsh
aws iam get-role-policy --role-name "${N}" --policy-name "${N}" --profile finanzas --query PolicyDocument --output json
aws iam get-role --role-name "${N}" --profile finanzas --query Role.AssumeRolePolicyDocument --output json
aws iam list-role-policies --role-name "${N}" --profile finanzas --output text
aws iam list-attached-role-policies --role-name "${N}" --profile finanzas --query "AttachedPolicies[].PolicyName" --output text
aws iam list-role-tags --role-name "${N}" --profile finanzas --output text
```
Comparación: `jq -S .` de cada salida frente a `jq -S .` de `infra/politicas/${N}/permisos.json` y `confianza.json`, con `diff`. Esperado: sin diferencias, una sola política en línea, **ninguna adjunta** y las cuatro etiquetas.

Validación (confirmar; gratis, no cambia nada), para cada `permisos.json`:
```zsh
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document "file://infra/politicas/${N}/permisos.json" --profile finanzas --query "findings[].[findingType,issueCode]" --output text
```

### 6.3 Lambdas: configuración (P1, P3, P8, P11)
```zsh
aws lambda list-functions --profile finanzas --query "Functions[].[FunctionName,Runtime,Architectures[0],MemorySize,Timeout,TracingConfig.Mode,LoggingConfig.LogGroup,Role]" --output text
aws lambda get-account-settings --profile finanzas --query "AccountLimit.ConcurrentExecutions"
```
Esperado: 22 funciones `finanzas-*`, `python3.13`, `arm64`, X-Ray `Active` (las dos de `plataforma/alta` no usan Tracer en el código: se anota qué tienen), cada una con **su** rol y su grupo de logs.

### 6.4 Lambdas: código desplegado, mapeos y fallos (P3, P6, P10)
Por función (`F`):
```zsh
aws lambda get-function-configuration --function-name "${F}" --profile finanzas --query "[CodeSha256,Layers[].Arn,DeadLetterConfig.TargetArn]" --output text
aws lambda get-function-configuration --function-name "${F}" --profile finanzas --query "Environment.Variables" --output json
aws lambda get-function-event-invoke-config --function-name "${F}" --profile finanzas
aws lambda get-policy --function-name "${F}" --profile finanzas --query Policy --output text
```
- `CodeSha256` frente a `openssl dgst -sha256 -binary dist/<contexto>.zip | base64` tras `make empaquetar CONTEXTO=<contexto>` (local, no toca AWS). Un `CodeSha256` distinto es **deriva de código** (como el publicador en la etapa 9).
- Las variables de entorno son configuración, no secretos; si apareciera algo que parezca un secreto, es bloqueante y **no** se copia al informe.
- `get-function-event-invoke-config`: en los consumidores asíncronos (proyectores, alertas, contador, huellas, copia, tickets-eventos, ejecutor, generador, procesador de importación). Esperado: reintentos acotados y `OnFailure` a su cola.
- `get-policy`: quién puede invocar, con `SourceArn` concreto.
```zsh
aws lambda list-event-source-mappings --profile finanzas --query "EventSourceMappings[].[FunctionArn,State,ScalingConfig.MaximumConcurrency,BisectBatchOnFunctionError,MaximumRetryAttempts,DestinationConfig.OnFailure.Destination]" --output text
aws lambda list-event-source-mappings --profile finanzas --query "EventSourceMappings[].[FunctionArn,FunctionResponseTypes]" --output text
```
Esperado: el de la cola de tickets con `MaximumConcurrency` 2; el de solicitudes con 2; el del stream con bisect, destino de fallos y `ReportBatchItemFailures`.

### 6.5 API Gateway (P6, P8, P9)
```zsh
aws apigatewayv2 get-api --api-id z95mnpns7e --profile finanzas --query "[ProtocolType,DisableExecuteApiEndpoint,CorsConfiguration]"
aws apigatewayv2 get-stage --api-id z95mnpns7e --stage-name '$default' --profile finanzas --query "[DefaultRouteSettings,RouteSettings]"
aws apigatewayv2 get-stage --api-id z95mnpns7e --stage-name '$default' --profile finanzas --query "AccessLogSettings"
aws apigatewayv2 get-routes --api-id z95mnpns7e --profile finanzas --query "Items[].[RouteKey,AuthorizationType,AuthorizerId]" --output text
aws apigatewayv2 get-authorizers --api-id z95mnpns7e --profile finanzas
```
Esperado: endpoint activo; CORS igual a `infra/apigateway/cors.json`; por defecto 1/5 y cada `GET` 5/10 (ADR 0019); formato de los logs sin `$context.identity.sourceIp`; 29 rutas, todas `JWT` con el mismo authorizer y **las mismas** que `contratos/api/openapi.yaml` (comparar las dos listas).

### 6.6 DynamoDB (P4, P6, P10)
```zsh
aws dynamodb describe-table --table-name finanzas-datos --profile finanzas --query "Table.[DeletionProtectionEnabled,BillingModeSummary.BillingMode,OnDemandThroughput,StreamSpecification,SSEDescription]"
aws dynamodb describe-table --table-name finanzas-datos --profile finanzas --query "Table.GlobalSecondaryIndexes[].[IndexName,OnDemandThroughput]"
aws dynamodb describe-table --table-name finanzas-idempotencia --profile finanzas --query "Table.[DeletionProtectionEnabled,OnDemandThroughput,SSEDescription]"
aws dynamodb describe-continuous-backups --table-name finanzas-datos --profile finanzas --query "ContinuousBackupsDescription.PointInTimeRecoveryDescription"
aws dynamodb describe-time-to-live --table-name finanzas-datos --profile finanzas
aws dynamodb describe-time-to-live --table-name finanzas-idempotencia --profile finanzas
```
Registro de migraciones (solo `SISTEMA`, nunca `USER#`): `scripts/migrar.sh --simular` **(confirmar)**, que debe decir "Nada que aplicar".

### 6.7 Logs: retención (P8, P11)
```zsh
aws logs describe-log-groups --profile finanzas --query "logGroups[].[logGroupName,retentionInDays,storedBytes]" --output text
```
Esperado: todos los grupos del proyecto (Lambdas y logs de acceso de la API) con `7`. Un grupo con `None` es un hallazgo (retención infinita).

### 6.8 Logs: privacidad, solo recuentos (P12) **(confirmar)**
CloudWatch Logs Insights sobre todos los grupos `finanzas-*`, últimos 7 días (lo que hay). Una consulta por nombre de campo, escrita en un JSON temporal para `--cli-input-json` (lleva paréntesis):
```text
filter @message like /"importeCentimos"/ | stats count(*) as coincidencias by @log
```
Campos: `"importeCentimos"`, `"nota"`, `"comercio"`, `"concepto"`, `"email"`, `Bearer `, `eyJ` (inicio de un JWT), `"authorization"`, `"event":` (un `log_event=True`). La consulta **nunca** lleva `fields @message`. Después, `aws logs get-query-results --query-id <id> --profile finanzas`.
- Coste: 0,005 $ por GB analizado, dentro de los 5 GB gratuitos (los grupos tienen KB o pocos MB).
- Una coincidencia no es por sí sola un fallo (un nombre de campo puede aparecer en un mensaje de validación sin valor): el informe da el grupo y el número, y el revisor B dice desde qué línea de código puede salir.

### 6.9 Eventos, Scheduler, colas y SNS (P2, P5, P10)
```zsh
aws events list-rules --event-bus-name finanzas-eventos --profile finanzas --query "Rules[].[Name,State]" --output text
aws events describe-rule --name "${R}" --event-bus-name finanzas-eventos --profile finanzas --query EventPattern --output text
aws events list-targets-by-rule --rule "${R}" --event-bus-name finanzas-eventos --profile finanzas --query "Targets[].[Arn,DeadLetterConfig.Arn,RetryPolicy]"
aws scheduler list-schedules --group-name finanzas-app --profile finanzas --query "Schedules[].[Name,State]" --output text
aws scheduler get-schedule --group-name finanzas-app --name finanzas-ejecutor-recurrentes --profile finanzas --query "[ScheduleExpressionTimezone,State,Target.DeadLetterConfig,Target.RetryPolicy]"
aws scheduler get-schedule --group-name finanzas-app --name finanzas-generador-resumen-ia --profile finanzas --query "[ScheduleExpressionTimezone,State,Target.DeadLetterConfig,Target.RetryPolicy]"
aws sqs list-queues --queue-name-prefix finanzas- --profile finanzas --output text
aws sqs get-queue-attributes --queue-url "${Q}" --attribute-names ApproximateNumberOfMessages RedrivePolicy SqsManagedSseEnabled MessageRetentionPeriod --profile finanzas
aws sns list-topics --profile finanzas --output text
aws sns list-subscriptions-by-topic --topic-arn "${TEMA}" --profile finanzas --query "Subscriptions[].[Protocol,SubscriptionArn]" --output text
```
- Patrones de las reglas frente a `infra/eventos/*.json`.
- Colas: **solo el número** de mensajes (nunca `receive-message`). Una cola de fallidos con mensajes es hallazgo de P10 salvo causa conocida.
- SNS: sin `Endpoint` (son emails). Que cada suscripción de `finanzas-avisos` tiene su filtro lo comprueba el script de la etapa 7 o `get-subscription-attributes` con `--query "Attributes.[FilterPolicyScope,PendingConfirmation]"`, sin imprimir el filtro (lleva el `sub`).

### 6.10 S3 y CloudFront (P9, P12)
Para `finanzas-web-79d2d087`, `finanzas-web-staging-5edb5483`, `finanzas-importaciones-48109cfd` y `finanzas-tickets-340cec2e` (`B`):
```zsh
aws s3api get-public-access-block --bucket "${B}" --profile finanzas
aws s3api get-bucket-encryption --bucket "${B}" --profile finanzas
aws s3api get-bucket-ownership-controls --bucket "${B}" --profile finanzas
aws s3api get-bucket-policy --bucket "${B}" --profile finanzas --query Policy --output text
aws s3api get-bucket-tagging --bucket "${B}" --profile finanzas
aws s3control get-public-access-block --account-id "${CUENTA}" --profile finanzas
```
Solo en los de subida: `get-bucket-lifecycle-configuration`, `get-bucket-cors` (frente a `infra/s3/*/`) y `aws s3api list-objects-v2 --bucket "${B}" --profile finanzas --query KeyCount` (solo el número; en tickets debería ser 0 o casi).
```zsh
aws cloudfront get-distribution-config --id E11JG4XWC1ZG0Q --profile finanzas --query "DistributionConfig.[DefaultCacheBehavior.ViewerProtocolPolicy,DefaultCacheBehavior.ResponseHeadersPolicyId,ViewerCertificate.MinimumProtocolVersion,HttpVersion,PriceClass]"
aws cloudfront get-distribution-config --id E13NVG9NCN8ZIB --profile finanzas --query "DistributionConfig.[DefaultCacheBehavior.ViewerProtocolPolicy,DefaultCacheBehavior.ResponseHeadersPolicyId,ViewerCertificate.MinimumProtocolVersion,HttpVersion,PriceClass]"
aws cloudfront get-response-headers-policy --id "${POLITICA}" --profile finanzas
```
Cabeceras frente a `infra/cloudfront/cabeceras-seguridad.json`.

### 6.11 Cognito, SSM y Bedrock (P9, P12)
```zsh
aws cognito-idp describe-user-pool --user-pool-id eu-south-2_EVKzVxutg --profile finanzas --query "UserPool.[DeletionProtection,MfaConfiguration,Policies.PasswordPolicy,AdminCreateUserConfig,UserPoolTier,LambdaConfig]"
aws cognito-idp describe-user-pool-client --user-pool-id eu-south-2_EVKzVxutg --client-id 36jurarn0e47hgdkc05t0igvbm --profile finanzas --query "UserPoolClient.[ExplicitAuthFlows,WriteAttributes,AccessTokenValidity,RefreshTokenValidity,TokenValidityUnits,PreventUserExistenceErrors,EnableTokenRevocation]"
aws ssm describe-parameters --profile finanzas --query "Parameters[].[Name,Type,Tier]" --output text
aws bedrock get-model-invocation-logging-configuration --profile finanzas
```
Nunca `list-users` (emails) ni `get-parameter` (valor). Esperado: `WriteAttributes` sin `email` en el cliente de pruebas, SSM `Standard`, registro de invocaciones de Bedrock vacío.

### 6.12 Alarmas, presupuestos y corte (P6, P8, P11)
```zsh
aws cloudwatch describe-alarms --profile finanzas --query "MetricAlarms[].[AlarmName,StateValue,ActionsEnabled]" --output text
aws budgets describe-budgets --account-id "${CUENTA}" --profile finanzas --query "Budgets[].[BudgetName,BudgetLimit.Amount,CostTypes.IncludeCredit]" --output text
aws budgets describe-notifications-for-budget --account-id "${CUENTA}" --budget-name finanzas-presupuesto-mensual --profile finanzas
aws budgets describe-budget-actions-for-budget --account-id "${CUENTA}" --budget-name finanzas-presupuesto-mensual --profile finanzas --query "Actions[].[ActionThreshold,Status,ApprovalModel,Definition.IamActionDefinition.Roles]"
```
Esperado: 10 alarmas (ADR 0019 y mantenimientos 01 y 03); `IncludeCredit` `false`; la acción con **los 22 roles de Lambda** (los mismos que `infra/politicas/finanzas-budgets-accion/permisos.json`).

Opcional, de pago **(D3)**: `aws ce get-anomaly-monitors`, `aws ce get-anomaly-subscriptions` y `aws ce get-cost-and-usage` del mes por servicio (0,01 $ por llamada).

### 6.13 Inventario por etiquetas y deriva frente al registro (P3, P9, P11)
```zsh
aws resourcegroupstaggingapi get-resources --tag-filters Key=Proyecto,Values=finanzas-app --profile finanzas --query "ResourceTagMappingList[].ResourceARN" --output text
aws resourcegroupstaggingapi get-resources --tag-filters Key=Proyecto,Values=finanzas-app --profile finanzas --query "ResourceTagMappingList[].[ResourceARN,Tags]" --output json
aws resourcegroupstaggingapi get-resources --tag-filters Key=Proyecto,Values=finanzas-app --region us-east-1 --profile finanzas --query "ResourceTagMappingList[].ResourceARN" --output text
aws s3api list-buckets --profile finanzas --query "Buckets[].Name" --output text
```
- La tercera, para lo global que se etiqueta en `us-east-1` (CloudFront). IAM no sale en esta API: va con `list-role-tags` (6.2).
- **Deriva** = la diferencia en los dos sentidos entre "lo etiquetado + lo que no admite etiquetas (OAC, políticas en línea, permisos, mapeos, rutas)" y las filas de `docs/registro-recursos.md`. También: recursos `finanzas-*` de 6.3, 6.7, 6.9 y 6.10 que no salen etiquetados, y etiquetas incompletas (`Etapa`, `Contexto`, `GestionadoPor=cli`).

### 6.14 Local y GitHub
- `make lint test contratos` (recuento por carpeta) y `scripts/probar-hooks-agentes.sh` **(confirmar)**: evidencia de P7.
- `gh run list --workflow ci.yml --limit 10` **(confirmar: no está en la lista de lectura de CLAUDE.md; o lo ejecuta el usuario)**: el CI pasa en cada push.

## 7. Formato del informe `docs/v2/04-auditoria.md`

```markdown
# Mejora 04: auditoría de buenas prácticas (dd/mm/aaaa)

## 1. Resumen
| # | Principio | Pilar WA | Valoración | Evidencia principal | B / I / M | Riesgos aceptados citados |
|---|---|---|---|---|---|---|
| P1 | Responsabilidad única | Excelencia operativa | Cumple | `ruta:línea`, test, comando 6.n | 0 / 1 / 2 | ADR ... |
(12 filas)

## 2. Hallazgos
### H-NN: título corto   (ID estable y correlativo, H-01, H-02...; sustituye al formato H-P<n>-<m>, 17/12/2026)
- **Severidad:** bloqueante | importante | menor
- **Principio y pilar:** P<n>, <pilar>
- **Evidencia:** `ruta:línea`, `archivo::test` o comando 6.n con su salida resumida (sin datos personales ni ID de cuenta)
- **Qué incumple:** regla de CLAUDE.md (sección) o ADR
- **Propuesta:** qué cambiar, quién (tester, implementador, hilo principal en AWS, usuario), esfuerzo (S, M, L), coste en AWS y si cambia un ADR (enmienda o ADR nuevo)
- **¿Fitness function?:** FF-nn que lo vigilaría a partir de ahora, si la hay

## 3. Riesgos aceptados citados (no cuentan como hallazgo)
| Principio | Riesgo | Dónde está aceptado | ¿Sigue igual? |

## 4. Evidencia de AWS
| Comando (6.n) | Qué se esperaba | Qué salió (resumido) | Valoración |

## 5. Para elegir (el usuario)
- [ ] H-P..: propuesta (esfuerzo, coste)
```

Severidad:
- **Bloqueante:** rompe una regla de CLAUDE.md (secciones 3 o 4), la seguridad o la privacidad, o puede perder o duplicar datos. Si se encuentra uno, el hilo principal avisa al usuario en el momento, sin esperar al informe.
- **Importante:** degrada un principio con un riesgo real que no está aceptado en ningún ADR.
- **Menor:** documentación desactualizada, deuda técnica o estilo, sin riesgo inmediato.

## 8. Fitness functions (propuesta para el ADR 0035)

### 8.1 Qué son y dónde van
Una *fitness function* es un test que comprueba una propiedad de la **arquitectura** (no del comportamiento): "ningún contexto importa otro", "ninguna política IAM da `*` sin justificar". Leen el código fuente (con `ast`), `contratos/` e `infra/`, sin AWS ni moto, en milisegundos.

- **Carpeta:** `backend/tests/arquitectura/` (D1), con un módulo de ayudas `backend/tests/arquitectura/analisis.py` (recorrer archivos, imports con `ast`, leer JSON y YAML) para no repetir código en cada test.
- **Excepciones explícitas:** cada test que admite excepciones las declara en un diccionario `EXCEPCIONES = {"ruta": "motivo (ADR NNNN)"}`. Un test aparte comprueba que **cada motivo cita un ADR o una línea de "Pendiente"** y que ninguna excepción apunta a un archivo que ya no existe (así no se acumulan excepciones muertas).
- **Cada fitness function tiene su test del comprobador** con un ejemplo malo sintético, como ya hacen `test_el_comprobador_detecta_las_tres_formas_de_importar` y `test_el_comprobador_de_publicacion_detecta_todas_las_formas` (`test_reglas_de_capas.py:40` y `:118`): si el comprobador no detecta el ejemplo malo, el test principal podría pasar sin demostrar nada.

### 8.2 Inventario: lo que ya hay y lo que se propone

| ID | Qué comprueba | Por qué | Cobertura hoy | Prioridad |
|---|---|---|---|---|
| FF-01 | `dominio/`, `aplicacion/` y `compartido/` no importan boto3, botocore, Powertools ni `mypy_boto3_*` | Hexagonal (CLAUDE.md 3.2, ADR 0001) | **Cubierta:** ruff TID251 (`backend/pyproject.toml:66-97`) en todo el código en cada `make lint` y en el CI, más el hook de calidad. **No se duplica** | - |
| FF-01b | Cada extra de `boto3-stubs[...]` del grupo `dev` tiene su `mypy_boto3_<servicio>` en `banned-api` | Un servicio nuevo sin su línea en `banned-api` abre una puerta lateral a FF-01 (estado.md, "Pendiente": "Cada servicio de AWS nuevo") | **No cubierta** (hoy cumple: 8 extras, 8 entradas) | Alta |
| FF-02 | Dirección de las dependencias dentro de cada contexto y de `plataforma/*`: `dominio/` no importa `aplicacion/`, `infraestructura/` ni `entrada/`; `aplicacion/` no importa `infraestructura/` ni `entrada/`; `infraestructura/` no importa `entrada/` | TID251 solo prohíbe AWS: un caso de uso podría importar el repositorio DynamoDB de su propio contexto sin que nada avise | **No cubierta** (hoy cumple: ninguna coincidencia) | Alta |
| FF-03 | Ningún contexto importa otro; solo `plataforma/` y `migraciones/` importan `publicacion/`; `plataforma/` solo esa puerta; el cupo solo desde `entrada/`; `compartido/` no depende de nadie; traductores sin AWS | CLAUDE.md 3.2, ADR 0015 y 0019 | **Cubierta:** `backend/tests/unit/test_reglas_de_capas.py:28, 86, 104, 134, 163, 181`. ADR 0001 (línea 29) aún dice que no lo está: se corrige en el ADR 0035. **Hueco (auditoría H-05):** el test de traductores (`:142-144`) usa una lista fija y no carga `recurrentes/publicacion/traductor.py` ni `importacion/publicacion/traductor.py`; al moverlo, descubrirlos con `glob` | Se mueve (D1) |
| FF-04 | `os.environ` y `os.getenv` solo en `entrada/` (y en `migraciones/__main__.py`, `migraciones/reconciliar_informes/__main__.py`, líneas 30-39, y `plataforma/borrado/entrada/`) | Configuración por entorno en un único sitio (CLAUDE.md 3.3) | **No cubierta** (hoy cumple: 12 archivos, todos en `entrada/`) | Media |
| FF-05 | Ninguna constante de texto del código (no los comentarios) contiene `arn:aws`, `amazonaws.com`, `eu-south-2`, un número de 12 cifras ni los nombres de tabla, bus o bucket | "Nada de valores de infraestructura escritos en el código" (CLAUDE.md 3.3) | **No cubierta** (hoy cumple: solo 2 comentarios en `entrada/dependencias.py`) | Media |
| FF-06 | En `aplicacion/`, como mucho **una** clase con método `ejecutar` por archivo, y se llama como el archivo (`crear_plantilla.py` → `CrearPlantilla`). Los demás archivos solo definen `Protocol`, constantes o funciones puras auxiliares | "Un caso de uso = un archivo = una clase" (CLAUDE.md 3.1) | **No cubierta**. Puede dar rojo (por ejemplo `recurrentes/aplicacion/generacion.py`, `resumen_ia/aplicacion/copias.py`): cada caso es un hallazgo de P1 o una excepción con ADR. Según el revisor A (17/12/2026), sale en verde si el comprobador admite archivos con solo puertos o tipos | Alta |
| FF-07 | Tamaño de cada archivo de `entrada/` por debajo de un tope (trinquete: el máximo de hoy, 293 líneas en `transacciones/entrada/api.py`, redondeado a 300) y complejidad ciclomática con la regla C901 de ruff | "El handler solo traduce" (CLAUDE.md 3.1). El tamaño es un indicador grueso; C901 mide ramas | **No cubierta**. C901 es un cambio de `backend/pyproject.toml` (hilo principal); el umbral se fija tras medir (sección 10) | Media |
| FF-08 | Cada módulo de `entrada/` con una función `handler` atiende un único tipo de disparador (HTTP con `APIGatewayHttpResolver`, o evento, o cola, o S3, o programado), nunca dos | "Una Lambda = un contexto y un tipo de disparador" (CLAUDE.md 3.1) | **No cubierta**. Frágil (depende de los nombres de Powertools) | Baja |
| FF-09 | Todo `POST` del contrato exige `Idempotency-Key` | CLAUDE.md 3.5 | **Cubierta:** `backend/tests/contratos/test_openapi.py:167` | - |
| FF-09b | Paridad contrato y código: cada operación de `openapi.yaml` tiene su `@app.<método>("<ruta>")` en algún `entrada/api.py` y al revés; cada función de un `@app.post` llama a `clave_de_idempotencia`; cada `@app.put` y `@app.delete` llama a `version_esperada` (o a la variante con `If-None-Match` de presupuestos, ADR 0022) | El contrato puede decir `Idempotency-Key` y el handler no usarla: hoy solo lo descubriría una E2E | **No cubierta** | Alta |
| FF-10 | `PUT` y `DELETE` con `If-Match`, 412 y 428 en el contrato | CLAUDE.md 3.4 | **Cubierta:** `test_openapi.py:179` y `:188` | - |
| FF-11 | Todo `contratos/eventos/<Nombre>.v<N>.json` (salvo `comun`) fija `detail.version = N`, `detail-type = Nombre` y el `detail` cerrado | CLAUDE.md 3.4, eventos versionados | **Parcial:** `test_eventos.py:124` solo para los 3 eventos de transacciones; `ResumenMensualRecalculado` y `TransaccionSolicitada` tienen tests propios sin esa regla general | Media |
| FF-12 | Todo diccionario literal de `infraestructura/` con la clave `"tipoEntidad"` lleva también `"schemaVersion"`; cada `CadenaDeUpcasters("<tipo>", ...)` corresponde a un `tipoEntidad` de `docs/modelo-datos.md` | CLAUDE.md 3.4, nivel 1 | **No cubierta**. Probablemente en rojo por `RECEIPTQUOTA#` e `IMPORTCUPO#` (etapa 8 Arch R3): el usuario decide si se corrige o se documenta la excepción (D2) | Alta |
| FF-13 | Migraciones contiguas desde `0001`, con `subir()`, que no tocan AWS al importarse | CLAUDE.md 3.4, nivel 2 | **Cubierta:** `backend/tests/unit/migraciones/test_migraciones_del_repositorio.py:31` y `:40` | - |
| FF-14 | En `infra/politicas/*/permisos.json`: ningún `Allow` con `"Action": "*"` o `"<servicio>:*"`; `"Resource": "*"` en un `Allow` solo si el `Sid` acaba en `NoAdmiteRestringirPorRecurso` **y** las acciones están en la lista de las que no admiten recurso (`xray:PutTraceSegments`, `xray:PutTelemetryRecords`, `dynamodb:ListStreams`); los `Deny` (`finanzas-cortar-app`) pueden usar `*` | Mínimo privilegio (CLAUDE.md 4, "Seguridad"); hoy la justificación del `*` es una convención de nombres que nadie comprueba | **Parcial:** solo para los roles de GitHub (`test_ci_politicas_github.py`); las 22 de Lambda no | Alta |
| FF-15 | Confianzas: los roles de Lambda solo confían en `lambda.amazonaws.com`; los del Scheduler fijan `aws:SourceArn` al ARN del **grupo** `finanzas-app` (nunca `schedule/...`) y `aws:SourceAccount` | El fallo de la etapa 9 (recurrentes sin generar del 09/12 al 13/12) pasó Access Analyzer: así no vuelve | **No cubierta** | Alta |
| FF-16 | Cada rol de Lambda de `infra/politicas/` (confianza en `lambda.amazonaws.com`) está en la lista de `infra/politicas/finanzas-budgets-accion/permisos.json` | ADR 0019: "cada rol de Lambda nuevo se añade a la acción; si no, esa Lambda quedaría fuera del corte" | **No cubierta** (hoy cumple: 22 de 22) | Alta |
| FF-17 | Cada `PREFIJO_IDEMPOTENCIA` es único y coincide con el `LeadingKeys` `<parte antes del punto>.*` de `finanzas-idempotencia` en la política de su rol | estado.md, "Pendiente" (etapa 5): "cada Lambda nueva que use idempotencia: su propio prefijo y su `LeadingKeys`" | **No cubierta** (hoy cumple: 5 APIs) | Media |
| FF-18 | Todo `inject_lambda_context` lleva `log_event=False` **explícito** (ampliada el 17/12/2026 para cubrir H-10: sin el argumento, depende de que nadie ponga `POWERTOOLS_LOGGER_LOG_EVENT`); todo `capture_lambda_handler` y `capture_method` lleva `capture_response=False` explícito | Privacidad (ADR 0008; estado.md, "Cuando convenga", R9). El valor por defecto de `capture_response` es `True` | **Parcial:** solo transacciones, por comportamiento (`backend/tests/integracion/transacciones/test_api.py:686`). Hoy en **rojo** por los 7 handlers de API sin `log_event` (H-10) | Alta |
| FF-19 | Toda API envuelve su respuesta con `sin_cache` | Privacidad (mantenimiento 01, B1) | **Cubierta:** `test_reglas_de_capas.py:193` | - |
| FF-20 | Todo `contextos/*/entrada/api.py` llama a `instalar_cupo` | ADR 0019: cupo por persona en todas las APIs | **No cubierta** (hoy cumple: 7 de 7) | Alta |
| FF-21 | `frontend/src/` no contiene claves de DynamoDB (`USER#`, `TX#`, `SUMMARY#`, `"PK"`, `"SK"`) ni importa SDK de AWS salvo Amplify Auth detrás de su puerto | "El frontend solo conoce la API" (CLAUDE.md 3.2) | **No cubierta**. ESLint ya prohíbe `innerHTML`, `localStorage` y el atributo `style` (ADR 0013 y 0034) | Baja |
| FF-22 | La `ContentSecurityPolicy` de `infra/cloudfront/cabeceras-seguridad.json` no se relaja: `style-src 'self'` sin `'unsafe-inline'`, ningún `'unsafe-'` en ninguna directiva, `default-src 'none'` y `frame-ancestors` presentes (como hoy); HSTS presente | CSP estricta (ADR 0013 y 0034; CLAUDE.md, rol del arquitecto) | **No cubierta** (auditoría H-15; hoy cumple) | Media |
| FF-23 | Toda cabecera de petición que declare `openapi.yaml` (`Idempotency-Key`, `If-Match`, `If-None-Match`...) está, en minúsculas, en `AllowHeaders` de `infra/apigateway/cors.json`, y las de respuesta que lee el frontend (`ETag`, `Location`) en `ExposeHeaders`; todo método del contrato en `AllowMethods` | Auditoría **H-01**: faltaba `if-none-match` y no se podía crear un presupuesto desde la web; ni moto ni `apiFalsa.ts` simulan CORS | **No cubierta** (hoy en **rojo**: falta `if-none-match`) | Alta |
| FF-24 | Ningún archivo de `docs/**`, `infra/**`, `scripts/**` ni `backend/tests/**` contiene un secreto según los patrones de `.claude/hooks/agentes/sin-secretos.sh` (leídos del propio hook: una sola fuente) | CLAUDE.md 4, "Seguridad": hoy solo lo vigilan los hooks de los subagentes (auditoría H-03) | **No cubierta** | Alta |
| FF-25 | `infra/apigateway/stage.json` (nuevo, H-16) fija 1/5 por defecto y 5/10 en **cada** `GET` de `openapi.yaml`, y su formato de logs de acceso no lleva `$context.identity.sourceIp` | ADR 0019; el throttling por ruta solo estaba en `docs/comandos/` | **No cubierta** | Media |
| FF-26 | Ningún `logger.exception` en `contextos/*/entrada/` ni `plataforma/*/entrada/` (se usa el resumen del error, como `tickets/entrada/errores_en_logs.py`) | Privacidad: la cadena de excepciones de botocore puede llevar claves o valores (auditoría H-09) | **No cubierta** (hoy en **rojo**: 7 usos) | Media |

Lo que **no** se convierte en fitness function, y por qué:
- **Propiedad de ítems por prefijo de SK** (cada repositorio solo escribe sus prefijos): el prefijo se construye con f-strings y variables; un análisis estático daría falsos positivos. Lo siguen vigilando los tests de integración de cada repositorio (por ejemplo, "plantillas solo escribe `TEMPLATE#`", etapa 4) y el `revisor`.
- **Que los consumidores acepten la versión actual y la anterior de un evento:** hoy solo existe la v1. Se escribe el test el día que exista una v2.
- **Configuración desplegada en AWS** (retención, throttling, PITR): los tests no tienen credenciales (ADR 0031, punto 8). Es la sección 6, que se repite en cada auditoría.

### 8.3 Cómo se demuestra que una fitness function protege algo
La mayoría pasan en verde desde el primer día porque el código ya cumple. Su "rojo" se demuestra de dos maneras:
1. **El test del comprobador** con un ejemplo malo sintético (lo escribe el `tester`, falla si el comprobador no detecta el ejemplo).
2. **Prueba de mutación del hilo principal**, una por fitness function nueva: estropear temporalmente el código o un JSON (por ejemplo, un `import` de `infraestructura` en un caso de uso, `"Resource": "*"` en una política, quitar un rol de `finanzas-budgets-accion`), ver el rojo con el mensaje esperado y restaurar. Se anotan en este plan, en una sección 17 que se añade al terminar el paso 3.

Las que salgan **en rojo de verdad** (FF-06 o FF-12, previsiblemente) son hallazgos de la auditoría: el usuario decide si se corrige el código o se declara la excepción con su ADR.

## 9. Pasos (bucle del ADR 0031)

1. **`arquitecto`:** este plan, el borrador del ADR 0035. **El usuario aprueba** y resuelve D1 a D5.
2. **Auditoría:** los tres `revisor` en paralelo (sección 5) y los comandos de la sección 6 (hilo principal). El `arquitecto` redacta `docs/v2/04-auditoria.md` (sección 7). **El usuario elige** qué hallazgos se arreglan y qué fitness functions entran (D2).
3. **`tester`:** fitness functions elegidas en `backend/tests/arquitectura/` (sección 10), más los tests en rojo de las correcciones elegidas. Antes, el hilo principal cambia el `Makefile` (sección 11).
4. **`implementador`:** las correcciones elegidas hasta el verde. Las fitness functions no necesitan código de producción, salvo cuando dan rojo de verdad.
5. **Hilo principal en AWS** (solo si una corrección lo pide), con confirmación, `/registrar-recurso` y `docs/comandos/mejora-04.sh`. Ojo: como mucho 5 versiones por política gestionada (las de los roles son en línea y no tienen versiones); las 10 alarmas gratuitas ya están ocupadas.
6. **E2E** de lo tocado, en staging (web) y contra la API: repetir con la misma `Idempotency-Key` y editar con un `If-Match` antiguo (412). Si solo cambian tests y documentación, basta con el CI en verde y el despliegue de la `v2.1.0`.
7. **`revisor` final:** `Veredicto: SIN BLOQUEANTES`.
8. **`documentador`:** `docs/estado.md`, `CHANGELOG.md` (`[2.1.0] (dd/mm/aaaa)`), un resumen de buenas prácticas para el portfolio (en `docs/`, por ejemplo `docs/buenas-practicas.md`, que enlaza a la auditoría y a las fitness functions) y el borrador del PR. El ADR 0035 pasa a "aceptada" (lo actualiza el `arquitecto`). **Cambio (20/12/2026):** `docs/buenas-practicas.md` no se escribe; el resumen para el portfolio es `docs/v2/04-auditoria.md` (sección "Resultado de la v2.1"). El borrador del PR lo escribe el `arquitecto` en `docs/v2/04-actualizacion-v2.1-pr.md`, porque `docs/v2/` es suyo (ADR 0031).
   **Fuera del bloque:** la carga de trabajo de Well-Architected Tool (D5) se aplaza a un bloque posterior (no existe en eu-south-2; se haría en eu-west-3).
9. **El usuario:** commits agrupados al final, PR, fusión y etiqueta `v2.1.0`.

## 10. Tests para el `tester` (paso 3)

Para cada fitness function elegida, en `backend/tests/arquitectura/test_<tema>.py`: el test sobre el repositorio real y su test del comprobador. Casos concretos:

- **analisis.py (ayudas):** recorre `backend/` sin `.venv/` ni `tests/`; extrae imports con `ast` en las tres formas (`import a.b`, `from a.b import c`, `from a import b` como `a.b`), incluidos los que van dentro de `if TYPE_CHECKING:` (cuentan igual) y dentro de funciones.
- **FF-01b:** extrae los extras de la línea `boto3-stubs[...]` de `pyproject.toml` y las claves de `banned-api`. Comprobador: un extra `scheduler` sin `mypy_boto3_scheduler` se detecta; un extra con guion (`bedrock-runtime`) se convierte en `mypy_boto3_bedrock_runtime`.
- **FF-02:** comprobador con `from contextos.x.infraestructura.repo import R` dentro de `contextos/x/aplicacion/`, con `import contextos.x.entrada.api` dentro de `dominio/` y con `from contextos.x import infraestructura` (forma de paquete). Límite: `aplicacion/` importando su propio `dominio/` es válido; `entrada/` importando `infraestructura/` es válido. Aplica también a `plataforma/<pieza>/`.
- **FF-04:** comprobador con `os.environ["X"]`, `os.environ.get("X")`, `os.getenv("X")` y `from os import environ`. Límite: un texto `"os.environ"` en un docstring no cuenta (se analiza el AST, no el texto).
- **FF-05:** comprobador con `TABLA = "finanzas-datos"`, un ARN y `"eu-south-2"` en una constante; límite: lo mismo en un comentario o en un docstring de módulo **no** cuenta; `"finanzas-"` suelto tampoco.
- **FF-06:** comprobador con dos clases con `ejecutar` en un archivo (rojo), una clase `CrearPlantilla` en `editar_plantilla.py` (rojo), un archivo de solo `Protocol` (verde) y uno de constantes (verde, como `informes/aplicacion/lapidas.py`).
- **FF-07:** el hilo principal mide antes C901 con `ruff check --select C901` (umbrales 10 y 15) y el tamaño de `entrada/`; el tope se fija al valor medido (trinquete). Comprobador: un archivo sintético de 301 líneas en `entrada/` da rojo.
- **FF-09b:** lee `openapi.yaml` y los decoradores `@app.<método>("...")` de los `entrada/api.py` (convierte `<id_>` en `{id}`). Comprobador: una ruta del contrato sin handler, un handler sin ruta en el contrato, un `@app.post` sin `clave_de_idempotencia` y un `@app.delete` sin `version_esperada`. Límite: el `PUT` de presupuestos con `If-None-Match` (excepción con ADR 0022).
- **FF-11:** todos los `contratos/eventos/*.v<N>.json` salvo `comun.v1.json`. Comprobador: un esquema `X.v2.json` con `version: {const: 1}` da rojo; uno sin `unevaluatedProperties: false` en `detail` da rojo.
- **FF-12:** comprobador con `{"tipoEntidad": "X", "fotos": 1}` (rojo) y con `{"tipoEntidad": "X", "schemaVersion": 1}` (verde); límite: un diccionario sin `tipoEntidad` (por ejemplo, una clave `{"PK": ..., "SK": ...}`) no cuenta. Y una `CadenaDeUpcasters("Inventada", ...)` sin fila en `modelo-datos.md` da rojo.
- **FF-14:** comprobador con `Action: "s3:*"` (rojo), `Action: "*"` (rojo), `Resource: "*"` con `Sid` sin el sufijo (rojo), `Resource: "*"` con el sufijo pero acción `dynamodb:GetItem` (rojo), `Resource: ["*"]` en lista (rojo), `Deny` con `*` (verde), `NotAction` en un `Allow` (rojo). Límite: `Action` como texto o como lista.
- **FF-15:** comprobador con un rol del Scheduler cuyo `aws:SourceArn` es `.../schedule/finanzas-app/x` (rojo), con `.../schedule/finanzas-app/*` (rojo) y con el ARN del grupo (verde); un rol de Lambda que confía también en `ec2.amazonaws.com` (rojo).
- **FF-16:** comprobador quitando un rol de la lista (rojo) y añadiendo una carpeta de rol de Lambda nueva (rojo hasta añadirla). Límite: los roles que no son de Lambda (Scheduler, GitHub, Budgets) no se exigen. El ARN se compara por el nombre del rol, sin el ID de cuenta.
- **FF-17:** comprobador con dos APIs con el mismo prefijo (rojo) y con un prefijo `tickets-api.url` frente a `LeadingKeys` `tickets.*` (rojo).
- **FF-18:** comprobador con `log_event=True` (rojo), `inject_lambda_context(correlation_id_path=...)` sin `log_event` (rojo, H-10), `log_event=False` (verde), `capture_lambda_handler()` sin argumentos (rojo, el valor por defecto guarda la respuesta) y `capture_response=False` (verde). Límite: el decorador usado como `@logger.inject_lambda_context` sin paréntesis también es rojo.
- **FF-20:** comprobador con un `api.py` sintético sin `instalar_cupo` (rojo).
- **FF-22:** comprobador con `style-src 'self' 'unsafe-inline'` (rojo), `script-src 'self' 'unsafe-eval'` (rojo), sin `default-src` (rojo), sin `StrictTransportSecurity` (rojo) y la política actual (verde).
- **FF-23:** comprobador con un contrato que declara `If-None-Match` y un `cors.json` sin `if-none-match` (rojo, el caso real de H-01); límite: mayúsculas y minúsculas (`If-Match` frente a `if-match`) son la misma cabecera; `Authorization` y `Content-Type` se exigen aunque el contrato no las declare como parámetro; un `ETag` de respuesta sin `etag` en `ExposeHeaders` (rojo).
- **FF-24:** comprobador con un archivo sintético con un patrón de secreto (rojo) y con los marcadores permitidos (`<CONTRASEÑA_TEMPORAL>`, `<CUENTA>`) (verde). Los patrones se leen de `sin-secretos.sh`; si el test no los encuentra, falla con un mensaje claro (no en verde). En `backend/tests/**` se aplica el juego reducido de patrones, como el propio hook (sin las contraseñas en JSON o YAML). **Dos cuidados:**
  - los ejemplos malos del comprobador se construyen **en tiempo de ejecución** (concatenando, `"AKIA" + "ABCDEFGHIJKLMNOP"`) y se escriben en `tmp_path`: si estuvieran literales en el archivo de test, FF-24 se detectaría a sí misma y el hook `sin-secretos.sh` no dejaría escribirlo;
  - `scripts/probar-hooks-agentes.sh` contiene ejemplos ficticios literales (líneas 241 y 243: una contraseña en la CLI y la cabecera de una clave privada), así que va en `EXCEPCIONES` con el motivo "ejemplos ficticios de las pruebas del harness (ADR 0031)". Cualquier otra coincidencia **no** se exceptúa: se corrige.
- **FF-25:** con el formato de la sección 10.1. Comprobador con un `GET` del contrato sin su entrada en `RouteSettings` (rojo), una entrada de `RouteSettings` que no es un `GET` del contrato (rojo: ajuste huérfano o ruta de escritura con el techo de lectura), 5/10 cambiado a 50/100 (rojo), `DefaultRouteSettings` distinto de 1/5 (rojo), `DetailedMetricsEnabled: true` en cualquier sitio (rojo, se cobran: ADR 0019), `$context.identity.sourceIp` en el formato (rojo), cualquier otra `$context.identity.` o `$context.authorizer.` (rojo: IP, agente de usuario o `sub`) y un `Format` que no es JSON válido (rojo). Límite: `5` y `5.0` son el mismo número; la ausencia de `DetailedMetricsEnabled` cuenta como `false`.
- **FF-26:** comprobador con `logger.exception(...)` en un `entrada/` sintético (rojo) y fuera de `entrada/` (no aplica); límite: `logger.error` con el resumen del error es válido.
- **Excepciones:** un test comprueba que cada motivo de `EXCEPCIONES` contiene `ADR 0` o `Pendiente`, y que cada ruta existe.

Cómo se comprueba que está terminado: `make test` ejecuta `tests/arquitectura` (se ve en la salida), el job `backend` del CI también, y cada fitness function nueva tiene su prueba de mutación anotada (8.3).

### 10.1 Formato de `infra/apigateway/stage.json` (H-16, lo comparten FF-25 y el implementador)

Es **un subconjunto literal de la salida de `get-stage`**, para que la deriva se compruebe con `jq -S` + `diff` como en 6.2. El implementador **no lo escribe a mano**: el hilo principal lo genera (solo lectura) y el implementador lo guarda tal cual:

```zsh
aws apigatewayv2 get-stage --api-id z95mnpns7e --stage-name '$default' --profile finanzas --query "{DefaultRouteSettings:DefaultRouteSettings,RouteSettings:RouteSettings,AccessLogSettings:AccessLogSettings}" --output json
```

Forma (las claves de primer nivel son exactamente estas tres; ninguna más):

```json
{
  "DefaultRouteSettings": {
    "DetailedMetricsEnabled": false,
    "ThrottlingBurstLimit": 5,
    "ThrottlingRateLimit": 1.0
  },
  "RouteSettings": {
    "GET /v1/transacciones": { "DetailedMetricsEnabled": false, "ThrottlingBurstLimit": 10, "ThrottlingRateLimit": 5.0 },
    "GET /v1/transacciones/{fecha}/{id}": { "...": "igual, 5.0 / 10" }
  },
  "AccessLogSettings": {
    "DestinationArn": "arn:aws:logs:eu-south-2:<cuenta real, como el resto de infra/>:log-group:/aws/apigateway/finanzas-api",
    "Format": "{\"requestId\":\"$context.requestId\", ... }"
  }
}
```

Reglas que comprueba FF-25:
- `DefaultRouteSettings`: `ThrottlingRateLimit` 1 y `ThrottlingBurstLimit` 5 (ADR 0019).
- `RouteSettings`: el **conjunto de claves es exactamente** el de los `GET` de `openapi.yaml` (hoy 15: transacciones 2, plantillas 2, presupuestos 2, recurrentes 2, importaciones 1, tickets 2, informes 4), con la clave `"GET <ruta del contrato>"` tal como la escribe API Gateway (`{fecha}`, `{id}`, `{categoria}`). Cada una, 5 / 10. Ni una de más ni una de menos.
- `DetailedMetricsEnabled`: `false` o ausente en todos los niveles.
- `AccessLogSettings.Format` es un texto que contiene JSON válido; no contiene `$context.identity.` (ni `sourceIp` ni `userAgent`) ni `$context.authorizer.` (el `sub` es dato personal). Hoy es el de `docs/comandos/etapa-2.sh:86`: `requestId`, `time`, `routeKey`, `status`, `latencyMs`, `integrationStatus`, `integrationLatencyMs`, `integrationError` y `error`.
- `DestinationArn` no se comprueba (lleva el ID de cuenta, como las políticas de `infra/politicas/`; FF-05 solo mira el código Python).

Uso: es la **fuente** para el próximo `update-stage` (`--route-settings` con `jq .RouteSettings`, `--default-route-settings` y `--access-log-settings`) y la referencia de 6.5. Añadir una ruta `GET` al contrato sin su entrada aquí pone FF-25 en rojo: es lo buscado (hasta ahora dependía de la memoria, como en la etapa 8).

## 11. Cambios de configuración (los hace el hilo principal, no el implementador)
- **`Makefile`:** **hecho el 17/12/2026** (D1 = A): `tests/arquitectura` en `test-backend` y `test-unit`, y `test_reglas_de_capas.py` movido a `backend/tests/arquitectura/`. No hace falta `PERMITIR_SIN_TESTS`: la carpeta ya tiene tests.
- **`backend/pyproject.toml`:** `"C90"` en `select` y `[tool.ruff.lint.mccabe] max-complexity = <medido>` (FF-07), si el usuario lo aprueba con la lista de funciones que superan el umbral.
- Ni `.claude/` ni CLAUDE.md cambian en este bloque, salvo lo que el usuario decida editar de la sección 15.

## 12. Recursos de AWS
- **Auditoría:** ninguno.
- **Opcionales (D5),** gratis, creados por el hilo principal con confirmación, etiquetados (`Proyecto=finanzas-app`, `Etapa=v2-04`, `Contexto=plataforma`, `GestionadoPor=cli`) y registrados:
  - un analizador de **IAM Access Analyzer** de acceso externo, tipo `ACCOUNT` (gratis; el de accesos sin usar es de pago y queda fuera). Necesita una regla de archivo para las confianzas OIDC de GitHub, que son externas a propósito;
  - una **carga de trabajo en AWS Well-Architected Tool** con la lente Serverless, rellenada con la auditoría (gratis, solo para el portfolio). **Aplazada (20/12/2026), no forma parte del bloque:** la herramienta no existe en eu-south-2; se creará en eu-west-3 en un bloque posterior.
- **Resultado (20/12/2026):** CORS de la API con `if-none-match` (H-01), Block Public Access de la cuenta (H-23), analizador `finanzas-acceso-externo` con su rol vinculado `AWSServiceRoleForAccessAnalyzer` y la regla `github-oidc-esperado` (H-24) y código de las 22 Lambdas (H-04). Todo gratis; en `docs/registro-recursos.md` (filas `v2-04`) y `docs/comandos/mejora-04.sh`.
- Las correcciones elegidas pueden pedir cambios (políticas, configuración de Lambdas, retenciones): se detallan en la auditoría con su comando y se confirman uno a uno.

## 13. Decisiones del usuario

**D1. Dónde viven las fitness functions**
- **A.** `backend/tests/arquitectura/`, con el cambio del `Makefile` (sección 11), y `test_reglas_de_capas.py` se mueve ahí (con `mv` del hilo principal: Git lo verá como renombrado). Todo en un sitio, fácil de enseñar.
- **B.** Igual que A, pero `test_reglas_de_capas.py` se queda en `tests/unit/`. Menos cambios, dos sitios.
- **C.** `backend/tests/unit/arquitectura/`, sin tocar el `Makefile`: entra sola en `test-unit`, `test-backend` y el CI.
- **Recomendación: A.** Es lo aprobado en el plan general y la carpeta propia hace visible la idea en el portfolio; el coste es una línea del `Makefile`.

**D2. Qué fitness functions entran en la v2.1**
- **A.** Las de prioridad alta: FF-01b, 02, 06, 09b, 12, 14, 15, 16, 18 y 20 (diez).
- **B.** Alta y media: además FF-04, 05, 07, 11 y 17 (quince).
- **C.** Todas, también FF-08 y FF-21.
- **Recomendación: B.** Las de prioridad baja dependen de nombres de librerías o del frontend y dan más falsos positivos que protección. Se decide **después de la auditoría**, cuando se sepa cuáles dan rojo de verdad.
- **Tras la auditoría (17/12/2026, `docs/v2/04-auditoria.md`):** B **más FF-22 a FF-26** (veinte en total). FF-23 (CORS frente a openapi) y FF-24 (secretos) son de prioridad alta porque cubren los hallazgos H-01 y H-03; FF-23 y FF-26 salen hoy en rojo y se ponen en verde con las correcciones H-01 y H-09.

**D3. Coste real del mes (Cost Explorer)**
- **A.** Por la API (`aws ce ...`, unos 0,05 $ en total).
- **B.** Leerlo en la consola de Billing (solo lectura, gratis) y anotar el resultado.
- **C.** No mirarlo; basta con Budgets (6.12).
- **Recomendación: B.** Gratis y suficiente como evidencia de P11.

**D4. Recuento de campos sensibles en los logs**
- **A.** Logs Insights con `stats count(*)` (6.8), sin imprimir nada.
- **B.** `filter-log-events` con `--query` que solo devuelve los `eventId`: más tráfico y menos claro.
- **C.** No mirar los logs y fiarse de la revisión del código.
- **Recomendación: A.** Es la única evidencia directa de P12 que no muestra datos.

**D5. Recursos gratuitos de evidencia**
- **A.** Ninguno.
- **B.** Solo la carga de trabajo de Well-Architected Tool.
- **C.** Well-Architected Tool y el analizador de acceso externo de Access Analyzer.
- **Recomendación: C.** Los dos son gratis; el analizador es una comprobación continua de lo que hoy solo se mira una vez (buckets o roles abiertos fuera de la cuenta).

### 13.1 Decisiones tomadas (usuario, 17/12/2026)

| Decisión | Elegido | Diferencia con la recomendación | Estado |
|---|---|---|---|
| D1 | **A**: `backend/tests/arquitectura/`, `test_reglas_de_capas.py` movido | Ninguna | Hecho por el hilo principal (sección 11) |
| D2 | **B + FF-22 a FF-26** (20 fitness functions) | Ninguna | Para el `tester` (lista abajo) |
| D3 | **B**: el usuario lo lee en la consola de Billing | Ninguna | Pendiente del usuario |
| D4 | **A**: Logs Insights con `stats count(*)` | Ninguna | Hecho: 0 coincidencias (auditoría, 6.8) |
| D5 | **C**: Well-Architected Tool y analizador de Access Analyzer, cada uno con confirmación | Ninguna | **Access Analyzer hecho** (20/12/2026): analizador tipo `ACCOUNT` con la regla de archivo `github-oidc-esperado` para los dos roles de GitHub. **Well-Architected Tool APLAZADO** a un bloque posterior por decisión del usuario (20/12/2026): la herramienta no existe en eu-south-2 y la carga de trabajo se crearía en eu-west-3 |
| H-02 | **(a)**: documentar ahora; retirar `TAG#` en una mejora propia futura | Ninguna | Enmienda del ADR 0017 escrita |
| H-07 | **Fuera de la v2.1**: duplicación aceptada a propósito | **Sí**: el arquitecto recomendaba incluirlo | Aceptado; sin ADR 0036 |
| H-03 | Test en el CI (FF-24) | Ninguna | Para el `tester` |
| (ii), (iii) | Como se recomendó (auditoría, sección 6) | Ninguna | Ver listas abajo |

**Por qué H-07 sale del alcance** (decisión del usuario): cada contexto evoluciona y se despliega por separado, y las ayudas HTTP copiadas (`_json`, `_problema`, `_a_texto`, `_responder_con`, `usuario_del_token`, `_variable`) son pequeñas y estables. Unirlas en una pieza común acoplaría las 7 APIs a un mismo módulo y a un mismo despliegue: **mejor duplicar que una abstracción equivocada**. Se retomará si hay que cambiar el formato de respuesta de **todas** las APIs a la vez (entonces la copia sí cuesta). Consecuencias para el resto del plan: no hay ADR 0036 ni pieza `plataforma/http/`; H-09 **sí** saca `resumen_del_error` a `compartido/` (ver abajo), porque es una función pura de una regla de privacidad que debe ser la misma en todas partes, no una ayuda de formato.

#### Lo que entra en la v2.1 (grupo i)

| ID | Qué se hace | Quién | AWS (con confirmación) |
|---|---|---|---|
| H-01 | **Hecho (20/12/2026)**: AWS actualizado, E2E superada y el usuario ha creado un presupuesto desde la web. `if-none-match` en `AllowHeaders` de `infra/apigateway/cors.json`; FF-23; E2E en staging: **crear** un presupuesto desde la web | implementador, tester, hilo principal | `update-api --cors-configuration` |
| H-02 (a) | Enmienda del ADR 0017 (**hecha**); `docs/arquitectura.md:56` y una línea en "Pendiente": "retirar el índice `TAG#` (migración, proyector, regla, rol, cola y alarma) en una mejora propia" | arquitecto, documentador | no |
| H-03 | FF-24 | tester | no |
| H-04 | **Hecho (20/12/2026)**: 22/22 Lambdas redesplegadas, deriva 0. `scripts/comprobar-deriva.sh` (solo lectura: empaqueta los 9 zips, calcula el SHA-256 en base64 y lo compara con `CodeSha256` de las 22 Lambdas) y **un solo** redespliegue al final de todo el código de la v2.1, con el script antes y después | implementador, hilo principal | `update-function-code` (22 Lambdas) |
| H-05 | FF-03 (ya movida) descubre los traductores de `publicacion/` con `glob` en vez de la lista fija | tester | no |
| H-06 | `dia_de_la_invocacion` pasa de `recurrentes/entrada/ejecutor.py:74-104` a `recurrentes/dominio/calendario.py`, con tests sin mocks (los límites: fin de mes, 29-31 en meses cortos, cambio de hora) | tester, implementador | redespliegue |
| H-08 | Comentarios desfasados (`cupo_http.py:3-4`, `recurrentes_pendientes.py:3-4`, `recurrentes_pendientes_cero.py:3`); enmienda del ADR 0005 (**hecha**) | implementador, arquitecto | no |
| H-09 | `resumen_del_error` se mueve de `tickets/entrada/errores_en_logs.py` a `compartido/errores_en_logs.py` (es pura y sin AWS: cabe en `compartido/`, apartado "errores" de CLAUDE.md 5); los 7 `logger.exception` pasan a `logger.error(..., extra=resumen_del_error(e))` y tickets importa la pieza común; FF-26 | tester, implementador | redespliegue |
| H-10 | `log_event=False` explícito en los 7 `inject_lambda_context` de API; FF-18 ampliada | tester, implementador | redespliegue |
| H-13 | Job `harness` en `.github/workflows/ci.yml` que ejecuta `scripts/probar-hooks-agentes.sh`, con `permissions: {}` y acciones por SHA, y su caso en `test_ci_workflows.py` | tester (caso), implementador (job) | no |
| H-14 | **Hecho (20/12/2026)** por el hilo principal, con permiso del usuario: 32 casos nuevos; al cierre, 355/355 en local (0 omitidos) y 353/353 en el CI (2 omitidos: Vitest y ruff, sin el frontend ni ruff instalados). Casos que faltan en `scripts/probar-hooks-agentes.sh`: `calidad-tras-editar.sh`, `contexto-sesion.sh` y los `PROHIBIDOS` existentes (NAT, KMS, WAF, `.tfstate`, `.tfvars`). Si las rutas del `tester` no le dejan escribir en `scripts/`, lo decide el hilo principal | tester | no |
| H-15 | FF-22 | tester | no |
| H-16 | **Hecho (20/12/2026)**. `infra/apigateway/stage.json` (formato de la sección 10.1) y FF-25 | hilo principal (genera), implementador (guarda), tester | solo lectura |
| H-17 | Métrica `CupoAgotado` en `plataforma/cupo/entrada/cupo_http.py`, dimensión `tipo` (`lectura` o `escritura`), sin `sub` | tester, implementador | redespliegue |
| H-21 | **Resuelto sin cambio (20/12/2026)**: las tres APIs ya fijan `service` en el código (`Logger(service="informes-api")`, etc.). Comprobar si las 3 APIs sin `POWERTOOLS_SERVICE_NAME` fijan `service` en el código; si no, añadir la variable | hilo principal | ninguno |
| H-22 | **RETIRADO (20/12/2026), pasa a aceptado/CITADO**: el ADR 0016, punto 4, elige 4 días de retención en las colas de fallidos por privacidad y descarta 14 de forma explícita. Propuesta original: retención de las 12 colas de fallidos a 14 días | - | ninguno |
| H-23 | **Hecho (20/12/2026)**. Block Public Access de la cuenta, los 4 en `true` | hilo principal | `s3control put-public-access-block` |
| H-24 + D5 | **H-24 hecho (20/12/2026)**: analizador creado con la regla de archivo `github-oidc-esperado` para los dos roles de GitHub. **La carga de trabajo de Well-Architected Tool se aplaza** a un bloque posterior (decisión del usuario; no existe en eu-south-2, se haría en eu-west-3). Propuesta original: analizador de acceso externo tipo `ACCOUNT` con regla de archivo para las confianzas OIDC de GitHub, y carga de trabajo de Well-Architected Tool con la lente Serverless. Etiquetas: `Proyecto=finanzas-app`, `Etapa=v2-04`, `Contexto=plataforma`, `GestionadoPor=cli`. El analizador crea el rol vinculado `AWSServiceRoleForAccessAnalyzer`: también va al registro | hilo principal | 2 recursos, gratis |

#### Para el usuario (grupo ii)
H-19 y H-20 (`.claude/`), H-25 (bucket ajeno `tf-lab-…`), CLAUDE.md 3.4 (excepción "contadores de uso con TTL", H-11) y las contradicciones de la sección 16, `scripts/comprobar-deriva.sh` en la lista de `/cerrar-etapa` (H-04), D3 (coste del mes en Billing) y `gh run list --workflow ci.yml --limit 10` (**hecho**: 10 de 10 en verde, del 14/12 al 17/12/2026; auditoría, fila 6.14).

#### Aceptar y documentar (grupo iii)
H-07 (arriba), H-11 (contadores `cupo#`, `RECEIPTQUOTA#` e `IMPORTCUPO#` sin `schemaVersion`: excepción "contadores de uso con TTL" en `docs/modelo-datos.md` y en el ADR 0035), H-12 (`TXID#` en `docs/modelo-datos.md:25`), H-18 (`correlation_id` de importación, junto al riesgo de tickets en "Pendiente"), el trail de CloudTrail (H-24: el historial de 90 días es el control detective aceptado, sección 2.4) y `TEMA_AVISOS` (H-21): **aceptado como nombre inconsistente, sin cambio** (20/12/2026); ya no figura como pendiente ligado a H-21, que se resolvió sin cambio. H-22 se suma a este grupo como CITADO (ADR 0016, punto 4). Lo escribe el `documentador`.

#### Las 20 fitness functions y lo que se espera hoy

| FF | Resultado esperado al escribirla | Se pone en verde con |
|---|---|---|
| FF-01b, FF-02, FF-05, FF-06, FF-11, FF-14, FF-15, FF-16, FF-17, FF-20, FF-22 | **Verde** (el código ya cumple; lo demuestra el test del comprobador y la mutación) | - |
| FF-04 | Verde, con los `__main__.py` de migraciones y `plataforma/borrado/entrada/` como lugares permitidos (8.2) | - |
| FF-07 | Verde por construcción: el tope de tamaño y el umbral de C901 se fijan al valor medido (trinquete). Si alguna función supera el umbral elegido, el hilo principal enseña la lista al usuario antes de tocar `pyproject.toml`. **Estado (20/12/2026):** C90 sin activar; con umbral 10 marca 8 funciones (ADR 0035, Consecuencias) y queda pendiente de que el usuario lo apruebe; mientras, vigila el trinquete del test | cambio de `pyproject.toml` (hilo principal), pendiente del usuario |
| FF-09b | Verde, con la excepción del `PUT` de presupuestos con `If-None-Match` (ADR 0022) | - |
| FF-12 | **Posible rojo** si el comprobador ve el `tipoEntidad` de los contadores (`CupoDeFotos` en `tickets/infraestructura/item_ticket.py:28`) | `EXCEPCIONES` "contadores de uso con TTL (ADR 0035)" (H-11) |
| FF-24 | **Rojo** por `scripts/probar-hooks-agentes.sh:241, 243` (ejemplos ficticios) | `EXCEPCIONES` con ADR 0031 (sección 10) |
| **FF-18** (ampliada) | **Rojo**: 7 `inject_lambda_context` de API sin `log_event` | H-10 |
| **FF-23** | **Rojo**: falta `if-none-match` en `cors.json` | H-01 |
| **FF-25** | **Rojo**: `infra/apigateway/stage.json` no existe | H-16 |
| **FF-26** | **Rojo**: 7 `logger.exception` en `entrada/` | H-09 |

Fuera: FF-08 y FF-21 (prioridad baja). Ya cubiertas y sin cambios: FF-01 (ruff), FF-03 y FF-19 (movidas con `test_reglas_de_capas.py`; FF-03 se amplía con H-05), FF-09, FF-10 y FF-13.

## 14. Terminado cuando
- [x] Plan aprobado y D1 a D5 resueltas (17/12/2026, sección 13.1).
- [x] `docs/v2/04-auditoria.md` con los 12 principios valorados, **cada uno con al menos una evidencia comprobable**, hallazgos con severidad y riesgos aceptados citados aparte; el usuario ha elegido qué se arregla. *Evidencia:* informe del 17/12/2026 (25 hallazgos, 0 bloqueantes) con la elección del usuario en su sección 6 y el cierre en "Resultado de la v2.1" (20/12/2026): 9 cumplen y 3 parciales aceptados.
- [x] Fitness functions elegidas en verde dentro de `make test` y del CI (se ven en la salida de los dos), cada una con su test del comprobador. *Evidencia:* 20 FF en `backend/tests/arquitectura/` (152 tests), dentro de `make test` y del job `backend` del CI; FF-18, FF-23, FF-25 y FF-26 nacieron en rojo y pasaron a verde con las correcciones. **Matiz:** la sección 17 con una prueba de mutación anotada por FF (8.3) no se llegó a escribir; la mutación anotada es la de `comprobar-deriva.sh` (`docs/estado.md`).
- [x] Correcciones elegidas con sus tests; `make lint test contratos` en verde; `scripts/probar-hooks-agentes.sh` al 100 %. *Evidencia:* 4.478 tests en verde (frente a 4.274 al empezar); `probar-hooks-agentes.sh` 355/355 en local (0 omitidos) y 353/353 en el CI (2 omitidos: Vitest y ruff, sin el frontend ni ruff instalados) (H-14).
- [x] Recursos de AWS nuevos o cambiados (si los hay) en `docs/registro-recursos.md` y `docs/comandos/mejora-04.sh`, sin secretos ni ID de cuenta. *Evidencia:* filas `v2-04` del registro (CORS, Block Public Access de la cuenta, analizador con su rol vinculado y su regla, código de las 22 Lambdas); deriva 0 con `comprobar-deriva.sh`.
- [x] E2E de lo tocado (misma `Idempotency-Key` sin duplicar; `If-Match` antiguo → 412). *Evidencia:* 122/122 contra producción (20/12/2026), con cuentas de prueba recreadas y borradas; el usuario creó un presupuesto desde la web de producción (H-01).
- [x] ADR 0035 aceptado; un ADR o una enmienda por cada decisión cambiada. *Evidencia:* ADR 0035 aceptado (17/12/2026); enmiendas a los ADR 0001, 0005 y 0017. H-07 y H-22 no cambian ninguna decisión (H-22 cita el ADR 0016).
- [x] `revisor` final con `Veredicto: SIN BLOQUEANTES`. *Evidencia:* segunda pasada (20/12/2026).
- [x] `docs/estado.md`, `CHANGELOG.md` con `[2.1.0] (dd/mm/aaaa)` y el resumen para el portfolio. *Evidencia:* estado y CHANGELOG actualizados por el `documentador` (20/12/2026; `[2.1.0] (sin publicar)`, la fecha se pone al publicar la etiqueta). El resumen para el portfolio es `docs/v2/04-auditoria.md`; no se escribe `docs/buenas-practicas.md` (paso 8).
- [ ] El usuario hace los commits, el PR y la etiqueta **`v2.1.0`**; `cd-produccion` en verde. Borrador del PR: `docs/v2/04-actualizacion-v2.1-pr.md`.

**Por qué `v2.1.0` (semver *minor*):** se añaden comprobaciones y correcciones compatibles; la API sigue en `/v1` y no cambia de forma incompatible. Si alguna corrección rompiera el contrato, sería `v3.0.0` y habría que replantearlo. Si el bloque no toca el frontend, la `v2.1.0` publica en producción el mismo asset que la `v2.0.0` (build determinista): se comprueba con el SHA-256, como en la mejora 03. Las Lambdas siguen desplegándose a mano: la etiqueta marca el estado del repositorio, y el `CodeSha256` (6.4) demuestra qué hay desplegado.

## 15. Riesgos y fuera de alcance

**Riesgos:**
- **Falsa sensación de seguridad:** una fitness function estática se puede esquivar (`importlib.import_module("boto3")`, un prefijo de SK construido en tiempo de ejecución). Mitigación: el `revisor` sigue siendo la última barrera; el ADR 0035 lo dice.
- **Tests frágiles** si leen Markdown (FF-12 con `modelo-datos.md`): se lee solo la columna `tipoEntidad = X` con una expresión acotada; si el formato cambia, el test falla con un mensaje claro, no en silencio.
- **Hallazgos de más:** una auditoría completa puede dar muchos menores. El usuario elige; el resto pasa a "Pendiente".
- **El guardián** puede bloquear algún comando de la sección 6 (paréntesis, `$`): se usa `--cli-input-json` o se parte el comando.
- **Datos personales por error:** una consulta mal escrita podría imprimir un email o un log. Las consultas de la sección 6 están escritas para no hacerlo; cualquier cambio en ellas lo revisa el hilo principal antes de ejecutarlo.
- **`exigir-verde`** solo ve `tests/arquitectura` si el `Makefile` se cambia **antes** de que el implementador trabaje (sección 11).

**Fuera de alcance:** Terraform y la réplica (ADR 0028); pruebas de carga y de intrusión; ensayo real de restauración de PITR (se puede proponer como mejora futura: crea una tabla temporal y cuesta céntimos); GuardDuty, Security Hub, AWS Config e Inspector (de pago); WAF (prohibido sin preguntar); concurrencia reservada (la cuenta no lo permite); ajuste de memoria con Lambda Power Tuning; la interfaz.

## 16. Contradicciones encontradas entre CLAUDE.md y los documentos (para el usuario)
CLAUDE.md manda; estas son para que el usuario decida si lo edita (o se corrige el documento):
1. **CLAUDE.md 3.5, "Avisos y emails":** cita `ultimoAvisoMes`; lo real es `AVISOPRES#<categoria>#<YYYY-MM>` (ADR 0022). Ya está en "Pendiente".
2. **CLAUDE.md 3.4, "Todo ítem lleva `schemaVersion`"** (y `docs/modelo-datos.md`, línea 6): `RECEIPTQUOTA#` e `IMPORTCUPO#` no lo llevan (etapa 8 Arch R3). FF-12 lo hará visible.
3. **CLAUDE.md 3.4, "`PUT`/`DELETE` exigen `If-Match`":** el `PUT` de presupuestos admite `If-None-Match: *` para crear (ADR 0022). Variante documentada que CLAUDE.md no menciona.
4. **CLAUDE.md 3.2 y sección 5:** no recogen `backend/plataforma/` ni la excepción de `publicacion/` (ADR 0015); la lista de `compartido/` cita "errores" e "idempotencia", que no existen como módulos, y le faltan `identidad`, `mes`, `etag`, `enteros`, `cupo`, `texto`, `sin_cache`, `hora_peninsular`, `peticion_http`, `problemas` y `eventos`. En parte ya en "Pendiente".
5. **`docs/modelo-datos.md`, "Cupo diario de la API":** dice "las tres APIs"; hoy son siete las que instalan el cupo.
6. **`docs/arquitectura.md`, tabla de Lambdas:** 20 filas; faltan `finanzas-pre-registro` y `finanzas-tras-confirmar` (solo se citan en la fila "Identidad"). Hay 22 roles de Lambda.
7. **ADR 0001, línea 29:** dice que los imports entre contextos solo los vigila el hook y cita `revisor-arquitectura`; desde la etapa 2 hay test (`test_reglas_de_capas.py:28`) y desde la mejora 01 el revisor es uno solo (ADR 0031). Lo corrige el ADR 0035 con una nota.
