# 0035: Fitness functions de arquitectura en CI

- **Estado:** Aceptado (17/12/2026)
- **Fecha:** 17/12/2026
- **Decidida por:** el usuario (decisiones D1 = A y D2 = B + FF-22 a FF-26 del plan, 17/12/2026). Diseño del `arquitecto`. Plan: `docs/v2/04-actualizacion-v2.1.md`, secciones 8, 10 y 13.1; auditoría: `docs/v2/04-auditoria.md`.
- **Modifica:** ADR 0001 (enmienda: qué reglas se comprueban de forma automática; punto 9)

## Contexto
Las reglas de diseño de CLAUDE.md (secciones 3 y 4) se vigilaban en cuatro sitios distintos:
- **ruff** (`backend/pyproject.toml`): TID251 prohíbe AWS en `dominio/`, `aplicacion/` y `compartido/`, y TID252 los imports relativos, en todo el código y en el CI.
- **Tests sueltos** que ya eran fitness functions sin llamarse así: `test_reglas_de_capas.py` (contextos que no se importan, la puerta `publicacion/`, el cupo solo desde `entrada/`, `compartido/` sin dependencias, `sin_cache` en todas las APIs), `backend/tests/contratos/test_openapi.py` (`Idempotency-Key` en los `POST`, `If-Match`, 412 y 428 en `PUT` y `DELETE`), `test_eventos.py` (versión de los eventos de transacciones), `test_migraciones_del_repositorio.py` (migraciones contiguas) y `test_ci_politicas_github.py` (comodines en los roles de GitHub).
- **El hook de calidad** (`.claude/hooks/calidad-tras-editar.sh`), que solo mira lo que edita Claude.
- **El `revisor`**, que lee el diff de cada tarea.

Quedaban reglas que solo vigilaba una persona o un agente, y algunas ya fallaron sin que nada avisara: la confianza del Scheduler con el ARN de la programación y no del grupo (etapa 9, días de recurrentes perdidos), un servicio de AWS nuevo sin su línea en `banned-api` (pendiente desde la etapa 2), los roles de Lambda que hay que añadir a mano al corte de Budgets (ADR 0019) o el `"Resource": "*"` justificado solo por una convención de nombres en el `Sid`. La auditoría de la mejora 04 encontró además dos fallos reales que una regla automática habría evitado: el CORS sin `if-none-match` (H-01: no se puede crear un presupuesto desde la web) y siete `logger.exception` que pueden llevar a los logs datos de las excepciones de botocore (H-09). Y el ADR 0001 (línea 29) quedó desactualizado: dice que los imports entre contextos solo los vigila el hook y menciona un revisor que ya no existe.

El usuario quiere demostrar con pruebas que la arquitectura se mantiene (mejora 04), y una regla que se comprueba sola en cada push es mejor prueba que una revisión puntual.

