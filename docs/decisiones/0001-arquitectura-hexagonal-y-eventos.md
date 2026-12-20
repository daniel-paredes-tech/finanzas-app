# 0001 — Arquitectura hexagonal por contexto y comunicación por eventos

- **Estado:** aceptada
- **Fecha:** 2026-12-01

## Contexto
La app tiene varias áreas de negocio que cambian a ritmos distintos: transacciones, plantillas, informes, presupuestos, recurrentes, tickets, importación y resumen con IA. Va a vivir en Lambdas, DynamoDB y EventBridge, pero el proyecto también es un ejercicio de aprendizaje: debe poder cambiar de base de datos o de proveedor de IA sin reescribir las reglas de negocio, y cada pieza debe poder probarse sola. Al mismo tiempo, varias áreas necesitan reaccionar a lo que pasa en otras (el resumen mensual cuando cambia una transacción, las alertas cuando cambia el resumen).

## Decisión
1. **Contextos delimitados.** El backend se divide en contextos (`backend/contextos/<contexto>/`). Cada uno es dueño de sus ítems en DynamoDB (`docs/modelo-datos.md`) y nadie más los lee ni los escribe. Hay dos casos que esta regla todavía no resuelve:
   - **Transacciones creadas por otros contextos** (recurrentes, importacion, plantillas, tickets): resuelto en el **ADR 0005** (2026-12-06): solo transacciones escribe `TX#`; los demás contextos la piden desde el frontend o con el evento `TransaccionSolicitada`.
   - **`publicador-eventos` (plataforma)** recibe las imágenes del stream de `TX#` y `SUMMARY#`: resuelto en el **ADR 0015** (2026-12-06). El publicador vive en `backend/plataforma/`, fuera de los contextos, y no interpreta el formato de ningún ítem: se lo pide al **traductor público** del contexto dueño (`contextos/<x>/publicacion/`), que aplica sus propios upcasters. Es la única excepción a "los contextos no se importan": solo `plataforma/` y `migraciones/` pueden importar `contextos.<x>.publicacion`, y un test lo comprueba.
   - **Migraciones** (`backend/migraciones/`): pueden escribir ítems de cualquier contexto, porque son la herramienta para cambiar datos en bloque (ADR 0006). Usan el código del contexto dueño (cualquier capa salvo sus handlers: dominio, casos de uso, adaptadores, `publicacion/` y la validación de su borde) para no duplicar reglas.
2. **Arquitectura hexagonal (puertos y adaptadores) dentro de cada contexto:**
   - `dominio/`: entidades y reglas puras. Sin AWS. Se prueban sin mocks.
   - `aplicacion/`: un caso de uso por archivo. Dependen de **puertos** (`typing.Protocol`), no de implementaciones. Sin AWS.
   - `infraestructura/`: adaptadores que implementan los puertos (DynamoDB, Bedrock, EventBridge).
   - `entrada/`: un handler por Lambda. Solo traduce la entrada a una llamada al caso de uso y construye e inyecta los adaptadores.
3. **Los contextos solo se comunican con eventos de dominio** en el bus propio `finanzas-eventos`. No hay llamadas directas (ni de código ni HTTP) entre contextos. Los contratos de eventos son JSON Schema versionados en `contratos/eventos/`. Cada evento lleva `detail.version` y los consumidores aceptan la versión actual y la anterior (CLAUDE.md 3.4).
4. **Outbox mediante DynamoDB Streams.** Los casos de uso solo escriben en su tabla. La Lambda `publicador-eventos` lee el stream y publica los eventos, así que nunca hay un "guardé pero no publiqué".
5. **Una Lambda = un contexto y un tipo de disparador** (HTTP, evento de EventBridge, Streams, S3 o programado).

El hook `calidad-tras-editar.sh` vigila **parte** de las reglas 2 y 3, y solo en los archivos que edita Claude: rechaza los imports absolutos de `boto3`, `botocore` o Powertools en `dominio/` y `aplicacion/`, y los imports absolutos entre contextos. **No** detecta imports relativos ni dependencias transitivas (p. ej. `dominio/` → `compartido` → Powertools), ni accesos a ítems de otro contexto en DynamoDB, ni llamadas HTTP entre contextos.

