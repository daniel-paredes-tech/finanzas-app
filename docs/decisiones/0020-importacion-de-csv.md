# 0020: Importación de extractos en CSV

- **Estado:** aceptada
- **Fecha:** 2026-12-07
- **Decidida por:** Claude, con la aprobación del usuario (decisiones D3 a D5 del plan de la etapa 6 y E1 a E10 del bloque D; en E9, el usuario pidió no pasar de 10 alarmas)

## Contexto
`docs/producto.md` pide importar los extractos del banco para tener historia desde el primer día, sin duplicar nada al reimportar y avisando (sin bloquear) de las filas que coinciden con un movimiento apuntado a mano. Lo condicionan reglas ya decididas:
- **Solo transacciones escribe `TX#`** (ADR 0005): importacion **pide** las transacciones con el evento `TransaccionSolicitada`, por outbox (ADR 0015).
- Importacion **no puede leer `TX#`** para detectar duplicadas (ADR 0005, "Posibles duplicadas").
- Un ID determinista reutilizado tras un borrado ocultaría la transacción en informes durante 30 días (ADR 0017, "Limitación conocida").
- La tabla tiene techos de 50 lecturas y 25 escrituras por segundo (ADR 0019), y cada transacción nueva hace que el proyector de resúmenes **recalcule el mes entero**.

## Decisión

### E1. Formato del CSV (D5: "el más fácil de leer para una persona")
- Como lo abre y lo guarda Excel en España: separador **`;`**, primera fila de cabecera.
- Columnas obligatorias **`fecha;concepto;importe`** y opcional **`categoria`**, en cualquier orden. Las cabeceras no distinguen mayúsculas, tildes ni espacios alrededor.
- **Fecha** `dd/mm/aaaa`. **Importe** con coma decimal y signo: `-12,50` es un gasto y `1.250,00` un ingreso; se admite el punto de miles. Importe 0: error de la fila.
- **Categoría** por su nombre en español, como en la web ("Restaurantes"), sin distinguir mayúsculas ni tildes; una que no existe, o que no es del tipo (una de ingreso en un gasto), es un error de la fila.
- **Codificación:** UTF-8 (con o sin BOM) y, si no es UTF-8 válido, **Windows-1252**, que es la que usa Excel en España al guardar "CSV (delimitado por comas)".
- El concepto se recorta a 500 caracteres (el máximo de la `nota` en la API) y se le quitan los caracteres de control; vacío, error de la fila.
- La web ofrece un archivo de ejemplo para descargar. Los extractos de cada banco se adaptarán más adelante con un adaptador por banco, sin tocar el resto.

### E2. Valores por defecto
Sin categoría: `OTROS_GASTOS` u `OTROS_INGRESOS`. Método: `TARJETA` en los gastos y `TRANSFERENCIA` en los ingresos. Naturaleza: `VARIABLE`. Sin etiquetas. El concepto va a la `nota`. `origen = IMPORTACION` y `origenId = <id de la importación>`.

### E3. Límites
- Archivo de **1 MB** como máximo: lo impone S3 con la condición `content-length-range` de la presigned POST (una presigned PUT no puede limitar el tamaño).
- **500 filas** como máximo: más es un error del archivo entero, sin importar ninguna.
- **3 importaciones al día** por persona: contador `IMPORTCUPO#<AAAA-MM-DD>` de importacion, con `ADD` y condición, como el cupo de fotos. Se gasta al pedir la URL de subida.

### E4. Dosificación (la importación es la mayor ráfaga de la app)
- El procesador escribe las solicitudes a **10 por segundo** como mucho.
- El consumidor de solicitudes lee de una **cola SQS** con `MaximumConcurrency = 2` (el mínimo de AWS, sin reservar concurrencia, que la cuenta no permite) y lotes de 10, y deja **0,5 s entre una creación y la siguiente**. En total, unas 4 transacciones por segundo: 500 filas tardan unos 2 minutos.
- La cuenta de lecturas: cada transacción hace que `proyector-resumen` relea las copias de su mes. Con 4 por segundo y meses de hasta unos 100 movimientos, quedan por debajo del techo de 50 lecturas por segundo. Se **mide** en la prueba de extremo a extremo con 500 filas: sin throttling y con las colas vacías.

