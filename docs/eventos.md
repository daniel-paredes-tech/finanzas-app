# Eventos de dominio

Bus `finanzas-eventos`, `source = finanzas.<contexto>`. Cada evento lleva en `detail`: `version`, `idEvento`, `ocurridoEn`, `correlationId`, `usuarioId` y los datos. `detail-type` es el nombre del evento.

Cómo se rellena la envoltura (ADR 0015):
- `idEvento`: el `eventID` del registro del stream. No cambia entre reintentos, así que un evento publicado dos veces lleva el mismo `idEvento`.
- `ocurridoEn`: el `actualizadoEn` del ítem nuevo; en un `REMOVE`, la hora aproximada del registro del stream.
- `correlationId`: el que guardó en el ítem la petición que lo escribió (en un `REMOVE`, el de la **última escritura**, no el del borrado); si falta, el `eventID`.
- `usuarioId`: el `sub` de la PK.
- `source`: `finanzas.<contexto dueño del ítem>`. El publicador no interpreta los ítems: se lo pide al traductor público del contexto dueño (`contextos/<x>/publicacion/`).

| Evento | Productor | Consumidores | Se emite cuando... |
|---|---|---|---|
| `TransaccionRegistrada` v1 | publicador-eventos | proyector-resumen, proyector-etiquetas, contador-usos-plantillas (etapa 6), tickets-eventos (etapa 8, solo `origen = TICKET`: pasa el ticket a `CONFIRMADO`, ADR 0024) | `INSERT` de un ítem `TX#` |
| `TransaccionModificada` v1 (con antes y después) | publicador-eventos | proyector-resumen, proyector-etiquetas | `MODIFY` de un ítem `TX#`: edición **sin** cambio de fecha |
| `TransaccionEliminada` v1 | publicador-eventos | proyector-resumen, proyector-etiquetas, contador-usos-plantillas (etapa 6) | `REMOVE` de un ítem `TX#` |
| `TransaccionSolicitada` v1 | publicador-eventos | transacciones (`solicitudes-transacciones`, por una cola SQS) | Un contexto pide una transacción. Importacion: `INSERT` de un `SOLICITUDTX#` (ADR 0020); recurrentes (ADR 0023): `MODIFY` de `REC#` que cambia `ultimoMesGenerado` (la marca del ejecutor; con `id` `REC-<idRecurrente>-<YYYY-MM>`, `fechaGenerada` como fecha, el `nombre` como `nota` y sin etiquetas). `source` es el del contexto que pide y debe cuadrar con `origen`. Lleva el ID determinista y **sí lleva `nota`** (ADR 0020, E5). El consumidor la crea una sola vez (guarda `TXID#<id>` con `attribute_not_exists`, ADR 0020, E7), aunque se haya movido de fecha o borrado |
| `ResumenMensualRecalculado` v1 | publicador-eventos | alertas-presupuesto, copia-resumen-ia (etapa 9, ADR 0026) | `INSERT` o `MODIFY` de un ítem `SUMMARY#` |

**`origen` y `origenId` en los eventos de transacción** (ADR 0005, revisión de arquitectura de la etapa 4): `TransaccionRegistrada` y las demás llevan `origen` y `origenId` desde su v1. Plantillas los necesitará para el contador `usos` (consumidor de `TransaccionRegistrada` y `TransaccionEliminada` con `origen = PLANTILLA`, ADR 0018, etapa 6), y tickets para marcar un ticket confirmado (etapa 8).

**Cambio de fecha** (ADR 0002): no hay un evento propio. Llegan `TransaccionEliminada` (fecha vieja) y `TransaccionRegistrada` (fecha nueva). Como las proyecciones **se recalculan**, cada una recalcula su mes y los dos resúmenes quedan bien aunque los eventos lleguen desordenados o repetidos.

Cada esquema vive en `contratos/eventos/<Evento>.v<N>.json`, y hay un **test de contrato** que valida productor y consumidores contra él.

**Forma de los esquemas** (etapa 5, bloque A):
- Cada esquema describe el evento **tal como lo recibe un consumidor de EventBridge**: `source` y `detail-type` fijos (`const`) y el `detail`. Los demás campos que añade EventBridge (`id`, `time`, `account`...) no se fijan.
- Lo común (envoltura, transacción, listas) está en `contratos/eventos/comun.v1.json`. Las listas y formatos repiten los de `openapi.yaml`, y `tests/contratos/test_eventos.py` exige que sean iguales.
- El `detail` está **cerrado** (`unevaluatedProperties: false`): añadir un campo obliga a sacar una versión nueva del evento, así que ningún dato sale por el bus sin querer.
- **La `nota` no viaja en los eventos** (lo mínimo, `docs/producto.md`, "Privacidad"): ningún consumidor la necesita. Tampoco `creadoEn`, `actualizadoEn` ni `correlationId` dentro de la transacción (el `correlationId` va en la envoltura).
- `ResumenMensualRecalculado` (`source = finanzas.informes`) lleva el `resumen` con importes en céntimos, `tasaAhorroPuntosBasicos` (entero o `null`) y su `version`, que crece en cada cambio. Las categorías y los métodos solo se validan por su forma (ADR 0017). Solo se publica cuando el resumen cambia.
