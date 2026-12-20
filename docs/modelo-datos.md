# Modelo de datos

## Tabla `finanzas-datos`
Claves `PK`/`SK` (String). `GSI1` (`GSI1PK`/`GSI1SK`). TTL en `expiraEn`. Streams con `NEW_AND_OLD_IMAGES`.

Todos los ítems llevan: `tipoEntidad`, `schemaVersion`, `creadoEn`, `actualizadoEn`. Los editables, además, `version`.

| Entidad | Dueño (contexto) | PK | SK | Atributos |
|---|---|---|---|---|
| Perfil | transacciones | `USER#<sub>` | `PROFILE` | nombre, email, moneda, metodoPagoPorDefecto |
| Transacción | transacciones | `USER#<sub>` | `TX#<YYYY-MM-DD>#<id>` | `tipoEntidad = Transaccion`. id, fecha (repiten las de la SK: un ítem en que no coinciden es corrupto), tipo (`INGRESO`/`GASTO`), importeCentimos (entero), moneda (`EUR`), categoria, metodoPago, naturalezaGasto (`FIJO`/`VARIABLE`, solo en gastos), etiquetas (lista), nota (opcional), origen (`MANUAL`/`PLANTILLA`/`RECURRENTE`/`TICKET`/`IMPORTACION`). origenId (el ID de la plantilla, del recurrente, del ticket o de la importación; ausente en `MANUAL`; no se edita, ADR 0005). correlationId (opcional, el de la petición que hizo la última escritura; lo usa el publicador, ADR 0015). Los atributos sin valor no se guardan |
| Plantilla | plantillas | `USER#<sub>` | `TEMPLATE#<id>` | `tipoEntidad = Plantilla`. id (UUID v4 del cliente), nombre (1 a 40, una línea), tipo, categoria, etiquetas (lista), orden (0 a 999). importeCentimos con moneda, metodoPago y naturalezaGasto solo si tienen valor (los dos primeros son opcionales). Como mucho 30 por usuario (límite blando). Sin `usos`: el contador va en un ítem aparte (`CONTEOUSOS#`, ADR 0018). ADR 0012 |
| Copia de transacción | informes (`proyector-resumen`) | `USER#<sub>` | `INFTX#<YYYY-MM>#<id>` | `tipoEntidad = CopiaTransaccion` (aquí y en `IndiceEtiqueta`, `creadoEn` es la última escritura: cada evento reescribe el ítem). versionTx, fecha, tipo, importeCentimos, categoria, metodoPago, naturalezaGasto (solo gastos). Lápida al borrar: eliminada = true y expiraEn (30 días). Modelo de lectura de informes: nunca se lee `TX#` (ADR 0017) |
| Resumen mensual | informes (`proyector-resumen`) | `USER#<sub>` | `SUMMARY#<YYYY-MM>` | `tipoEntidad = ResumenMensual`. ingresos, gastos, fijos, variables, porCategoria (mapa), porMetodoPago (mapa), numTransacciones, mes, recalculadoEn, version (bloqueo optimista del recálculo, no de la API), tasaAhorroPuntosBasicos (entero, 10000 = 100 %; sin ingresos no se guarda) y correlationId (opcional, el del evento que lo recalculó). Se recalcula desde las copias `INFTX#` del mes |
| Índice de etiqueta | informes (`proyector-etiquetas`) | `USER#<sub>` | `TAG#<etiqueta>#<YYYY-MM-DD>#<id>` | `tipoEntidad = IndiceEtiqueta`. importeCentimos, tipo, versionTx. Lápida al quitar la etiqueta o borrar: eliminada = true y expiraEn (30 días). ADR 0017 |
| Presupuesto | presupuestos | `USER#<sub>` | `BUDGET#<categoria>` | `tipoEntidad = Presupuesto`. categoria (solo de gasto), limiteMensualCentimos (1 a 100.000.000), version. Uno por categoría. La API crea con `If-None-Match: *` y cambia con `If-Match` (ADR 0022) |
| Marca de aviso de presupuesto | presupuestos (`alertas-presupuesto`) | `USER#<sub>` | `AVISOPRES#<categoria>#<YYYY-MM>` | `tipoEntidad = MarcaDeAviso`. creadoEn, actualizadoEn (igual: no cambia), expiraEn (el 1 del segundo mes siguiente). `attribute_not_exists` **antes** de enviar el email: uno por categoría y mes; se borra si el envío falla. No editable (sin `version`). Sustituye al `ultimoAvisoMes` que se preveía en `BUDGET#` (ADR 0022) |
| Recurrente | recurrentes | `USER#<sub>` | `REC#<id>` | `tipoEntidad = Recurrente`. id (UUID v4 del cliente), nombre (1 a 40; será la `nota` de cada transacción), tipo, importeCentimos, moneda, categoria, metodoPago, naturalezaGasto (solo gastos), diaDelMes (1 a 31), activo, etiquetas (lista, normalizadas como en transacciones; desde `schemaVersion` 2, un ítem v1 se lee con la lista vacía), version. ultimoMesGenerado y fechaGenerada (juntos) y correlationId los escribe solo el ejecutor, con la condición `ultimoMesGenerado < :mes` y subiendo `version` · `GSI1PK = REC#DIA#<dd>` (dos cifras), `GSI1SK = USER#<sub>#<id>`. ADR 0023 |
| Ticket | tickets | `USER#<sub>` | `RECEIPT#<id>` | `tipoEntidad = Ticket`. id (UUID v4 del cliente), estado (`PROCESANDO` → `PENDIENTE` o `FALLIDO`; `PENDIENTE` → `CONFIRMADO`; transiciones condicionales al estado actual), datosExtraidos (mapa con fecha, importeCentimos, categoria, metodoPago y comercio, cada uno opcional), creadoEn, actualizadoEn, version, expiraEn (30 días, como la foto). La clave de la foto no se guarda: es `<sub>/<id>.jpg`, la fija el servidor en la presigned POST y nunca llega a Bedrock. ADR 0024 |
| Cupo de fotos | tickets | `USER#<sub>` | `RECEIPTQUOTA#<YYYY-MM-DD>` | `tipoEntidad = CupoDeFotos`. fotos (contador, máximo 10 por día UTC), expiraEn (2 días). Se incrementa (`ADD` condicional): es un límite de uso, no una proyección (ADR 0019 y 0024) |
| Importación | importacion | `USER#<sub>` | `IMPORT#<id>` | `tipoEntidad = Importacion`. estado (`ESPERANDO_ARCHIVO` → `PROCESANDO` → `COMPLETADA` o `RECHAZADA`, transiciones condicionales), creadaEn, etagArchivo (el archivo que se procesa: otro no entra, revisión S-B1), filasTotales, nuevas, yaImportadas, posiblesDuplicadas (lista), errores (lista), motivoRechazo. ADR 0020 |
| Cupo de importaciones | importacion | `USER#<sub>` | `IMPORTCUPO#<YYYY-MM-DD>` | importaciones (contador, máximo 3), expiraEn (2 días). Como el cupo de fotos. ADR 0020 |
| Solicitud de transacción | importacion (outbox) | `USER#<sub>` | `SOLICITUDTX#<idTx>` | `tipoEntidad = SolicitudTransaccion`. La transacción pedida (con la nota) e idImportacion. `attribute_not_exists`: si ya existe, la fila es "ya importada". Su `INSERT` lo publica el publicador como `TransaccionSolicitada`. Permanente (es lo que impide reimportar) |
| Huella de transacción | importacion (`proyector-huellas-importacion`) | `USER#<sub>` | `IMPHUELLA#<YYYY-MM-DD>#<importe>#<idTx>` | `tipoEntidad = HuellaTransaccion`. versionTx. Lápida al borrar o al cambiar fecha o importe: eliminada = true y expiraEn (30 días). Solo de transacciones no importadas. ADR 0020 |
| Guarda de un ID pedido | transacciones | `USER#<sub>` | `TXID#<id>` | `tipoEntidad = GuardaDeId`. id, creadaEn. Se escribe en la misma `TransactWriteItems` que el `TX#` de cada transacción pedida (`IMPORTACION`, `RECURRENTE`) **y de cada una con `origen = TICKET`** (su id es el del ticket, ADR 0024; revisión de arquitectura de la etapa 8, B1), con `attribute_not_exists`. No lleva la fecha: una solicitud repetida no la vuelve a crear aunque se haya movido de fecha o borrado. No está en el filtro de Streams (no produce eventos). Permanente. ADR 0020, E7 |
| Uso de plantilla | plantillas (`contador-usos-plantillas`, etapa 6) | `USER#<sub>` | `USOPLANTILLA#<idPlantilla>#<idTransaccion>` | `tipoEntidad = UsoPlantilla`. versionTx. Lápida al borrar la transacción: eliminada = true y expiraEn (30 días). ADR 0018 |
| Conteo de usos | plantillas (`contador-usos-plantillas`, etapa 6) | `USER#<sub>` | `CONTEOUSOS#<idPlantilla>` | `tipoEntidad = ConteoUsos`. usos (recalculado contando las marcas vivas), version, recalculadoEn. ADR 0018 |
| Copia del resumen mensual | resumen-ia (`copia-resumen-ia`, etapa 9) | `USER#<sub>` | `RESUMENIACOPIA#<YYYY-MM>` | `tipoEntidad = CopiaResumenMensual`. `GSI1PK = RESUMENIAMES#<YYYY-MM>`, `GSI1SK = USER#<sub>` (el generador encuentra así a las personas del mes). versionResumen, mes, ingresos, gastos, fijos, variables, porCategoria (solo categorías de gasto), tasaAhorroPuntosBasicos (o nula), numTransacciones. **Sin métodos de pago** (minimización). `UpdateItem` con `attribute_not_exists(PK) OR versionResumen < :v` y `creadoEn` con `if_not_exists`. expiraEn: el día 1 del tercer mes siguiente. No editable, fuera del filtro del stream. ADR 0026 |
| Marca del resumen IA | resumen-ia (`generador-resumen-ia`, etapa 9) | `USER#<sub>` | `RESUMENIA#<YYYY-MM>` | `tipoEntidad = MarcaResumenIA`. creadoEn (el momento de la marca, **antes** de enviar), actualizadoEn (igual), expiraEn (el día 1 del tercer mes siguiente). `attribute_not_exists` antes de enviar; se borra si el envío falla. Como mucho un email por persona y mes. ADR 0026 |
| Evento procesado | cada consumidor que no sea naturalmente idempotente | `EVENTO#<consumidor>#<idEvento>` | `EVENTO` | expiraEn (7 días). Los consumidores de la etapa 5 y el contador de usos no lo necesitan: su escritura condicional por `versionTx` ya descarta lo repetido |
| Migración | plataforma (`scripts/migrar.sh`) | `SISTEMA` | `MIGRACION#<NNNN>` | aplicadaEn, descripcion · `tipoEntidad = Migracion`. No es editable (sin `version`) |
| Configuración del sistema | plataforma (migración 0001) | `SISTEMA` | `CONFIG` | descripcion, creadoPorMigracion (`"0001"`) · `tipoEntidad = ConfiguracionSistema`. Ítem **de prueba** de la etapa 1: demuestra una migración idempotente. Nadie lo lee |