## Decisión
1. **Las reglas de arquitectura que se pueden comprobar sin AWS se escriben como tests** (*fitness functions*) que leen el código con `ast`, los contratos (`contratos/`) y los JSON de `infra/`. Sin AWS, sin moto y sin red: tardan milisegundos.
2. **Viven en `backend/tests/arquitectura/`** (D1 = A), con un módulo de ayudas `analisis.py`, y se ejecutan en `make test` (`test-backend` y `test-unit`): por tanto en el job `backend` del CI y en el hook `exigir-verde` del implementador. `test_reglas_de_capas.py` se movió ahí desde `tests/unit/` (17/12/2026).
3. **No se duplica lo que ya está cubierto:** las reglas de ruff siguen en ruff; los tests de contrato de `openapi.yaml` siguen en `tests/contratos/`. Solo se generalizan las que cubrían una parte (por ejemplo, la versión de **todos** los esquemas de eventos).
4. **Cada fitness function tiene un test de su comprobador** con un ejemplo malo sintético, para demostrar que puede fallar, y una prueba de mutación del hilo principal al crearla (estropear el código, ver el rojo, restaurar), anotada en el plan. Los ejemplos que parecen secretos se construyen en tiempo de ejecución, nunca literales (si no, FF-24 se detectaría a sí misma).
5. **Excepciones explícitas y con motivo:** cuando una regla admite casos aceptados, el test los declara en un diccionario `EXCEPCIONES` con la ruta y un motivo que cita un ADR o una línea de "Pendiente" de `docs/estado.md`. Otro test comprueba que cada excepción cita su fuente y que su archivo sigue existiendo.
6. **Catálogo de la `v2.1.0`** (20 fitness functions nuevas; detalle en el plan, sección 8.2, y resultado esperado en la 13.1):

   | ID | Regla |
   |---|---|
   | FF-01b | Cada extra de `boto3-stubs[...]` tiene su `mypy_boto3_<servicio>` en `banned-api` |
   | FF-02 | Dirección de las dependencias hexagonales dentro de cada contexto y de `plataforma/*` |
   | FF-04 | `os.environ` y `os.getenv` solo en `entrada/` (y los `__main__.py` de migraciones) |
   | FF-05 | Ningún valor de infraestructura (ARN, región, ID de cuenta, nombres de tabla, bus o bucket) en constantes del código |
   | FF-06 | Un caso de uso por archivo en `aplicacion/`, con el nombre del archivo |
   | FF-07 | Tamaño de `entrada/` con tope de 300 líneas (su comprobador tiene test propio) y complejidad (C901) con trinquete en el test mientras C90 no esté activado en ruff |
   | FF-09b | Paridad entre `openapi.yaml` y los handlers, con idempotencia en cada `POST` e `If-Match` en cada `PUT` y `DELETE` |
   | FF-11 | Versión, `detail-type` y `detail` cerrado en todos los esquemas de eventos |
   | FF-12 | `schemaVersion` junto a todo `tipoEntidad` escrito y, en las dos direcciones, cada `tipoEntidad` documentado en `docs/modelo-datos.md` tiene su cadena de upcasters y cada cadena tiene su `tipoEntidad` documentado. Única excepción: la escritura del contador `CupoDeFotos` (punto 7) |
   | FF-14 | Políticas IAM de `infra/` sin comodines injustificados |
   | FF-15 | Confianzas correctas (Lambda solo `lambda.amazonaws.com`; Scheduler con el ARN del grupo y la cuenta) |
   | FF-16 | Todos los roles de Lambda en el corte de Budgets |
   | FF-17 | Prefijos de idempotencia únicos y alineados con su `LeadingKeys` |
   | FF-18 | Powertools con `log_event=False` explícito y `capture_response=False` |
   | FF-20 | Cupo instalado en todas las APIs |
   | FF-22 | CSP de CloudFront sin relajar y HSTS presente |
   | FF-23 | Cabeceras y métodos de `openapi.yaml` presentes en el CORS de `infra/apigateway/cors.json` |
   | FF-24 | Sin secretos en `docs/`, `infra/`, `scripts/`, `backend/tests/`, `.github/`, `frontend/` ni en los archivos de la raíz, solo en archivos que Git no ignora, con los patrones de `sin-secretos.sh` (una sola fuente) |
   | FF-25 | `infra/apigateway/stage.json`: throttling 1/5 por defecto y 5/10 en cada `GET` del contrato, sin métricas detalladas, logs de acceso sin IP ni `sub` |
   | FF-26 | En `entrada/`, ninguna llamada `.exception(...)` sobre cualquier logger ni ningún `exc_info` verdadero (se registra el resumen del error) |

   Siguen como estaban, ya cubiertas: FF-01 (ruff TID251), FF-03 y FF-19 (`test_reglas_de_capas.py`; FF-03 descubre ahora los traductores con `glob`, H-05), FF-09, FF-10 (`test_openapi.py`) y FF-13 (migraciones). Quedan fuera, por dar más falsos positivos que protección: FF-08 (un disparador por handler) y FF-21 (frontend sin claves de DynamoDB).
7. **Excepciones aceptadas al nacer:**
   - **Contadores de uso con TTL** (`cupo#<sub>#<día>` de `plataforma/cupo`, `RECEIPTQUOTA#` de tickets e `IMPORTCUPO#` de importación): no llevan `schemaVersion` porque nadie los lee como entidad (solo la condición de la escritura) y caducan solos. Si FF-12 los detecta, se declaran en `EXCEPCIONES` citando este ADR (auditoría H-11, aceptado el 17/12/2026; antes, etapa 8 Arch R3).
   - El `PUT` de presupuestos con `If-None-Match: *` en FF-09b (ADR 0022).
   - `scripts/probar-hooks-agentes.sh` en FF-24: sus ejemplos de secretos son ficticios y son la prueba de `sin-secretos.sh` (ADR 0031).
