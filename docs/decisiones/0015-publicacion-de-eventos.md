# 0015: Publicación de eventos de dominio (outbox por Streams)

- **Estado:** aceptada
- **Fecha:** 2026-12-06
- **Decidida por:** Claude, con la aprobación del usuario ("empecemos", plan de la etapa 5)

## Contexto
El ADR 0001 decidió el patrón outbox: los casos de uso solo escriben en `finanzas-datos` y la Lambda `finanzas-publicador-eventos` lee el stream (`NEW_AND_OLD_IMAGES`) y publica los eventos en el bus `finanzas-eventos`. Antes de escribirla quedaban cuatro preguntas abiertas (`docs/estado.md`, "Antes de la etapa 5"):

1. **Quién entiende el formato del ítem.** El publicador recibe ítems `TX#` (de transacciones) y `SUMMARY#` (de informes) tal como están guardados, en cualquier `schemaVersion`. Para convertirlos en eventos necesita sus upcasters. Pero la cadena de upcasters de cada entidad es de su contexto dueño (ADR 0006), y los contextos no se importan entre sí (ADR 0001).
2. **De dónde sale el `correlationId`.** El publicador solo ve el ítem: no sabe qué petición HTTP lo escribió.
3. **Qué `idEvento` lleva cada evento**, para que los consumidores puedan reconocer un evento repetido.
4. **Cómo se configura el mapeo de Streams**: qué registros le llegan, cuántas veces se reintenta y qué pasa con los que fallan siempre.

## Decisión

### 1. Un solo publicador y un traductor público por contexto dueño
- El publicador vive en `backend/plataforma/publicador/` (con `aplicacion/`, `infraestructura/` y `entrada/`), fuera de `contextos/`: no es un contexto de negocio, sino la pieza técnica del outbox.
- Cada contexto que produce eventos desde sus ítems expone un **traductor público** en `contextos/<contexto>/publicacion/`. Es una función pura (sin E/S ni AWS) que recibe la imagen del ítem ya deserializada (`dict`) y el tipo de cambio (`INSERT`, `MODIFY`, `REMOVE`), aplica **su propia** cadena de upcasters y devuelve los datos del evento, o ninguno.
  - Transacciones: `TX#` → `TransaccionRegistrada`, `TransaccionModificada` (con `antes` y `despues`), `TransaccionEliminada`.
  - Informes: `SUMMARY#` → `ResumenMensualRecalculado` (solo `INSERT` y `MODIFY`).
- Lo que intercambian (`EventoTraducido`, `TipoDeCambio` y el protocolo `Traductor`) está en `compartido/eventos.py`: es técnico, y así ningún contexto importa nada de `plataforma/`.
- El publicador elige el traductor por el `tipoEntidad` de la imagen, añade la envoltura común (`version`, `idEvento`, `ocurridoEn`, `correlationId`, `usuarioId`) y llama a `PutEvents`.
- **Solo `plataforma/` y `migraciones/` pueden importar `contextos.<x>.publicacion`.** Un test recorre los imports de todo el backend y falla si otro módulo lo hace. El paquete `publicacion/` es la única puerta de un contexto hacia fuera, y no expone ni el repositorio ni el dominio.
- Así el formato del ítem y sus upcasters siguen siendo cosa del contexto dueño. Si transacciones sube a `schemaVersion` 2, cambia su traductor, y el publicador no se entera.

### 2. `correlationId` guardado en el ítem
- Transacciones guarda en cada `Put` (alta, edición y movimiento) el atributo **opcional** `correlationId`, que es el `correlation_id` del `Logger` (el `requestId` de API Gateway).
  - Es opcional, como `origenId`, así que no sube `schemaVersion`: un ítem anterior sin él es válido.
  - Llega al repositorio como una función `Callable[[], str | None]` que se inyecta en `entrada/` (`logger.get_correlation_id`). El dominio y los casos de uso no cambian: es un dato técnico del adaptador.
- El publicador usa el `correlationId` de la imagen. Si falta (ítems anteriores a esta etapa o escritos por una migración), usa el `eventID` del registro del stream.
- **Limitación aceptada:** un `REMOVE` no escribe nada, así que su `OldImage` trae el `correlationId` de la **última escritura**, no el de la petición de borrado. El log de la API del `DELETE` sigue teniendo el suyo, y el `idEvento` permite cruzarlos.

### 3. `idEvento` = `eventID` del registro del stream
- Cada registro del stream tiene un `eventID` único que **no cambia entre reintentos** del mapeo. Si el publicador publica el mismo registro dos veces (un reintento tras un fallo parcial), los dos eventos llevan el mismo `idEvento`, y un consumidor que deduplique por él lo reconoce.
- `ocurridoEn`: el `actualizadoEn` de la imagen nueva en `INSERT` y `MODIFY`; en `REMOVE`, el `ApproximateCreationDateTime` del registro (ISO 8601 en UTC).
- `usuarioId`: el `sub` de la PK (`USER#<sub>`).
- `source = finanzas.<contexto dueño>` y `detail-type` = nombre del evento. El esquema de cada `detail` vive en `contratos/eventos/<Evento>.v<N>.json`.