## Reglas
- Importes **en céntimos y enteros**, siempre.
- **Solo el contexto dueño escribe sus ítems** (columna "Dueño"). El agente `revisor` lo comprueba (lista de arquitectura, ADR 0031). **Excepciones aceptadas: las migraciones** (`backend/migraciones/`), que pueden escribir ítems de cualquier contexto usando el código de ese contexto (ADR 0001 y 0006), **y el borrado de los datos de una persona** (`backend/plataforma/borrado/`, ADR 0027), que **solo borra** los ítems `USER#<sub>` de todos los contextos, sin escribirlos ni interpretarlos. **Sin excepciones para `TX#` entre contextos** (ADR 0005): los contextos que crean transacciones las **piden**, desde el frontend con `POST /v1/transacciones` (plantillas, tickets) o con un evento `TransaccionSolicitada` (recurrentes, importacion) que consume transacciones.
- `metodoPago` y `categoria` son valores de listas definidas en el dominio, no texto libre (ver "Transacción" más abajo).
- **Cambio de fecha de una transacción** (ADR 0002): la fecha forma parte de la SK, así que cambiarla no es un `UpdateItem`, sino borrar el ítem viejo y crear el nuevo en una sola `TransactWriteItems`: `Delete` con `version = :esperada` y `Put` con `attribute_not_exists(PK)`. El stream emite un `REMOVE` y un `INSERT`, que se publican como `TransaccionEliminada` y `TransaccionRegistrada`.
- **Copias de datos de otro contexto (modelo de lectura)** (ADR 0017 y 0018): un contexto que necesita datos de transacciones guarda su propia copia mínima, escrita desde los eventos. Como los eventos pueden llegar repetidos o desordenados:
  - el alta o la edición escriben la copia con `attribute_not_exists(PK) OR versionTx < :v`;
  - el borrado escribe una **lápida** (`eliminada = true`, `expiraEn` a 30 días) con `attribute_not_exists(PK) OR versionTx <= :v`, para que un alta atrasada no resucite la copia;
  - si la condición falla, el evento es repetido o atrasado y no hay más efectos;
  - lo que se calcula de las copias (el resumen, el conteo de usos) se **recalcula** y se guarda con bloqueo optimista (`version = :leida`), reintentando ante un conflicto.