8. **Lo que no se puede comprobar sin AWS** (retención de logs, throttling **desplegado**, PITR, deriva frente al registro o al código) **no es una fitness function**: se comprueba con los comandos de solo lectura del plan (sección 6), que se repiten en cada auditoría, y con `scripts/comprobar-deriva.sh` (H-04): solo lectura, empaqueta los 9 zips, calcula el SHA-256 de cada uno en base64 y lo compara con el `CodeSha256` de las 22 Lambdas desplegadas. Los tests no tienen credenciales (ADR 0031, punto 8) y así debe seguir. FF-25 comprueba el **archivo** `stage.json`; que lo desplegado sea igual a él lo dice 6.5.
9. **Enmienda al ADR 0001:** el párrafo "Siguen sin cubrirse automáticamente los imports entre contextos..." (línea 29) queda superado. Los imports entre contextos los comprueba un test desde la etapa 2 (hoy `backend/tests/arquitectura/test_reglas_de_capas.py`), y la dirección de las dependencias, la configuración por entorno, un caso de uso por archivo y la paridad con el contrato, este ADR. El revisor citado (`revisor-arquitectura`) es hoy el `revisor` único (ADR 0031). Lo que sigue sin comprobación automática es la propiedad de ítems por prefijo de SK y las llamadas HTTP entre contextos: las vigilan los tests de integración de cada repositorio y el `revisor`. La línea de `banned-api` para cada servicio nuevo ya no depende de la memoria: la exige FF-01b.

## Alternativas descartadas
- **Una librería de reglas de arquitectura** (por ejemplo `import-linter` o `pytestarch`): da contratos de capas declarativos, pero añade una dependencia (con su bloqueo y sus hashes en `pylock.toml` y `pylock.linux.toml`, ADR 0010 y 0032) para algo que `ast` resuelve en pocas líneas, y no cubre las reglas sobre `infra/` y `contratos/`, que son la mitad del catálogo.
- **Ampliar solo el hook de calidad:** solo ve lo que edita Claude, no lo que edita el usuario ni lo que llega por un PR, y no corre en el CI.
- **Dejarlo todo en manos del `revisor`:** es la última barrera y encuentra lo que los tests no ven (mejoras 01 a 03), pero revisa diffs, no el repositorio entero, y no se ejecuta en cada push.
- **Comprobar la configuración desplegada desde los tests** (con credenciales de solo lectura): rompería el aislamiento de credenciales de los tests (ADR 0031, punto 8) y el CI no tiene acceso a la cuenta (ADR 0032: OIDC solo en los CD de la web).
- **AWS Config con reglas gestionadas** para la parte desplegada: de pago por evaluación; fuera del plan gratuito.
- **Catálogo completo (D2 = C, con FF-08 y FF-21):** depende de nombres de clases de Powertools y del frontend; más falsos positivos que protección.

## Consecuencias
- Una regla de CLAUDE.md que se rompe hace fallar `make test` y el CI, también cuando el cambio lo hace el usuario a mano. El mensaje del test dice qué regla y qué archivo.
- **Cuatro nacen en rojo** y se ponen en verde con las correcciones de la v2.1: FF-18 (H-10), FF-23 (H-01), FF-25 (H-16) y FF-26 (H-09). Es la prueba de que las reglas protegen algo real.
- **Las fitness functions estáticas se pueden esquivar** (un import dinámico, un prefijo construido en tiempo de ejecución): no sustituyen al `revisor`, lo complementan.
- Añadir un rol de Lambda, una API, una ruta `GET`, una cabecera del contrato o un servicio de AWS nuevo obliga a tocar también la lista correspondiente (corte de Budgets, `banned-api`, prefijo de idempotencia, `stage.json`, `cors.json`): es lo buscado, porque hasta ahora se dependía de la memoria.
- Las excepciones quedan a la vista en el código, con su ADR. Una excepción sin motivo o huérfana hace fallar el test.
- Los tests que leen Markdown (`docs/modelo-datos.md`) o el propio hook (`sin-secretos.sh`) dependen de su formato: se leen con una expresión acotada y fallan con un mensaje claro si el formato cambia, nunca en verde en silencio.
- **C90 no está activado en ruff** (20/12/2026). Queda pendiente de que el usuario lo apruebe, porque con el umbral 10 C901 marca 8 funciones: las `crear_app` de informes (12), plantillas (14), presupuestos (13), recurrentes (14), tickets (12) y transacciones (15), `Ticket.__post_init__` (11) y `leer_solicitud` (11). Activarlo exige subir el umbral, declarar esas excepciones o refactorizarlas, y el cambio de `backend/pyproject.toml` lo hace el hilo principal. Mientras tanto, la complejidad la vigila el trinquete de FF-07 en el test: ninguna función puede empeorar respecto al valor medido.
- Coste: ninguno en AWS; unos segundos más en el CI.
- **Nota (26/12/2026, ADR 0040):** FF-14, FF-17 y FF-27 leen las plantillas de Terraform; FF-15, FF-16, FF-22, FF-23 y FF-25 están en `infra/terraform/tests/`.