### E5. El concepto viaja en `TransaccionSolicitada`
La regla general es que la `nota` no viaja en los eventos porque ningún consumidor la necesita. Aquí el único consumidor (transacciones) **sí** la necesita para guardarla. Excepción acotada: solo en `TransaccionSolicitada`, que solo llega a la cola de solicitudes. **Excepción de privacidad:** su cola de fallidos puede guardar conceptos hasta 4 días, cifrada con SSE-SQS (`docs/producto.md`, "Privacidad").

### E6. El CSV dura lo mínimo
El procesador **borra el objeto** al terminar (con éxito o con error del archivo). El ciclo de vida del bucket lo borra a **1 día** si algo falla antes. Nada más necesita el CSV: el informe se guarda en el ítem de la importación.

### E7. "Ya importada" e IDs deterministas (D3 y D4)
- ID de la transacción: `IMP-` + `id_por_hash(fecha, importe, concepto, ocurrencia)`, exactamente las partes de CLAUDE.md 3.5. `ocurrencia` numera las filas idénticas de un mismo archivo (dos cafés iguales el mismo día), en el orden del archivo. El ID vive dentro de la partición `USER#<sub>`, así que dos personas con la misma fila no chocan. Las partes, normalizadas: fecha ISO, importe en céntimos con signo y concepto recortado y con los espacios internos colapsados.
- Importacion guarda una **`SOLICITUDTX#<idTx>`** por fila (el outbox) con `attribute_not_exists`. Si ya existía, la fila es **"ya importada"** y no se vuelve a pedir. Reimportar el mismo archivo da 0 filas nuevas.
- **D4:** al borrar una transacción con ID determinista (`origen` `IMPORTACION` o `RECURRENTE`), transacciones escribe en la misma `TransactWriteItems` una marca permanente **`TXBORRADA#<id>`**. Su consumidor de solicitudes crea el `TX#` con `attribute_not_exists(PK)` y un `ConditionCheck` de que no hay marca: **lo borrado a propósito no se recrea**. Así el ID nunca se reutiliza y la limitación del ADR 0017 desaparece.

### E8. Posibles duplicadas: las "huellas" de importacion (D3)
- Importacion tiene su propio modelo de lectura: **`IMPHUELLA#<fecha>#<importe>#<idTx>`**, con `versionTx` y lápidas (el patrón de los ADR 0017 y 0018).
- Lo escribe `finanzas-proyector-huellas-importacion` desde `TransaccionRegistrada`, `TransaccionModificada` (lápida de la huella de antes y huella nueva, porque el importe pudo cambiar) y `TransaccionEliminada`, de **cualquier origen salvo `IMPORTACION`**. Un recurrente (el alquiler) también puede repetir una fila del banco.
- Una fila es **posible duplicada** si hay una huella viva con su fecha e importe. Se importa igual y el informe la señala con el id del movimiento parecido: **se avisa, no se bloquea** (`docs/producto.md`).

### E9. Colas de fallidos y alarmas
- Las dos Lambdas asíncronas de importacion (procesador y proyector de huellas) comparten la cola **`finanzas-importacion-fallidos`**.
- La cola de solicitudes tiene su propia cola de fallidos (redrive): **`finanzas-solicitudes-transacciones-fallidos`**.
- Dos alarmas más. Para no pasar de las **10 gratuitas**, se borra `finanzas-lambda-throttles`, la más redundante (ADR 0019, cambio del 07/12/2026).

### E10. Apagar la app
`scripts/apagar-app.sh` también desactiva la notificación de S3 del bucket de importaciones y el mapeo de la cola de solicitudes. `scripts/encender-app.sh` los restaura.