- **Cupo diario de la API** (ADR 0019): **no vive en `finanzas-datos`**, sino en la tabla técnica `finanzas-idempotencia`, que no es de ningún contexto. Un ítem por usuario y día UTC: `id = cupo#<sub>#<YYYY-MM-DD>`, con los contadores `escrituras` y `lecturas` y `expiration` (TTL, 2 días). Lo escribe el middleware `plataforma/cupo/` de las siete APIs con `ADD <tipo> :uno` y la condición `attribute_not_exists(<tipo>) OR <tipo> < :limite`. Es un límite de uso, como el cupo de fotos. Contiene el `sub` en claro, pero ningún dato financiero, y caduca solo.
- **Cupo de fotos**: un ítem por usuario y día. Se incrementa con `ADD fotos :uno` y la condición `attribute_not_exists(fotos) OR fotos < :limite`. Es un límite de uso, no una proyección, así que aquí el `ADD` es correcto. El TTL limpia los días pasados.
- **Recurrentes** (ADR 0005 y 0023): el ejecutor solo actualiza la marca (`ultimoMesGenerado`, `fechaGenerada`, `correlationId`, `actualizadoEn` y `version + 1`) en su `REC#`, con la condición `attribute_exists(PK) AND activo = :si AND diaDelMes = :dia AND (attribute_not_exists(ultimoMesGenerado) OR ultimoMesGenerado < :mes)`: la marca solo avanza. De esa escritura sale (outbox por Streams) el evento `TransaccionSolicitada` con el ID `REC-<idRecurrente>-<YYYY-MM>`, y transacciones crea el `TX#` con `attribute_not_exists(PK)`.