### 4. Mapeo de Streams y fallos
- **Criterios de filtro** (`FilterCriteria`): dos patrones que AWS combina con OR, uno sobre `dynamodb.NewImage.tipoEntidad.S` y otro sobre `dynamodb.OldImage.tipoEntidad.S` (un `REMOVE` no trae `NewImage`), con los valores `Transaccion` y `ResumenMensual`. Los demás ítems (`TAG#`, `INFTX#`, `TEMPLATE#`, `SISTEMA`...) **no invocan** la Lambda, y no cuestan nada.
- `StartingPosition = LATEST`. Lo anterior a esta etapa se rellena con una migración (ADR 0017), no leyendo el stream desde el principio (solo guarda 24 h).
- `BatchSize` 100 con `MaximumBatchingWindowInSeconds` 1 y `ParallelizationFactor` 1: el orden por clave del stream se conserva dentro de cada shard.
- `FunctionResponseTypes = ReportBatchItemFailures`: el publicador devuelve el **primer** registro que no pudo publicar, y Lambda reintenta desde él. `PutEvents` admite 10 entradas por llamada y puede fallar en parte (`FailedEntryCount`): las entradas fallidas se convierten en `batchItemFailures`.
- `MaximumRetryAttempts` 3, `MaximumRecordAgeInSeconds` 3600 y `BisectBatchOnFunctionError`: un registro que falla siempre (p. ej. un ítem corrupto o con un `schemaVersion` futuro) no bloquea el shard para siempre.
- **Destino de fallos:** la cola SQS `finanzas-publicador-fallidos` (cifrado SSE-SQS, gratis). En Streams, el mensaje **solo lleva metadatos** (shard y rango de números de secuencia), no los datos. Cuando llega uno, los registros ya no se pueden recuperar del stream pasadas 24 h. La recuperación no es reprocesar el mensaje, sino reconstruir las proyecciones: volver a ejecutar el relleno de informes (ADR 0017) recupera las altas y ediciones perdidas, pero **no recupera** lo que se perdió de un **borrado** (una `TransaccionEliminada`, o el `REMOVE` de un cambio de fecha: la copia sigue viva y el resumen cuenta un movimiento que ya no existe) ni de una edición que **quitaba una etiqueta** (la entrada `TAG#` sigue viva), porque solo recorre los `TX#` que existen. Para eso hará falta una **reconciliación** (`docs/estado.md`): lápida en cada copia y cada entrada `TAG#` sin `TX#` que la respalde, y recálculo del mes. Revisión de arquitectura de la etapa 5, B1.
- **Sin el `BatchProcessor` de Powertools:** trata cada registro por separado, y aquí hace falta agrupar `PutEvents` de 10 en 10 y **parar en el primer fallo** (lo anterior queda publicado; lo siguiente, Lambda lo reenvía). Si un registro no trae ni su `SequenceNumber`, no se puede señalar: el handler falla el lote entero y el *bisect* lo aísla.
- **Empaquetado:** `scripts/empaquetar-lambda.sh plataforma` mete `compartido/`, `plataforma/` y cada contexto con `publicacion/` (sin su `entrada/`).
- Un registro con un `tipoEntidad` sin traductor (no debería pasar el filtro) se registra en el log por su `tipoEntidad` y se ignora, sin fallar: no hay nada que reintentar.
- **Privacidad:** el publicador nunca registra `NewImage`, `OldImage` ni el `detail` de los eventos. Solo tipos, contadores e `idEvento` (docs/producto.md, "Privacidad").
- `MetricsConfig` con `EventCount` en el mapeo: permite ver en CloudWatch cuántos registros se filtran, que es el criterio de "terminado" de la etapa 5.

## Alternativas descartadas
- **Un publicador por contexto** (cada contexto lee el stream y traduce sus ítems): elimina la excepción de importación, pero DynamoDB Streams recomienda como mucho **dos lectores por shard**. Con recurrentes e importación (etapas 6 y 7) habría cuatro, con *throttling* de lectura.
- **El publicador emite el ítem en bruto con su `schemaVersion`** y cada consumidor lo convierte: lleva el formato de `TX#` a todos los consumidores, que es justo el acoplamiento que los contratos de eventos deben evitar.
- **Copiar los upcasters de transacciones en el publicador:** dos copias de la misma cadena que se separarían al primer cambio, sin un test natural que las compare.
- **Publicar desde el caso de uso:** descartado en el ADR 0001 ("guardé pero no publiqué").
- **Un `correlationId` nuevo en cada evento:** no relaciona el evento con la petición que lo provocó, que es para lo que existe.
- **Escribir el `correlationId` antes de borrar** (un `UpdateItem` y luego el `Delete`): dos escrituras y un `MODIFY` que se publicaría como una `TransaccionModificada` falsa.
- **`idEvento` como UUID nuevo en cada publicación:** un reintento produciría dos eventos distintos para el mismo cambio, y ningún consumidor podría deduplicar.
- **Reintentos infinitos** (la configuración por defecto, hasta que el registro caduca): un ítem corrupto bloquearía todo su shard durante 24 h.
- **`StartingPosition = TRIM_HORIZON`:** solo recupera las últimas 24 h, así que no sirve como relleno, y repetiría eventos ya procesados al recrear el mapeo.

## Consecuencias
- Una excepción explícita y vigilada por un test a "los contextos no se importan": `plataforma/` y `migraciones/` leen `contextos.<x>.publicacion` (ADR 0001 actualizado). CLAUDE.md sección 5 debería incluir `backend/plataforma/` (lo edita el usuario).
- Cada contexto que produzca eventos desde sus ítems (recurrentes y su `TransaccionSolicitada`, etapas 6 y 7) tendrá que escribir su traductor y añadir su `tipoEntidad` al filtro.
- Los tests de contrato validan la salida de cada traductor contra su esquema JSON.
- `make lint` necesitará `plataforma/` en las reglas TID251 (sin AWS en `aplicacion/`) y `mypy_boto3_events` en `banned-api`.
- El rol del publicador necesita `dynamodb:DescribeStream`, `GetRecords`, `GetShardIterator` y `ListStreams` sobre el ARN del stream, `events:PutEvents` sobre el bus y `sqs:SendMessage` sobre su cola de fallidos. No lee ni escribe la tabla.