Desde la etapa 1, `make lint` aplica a **todo** el código (no solo a lo que edita Claude) dos reglas de `ruff` (`backend/pyproject.toml`):
- **TID251 (`banned-api`)**: `boto3`, `botocore`, Powertools y `mypy_boto3_dynamodb` están prohibidos salvo en `infraestructura/`, `entrada/`, `tests/` y, dentro de `migraciones/`, solo en la entrada (`__main__.py`), las migraciones (`NNNN_*.py`) y el adaptador del registro. El motor de migraciones (caso de uso, puerto y modelo) queda sin AWS, como un contexto. Así `dominio/`, `aplicacion/` y también `compartido/` quedan sin AWS, lo que cierra la dependencia transitiva `dominio/` → `compartido` → AWS.
- **TID252**: sin imports relativos, para que todo import sea absoluto y las reglas no se puedan esquivar.

Siguen sin cubrirse automáticamente los imports entre contextos (solo el hook, en lo que edita Claude), los accesos a ítems de otro contexto y las llamadas HTTP entre contextos: eso lo cubre la revisión (subagente `revisor-arquitectura`). Cada servicio de AWS nuevo trae su paquete de tipos (`mypy_boto3_<servicio>`), que hay que añadir a `banned-api`.

## Alternativas descartadas
- **Una Lambda monolítica con un router** ("lambdalith"): menos piezas y menos arranques en frío, pero un único rol IAM con todos los permisos (contra el mínimo privilegio), despliegues que lo tocan todo y responsabilidades mezcladas.
- **Llamadas directas entre contextos** (importar el repositorio de otro contexto o invocar su Lambda): más simple al principio, pero acopla los contextos. Un cambio en el modelo de transacciones rompería informes, y un fallo en uno se propagaría de forma síncrona.
- **Publicar el evento desde el caso de uso** (escribir en DynamoDB y luego llamar a EventBridge): si falla la segunda llamada, queda un dato guardado sin su evento. Habría que añadir reintentos o transacciones distribuidas. El stream lo resuelve de forma nativa.
- **Capas clásicas sin puertos** (casos de uso que usan `boto3` directamente): menos archivos, pero los tests necesitarían mocks de AWS para todo y cambiar de proveedor obligaría a tocar la lógica de negocio.

## Consecuencias
- Más archivos y más piezas en AWS (una Lambda, un rol y un grupo de logs por responsabilidad). Es el coste de poder explicar y cambiar cada una por separado.
- **Consistencia eventual** entre contextos: el resumen mensual se actualiza unos instantes después de registrar un gasto. Por eso las proyecciones se **recalculan** (no se incrementan) y los consumidores son idempotentes (CLAUDE.md, 3.5).
- Los eventos llegan "al menos una vez" y pueden llegar desordenados: cada consumidor debe tolerarlo.
- El dominio y los casos de uso se prueban rápido y sin AWS (`make test-unit`); los adaptadores, con moto (`tests/integracion/`).
- Cambiar DynamoDB o Bedrock por otra tecnología = escribir un adaptador nuevo que implemente el mismo puerto.

## Enmienda (mejora 04, 17/12/2026): reglas comprobadas de forma automática
Estado: **aceptada** (17/12/2026), con el **ADR 0035** (decisión 9), que manda. El párrafo "Siguen sin cubrirse automáticamente los imports entre contextos..." queda superado:

- Los imports entre contextos los comprueba un test desde la etapa 2 (hoy `backend/tests/arquitectura/test_reglas_de_capas.py`), en `make test` y en el CI, no solo el hook.
- La dirección de las dependencias, la configuración por entorno, un caso de uso por archivo, la paridad con el contrato y la línea de `banned-api` de cada servicio nuevo los comprueban las fitness functions del ADR 0035.
- Sigue sin comprobación automática la propiedad de ítems por prefijo de SK y las llamadas HTTP entre contextos: las vigilan los tests de integración de cada repositorio y el `revisor` (el `revisor-arquitectura` de este ADR es hoy el `revisor` único, ADR 0031).
- **Alternativas descartadas y consecuencias:** las del ADR 0035.