## Transacción: listas y reglas (etapa 2)
Viven en `backend/contextos/transacciones/dominio/` y se repiten en `contratos/api/openapi.yaml`. Un test de contrato comprueba que las dos copias coinciden.

| Atributo | Valores o regla |
|---|---|
| `tipo` | `GASTO`, `INGRESO` |
| `categoria` (gasto) | `VIVIENDA, SUMINISTROS, ALIMENTACION, RESTAURANTES, TRANSPORTE, SALUD, OCIO, ROPA, SUSCRIPCIONES, EDUCACION, REGALOS, OTROS_GASTOS` |
| `categoria` (ingreso) | `NOMINA, FREELANCE, VENTAS, REGALOS_RECIBIDOS, OTROS_INGRESOS` |
| `metodoPago` | `EFECTIVO, TARJETA, BIZUM, TRANSFERENCIA` |
| `naturalezaGasto` | `FIJO`, `VARIABLE`. Obligatoria en los gastos; ausente en los ingresos |
| `origen` | `MANUAL`, `PLANTILLA` y `TICKET` llegan por la API; `RECURRENTE` e `IMPORTACION`, solo por el evento `TransaccionSolicitada` (la API los rechaza con 400). ADR 0005 |
| `importeCentimos` | Entero, de 1 a 100.000.000 (1.000.000,00 €). Solo `EUR` por ahora |
| `etiquetas` | Como máximo 10, **contadas en la entrada** (antes de quitar repetidas: así nunca se recorre una lista enorme), y se guardan sin repetir. Cada una, de hasta 40 caracteres de entrada, se normaliza: Unicode NFC, sin espacios a los lados, minúsculas, sin `#` inicial (ni los espacios que la sigan) y espacios interiores como guiones. Después debe tener de 1 a 30 caracteres `[a-z0-9ñáéíóúü-]`, **empezando y terminando por letra o número** (si no, error: no se inventa una etiqueta) |
| `nota` | Opcional, sin espacios a los lados, como máximo 500 caracteres (contados tras quitarlos). Sin caracteres de control (salvo tabulador y saltos de línea) ni de cambio de dirección del texto (bidi), que podrían falsear cómo se ve. En blanco = sin nota |
| `id` | `MANUAL` y `PLANTILLA`: UUID v4 en minúsculas (lo genera el cliente). Otros orígenes: `[A-Za-z0-9-]{1,128}`, determinista. **Nunca `#`**, que separa las partes de la SK |
| `version` | Entero desde 1; cada edición la sube en 1 |