### Piezas
| Contexto | Lambda | Disparador | Hace |
|---|---|---|---|
| importacion | `finanzas-importacion-api` | HTTP | `POST /v1/importaciones/url-subida` (cupo, ítem `IMPORT#` y presigned POST) y `GET /v1/importaciones/{id}` (informe) |
| importacion | `finanzas-procesador-importacion` | S3 | Leer y validar el CSV, escribir las solicitudes y el informe, borrar el CSV |
| importacion | `finanzas-proyector-huellas-importacion` | Evento | Mantener las huellas (E8) |
| transacciones | `finanzas-solicitudes-transacciones` | SQS | Crear las transacciones pedidas (ADR 0005), salvo las borradas a propósito |

Estados de una importación (`IMPORT#<id>`): `ESPERANDO_ARCHIVO` → `PROCESANDO` (transición condicional: un evento de S3 repetido no procesa dos veces) → `COMPLETADA` o `RECHAZADA` (error del archivo entero: codificación, cabeceras, más de 500 filas, vacío).

## Lo medido (07/12/2026, `scripts/probar-importacion.sh`)
- Un CSV de Excel (Windows-1252) con tildes y eñes llega intacto a la `nota`. Se procesa en unos 3 a 6 s y sus transacciones aparecen en segundos.
- **500 filas:** el procesador tarda unos 60 s (10 solicitudes por segundo) y la última transacción llega a los **unos 180 s** de la subida.
- **Sin throttling en DynamoDB** (`WriteMaxOnDemandThroughputThrottleEvents` y `ReadMaxOnDemandThroughputThrottleEvents` = 0) y **sin mensajes en ninguna cola de fallidos**.
- Invocaciones de Lambda frenadas: **7 en la primera ejecución y 0 en la segunda**. Con la concurrencia de la cuenta en 10, 500 eventos hacia los consumidores asíncronos pueden frenar algunas; Lambda las reintenta sola y no se perdió nada. Mientras tanto, una petición a la API podría recibir un 503. Es un motivo más para pedir el aumento de concurrencia (ya pendiente antes de la etapa 8).
- La limpieza de la prueba (borrar unas 500 transacciones directamente en DynamoDB, mucho más rápido que la importación dosificada) sí provocó cientos de invocaciones frenadas en los proyectores, todas reintentadas sin pérdidas: la dosificación de E4 es lo que evita eso en el uso normal.
- La CSP de la web tuvo que incluir la URL del bucket en `connect-src`: sin ella, el navegador bloquearía la subida.

## Alternativas descartadas
- **Importar llamando a `POST /v1/transacciones` desde el navegador:** gastaría el cupo diario de la API, dependería de que la pestaña siga abierta y saltaría el throttling por ruta.
- **Transacciones detecta las duplicadas** y lo comunica con un evento: el informe llegaría tarde y sería otro evento que versionar.
- **Recrear lo borrado al reimportar:** un movimiento que la persona borró a propósito volvería a aparecer.
- **Presigned PUT:** no puede limitar el tamaño del archivo.
- **Concepto fuera del evento:** las transacciones importadas no dirían qué son.
- **Una alarma por cola sin borrar ninguna:** 0,10 $ al mes; el usuario prefirió quedarse en las 10 gratuitas.

## Consecuencias
- 4 Lambdas, 2 colas y un mapeo SQS más. Todas en el corte de Budgets (ADR 0019).
- El filtro del mapeo de Streams del publicador añade `SolicitudTransaccion` (ADR 0015).
- Importar 500 filas tarda unos 2 minutos: la web muestra el progreso del informe.
- Las marcas `TXBORRADA#` no caducan: son pocas y se borran con el resto del usuario (etapa 9).
- Se actualizan `docs/producto.md` (privacidad: el concepto en la cola de fallidos), `docs/modelo-datos.md`, `docs/eventos.md`, `docs/arquitectura.md` y `docs/api.md`.
