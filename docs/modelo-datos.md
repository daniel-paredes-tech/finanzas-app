# Modelo de datos

## Tabla `finanzas-datos`
Claves `PK`/`SK` (String). `GSI1` (`GSI1PK`/`GSI1SK`). TTL en `expiraEn`. Streams con `NEW_AND_OLD_IMAGES`.

Todos los ítems llevan: `tipoEntidad`, `schemaVersion`, `creadoEn`, `actualizadoEn`. Los editables, además, `version`.

| Entidad | Dueño (contexto) | PK | SK | Atributos |
|---|---|---|---|---|
| Perfil | transacciones | `USER#<sub>` | `PROFILE` | nombre, email, moneda, metodoPagoPorDefecto |
| Transacción | transacciones | `USER#<sub>` | `TX#<YYYY-MM-DD>#<id>` | tipo (`INGRESO`/`GASTO`), importeCentimos (entero), categoria, metodoPago, naturalezaGasto (`FIJO`/`VARIABLE`), etiquetas (lista), nota, origen (`MANUAL`/`PLANTILLA`/`RECURRENTE`/`TICKET`/`IMPORTACION`), origenId |
| Plantilla | plantillas | `USER#<sub>` | `TEMPLATE#<id>` | nombre, tipo, importeCentimos, categoria, metodoPago, naturalezaGasto, etiquetas, orden, usos |
| Resumen mensual | informes (`proyector-resumen`) | `USER#<sub>` | `SUMMARY#<YYYY-MM>` | ingresos, gastos, fijos, variables, porCategoria (mapa), porMetodoPago (mapa), tasaAhorro, numTransacciones, recalculadoEn |
| Índice de etiqueta | informes (`proyector-etiquetas`) | `USER#<sub>` | `TAG#<etiqueta>#<YYYY-MM-DD>#<id>` | importeCentimos, tipo |
| Presupuesto | presupuestos | `USER#<sub>` | `BUDGET#<categoria>` | limiteMensualCentimos, ultimoAvisoMes |
| Recurrente | recurrentes | `USER#<sub>` | `REC#<id>` | tipo, importeCentimos, categoria, metodoPago, diaDelMes, activo, ultimoMesGenerado · `GSI1PK = REC#DIA#<dd>`, `GSI1SK = USER#<sub>#<id>` |
| Ticket | tickets | `USER#<sub>` | `RECEIPT#<id>` | estado, s3Key, datosExtraidos, expiraEn |
| Cupo de fotos | tickets | `USER#<sub>` | `RECEIPTQUOTA#<YYYY-MM-DD>` | fotos (contador), expiraEn (2 días) |
| Importación | importacion | `USER#<sub>` | `IMPORT#<id>` | estado, filasTotales, filasImportadas, filasDuplicadas, posiblesDuplicadas, errores |
| Resumen IA enviado | resumen-ia | `USER#<sub>` | `RESUMENIA#<YYYY-MM>` | enviadoEn |
| Evento procesado | cada consumidor | `EVENTO#<consumidor>#<idEvento>` | `EVENTO` | expiraEn (7 días) |
| Migración | plataforma | `SISTEMA` | `MIGRACION#<NNNN>` | aplicadaEn, descripcion |

## Reglas
- Importes **en céntimos y enteros**, siempre.
- **Solo el contexto dueño escribe sus ítems** (columna "Dueño"). El revisor de arquitectura lo comprueba. **Excepción pendiente:** varios contextos crean transacciones (recurrentes, importacion, plantillas, tickets) y la regla de recurrentes de más abajo escribe un `TX#`. Se resuelve en el ADR 0005 antes de la etapa 4.
- `metodoPago` y `categoria` son valores de listas definidas en el dominio, no texto libre.
- **Cambio de fecha de una transacción** (ADR 0002): la fecha forma parte de la SK, así que cambiarla no es un `UpdateItem`, sino borrar el ítem viejo y crear el nuevo en una sola `TransactWriteItems`: `Delete` con `version = :esperada` y `Put` con `attribute_not_exists(PK)`. El stream emite un `REMOVE` y un `INSERT`, que se publican como `TransaccionEliminada` y `TransaccionRegistrada`.
- **Cupo de fotos**: un ítem por usuario y día. Se incrementa con `ADD fotos :uno` y la condición `attribute_not_exists(fotos) OR fotos < :limite`. Es un límite de uso, no una proyección, así que aquí el `ADD` es correcto. El TTL limpia los días pasados.
- **Recurrentes**: `ultimoMesGenerado` (`YYYY-MM`) se actualiza en la misma `TransactWriteItems` que crea la transacción, con la condición `attribute_not_exists(ultimoMesGenerado) OR ultimoMesGenerado <> :mes`.

## Tabla `finanzas-idempotencia`
Gestionada por Powertools. Clave `id`, TTL en `expiration`.