## Fechas y horas
- `creadoEn`, `actualizadoEn`, `aplicadaEn` y similares: ISO 8601 en **UTC** con `Z` (`2026-12-02T22:15:00Z`).
- Las fechas de negocio de las claves (`TX#<YYYY-MM-DD>`, `SUMMARY#<YYYY-MM>`) son fechas **locales del usuario**, sin hora.
- `expiraEn` y `expiration` (TTL): **segundos desde epoch**, número. DynamoDB ignora el TTL si el atributo no es un número.

## Versionado de ítems (CLAUDE.md 3.4, ADR 0006)
Dos números distintos, que no se deben confundir:

| Atributo | Qué cuenta | Quién lo cambia |
|---|---|---|
| `schemaVersion` | La **forma** del ítem (qué atributos tiene y cómo se llaman) | El código, al cambiar el modelo de un `tipoEntidad` |
| `version` | Las **ediciones** de ese ítem concreto (bloqueo optimista) | Cada actualización, con `version = :esperada` |

### `schemaVersion` y upcasters
- Entero desde 1, **por `tipoEntidad`**. Cada contexto dueño define la versión actual de sus entidades y siempre escribe en esa versión.
- Al **leer**, el adaptador aplica la cadena de upcasters `vN → vN+1` hasta la versión actual, **en memoria**. Leer nunca reescribe el ítem: queda actualizado la próxima vez que se guarde. El dominio solo ve la versión actual.
- Un upcaster es una función pura `dict → dict`: un paso por versión y sin E/S. Puede modificar el diccionario que recibe, porque la cadena le pasa una **copia profunda**: el ítem leído de DynamoDB nunca cambia. Tampoco pone `schemaVersion`: lo hace la cadena tras cada paso.
- Ítem **sin** `schemaVersion` → **error**, no se supone v1: todo escritor debe ponerlo, y si falta es un fallo que hay que ver.
- Ítem con `schemaVersion` **mayor** que la actual → **error**: lo escribió un código más nuevo (p. ej. tras volver a una versión anterior de la Lambda). Ni se rebaja ni se sobrescribe, porque se perderían atributos.
- **Excepciones a la cadena de upcasters** (ADR 0035; las declara y vigila FF-12 en `backend/tests/arquitectura/test_versionado_de_datos.py`, cada una con su motivo). Son tipos que se escriben con `tipoEntidad` pero que nadie lee como entidad:
  - **Contadores de uso y marcas con TTL:** `CupoDeFotos` (`RECEIPTQUOTA#`, tickets), `MarcaDeAviso` (presupuestos) y `MarcaResumenIA` (resumen-ia). Solo importa que existan (`attribute_not_exists`) o su condición de escritura, y caducan solos. Los contadores `cupo#<sub>#<día>` (plataforma/cupo) e `IMPORTCUPO#` (importación) tampoco llevan `schemaVersion`, por la misma razón (auditoría H-11).
  - **`GuardaDeId`** (la guarda `TXID#` de transacciones, ADR 0020): permanente, sin TTL; se escribe en la misma `TransactWriteItems` que el `TX#` y nunca se lee su contenido.
  - **`ConfiguracionSistema`** (ítem de `SISTEMA` de la migración 0001, prueba de la etapa 1): nadie lo lee.
- **¿Upcaster o migración?**
  - **Upcaster** si el cambio se arregla al leer: renombrar un atributo, añadir uno con valor por defecto, cambiar un formato.
  - **Migración** si afecta a lo que DynamoDB usa para buscar (PK, SK, `GSI1PK`/`GSI1SK`, `expiraEn`): un `Query` no ve lo que solo existe en memoria. También para rellenar datos o borrar ítems en bloque.

### Migraciones (`backend/migraciones/`)
- Archivos `NNNN_descripcion.py`, numerados de forma **contigua** desde `0001`. Una migración ya aplicada **no se edita ni se renumera**: se escribe otra.
- Cada una expone `subir()`, que debe ser **idempotente** (escrituras condicionales o que den el mismo resultado al repetirse).
- `scripts/migrar.sh` aplica las pendientes en orden y, **después** de que `subir()` termine bien, registra `SISTEMA`/`MIGRACION#<NNNN>` con `attribute_not_exists(PK)`. Si el proceso muere entre las dos cosas, la siguiente ejecución repite `subir()`: por eso tiene que ser idempotente. Si dos ejecuciones compiten, la segunda encuentra el registro hecho y no es un error.
- Se ejecutan **en local** con la identidad humana (`AWS_PROFILE=finanzas`), no desde una Lambda.

## Tabla `finanzas-idempotencia`
Gestionada por Powertools. Clave `id`, TTL en `expiration`.
