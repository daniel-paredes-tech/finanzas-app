# Eventos de dominio

Bus `finanzas-eventos`, `source = finanzas.<contexto>`. Cada evento lleva en `detail`: `version`, `idEvento`, `ocurridoEn`, `correlationId`, `usuarioId` y los datos.

| Evento | Productor | Consumidores | Se emite cuando... |
|---|---|---|---|
| `TransaccionRegistrada` v1 | publicador-eventos | proyector-resumen, proyector-etiquetas | `INSERT` de un ítem `TX#` |
| `TransaccionModificada` v1 (con antes y después) | publicador-eventos | proyector-resumen, proyector-etiquetas | `MODIFY` de un ítem `TX#`: edición **sin** cambio de fecha |
| `TransaccionEliminada` v1 | publicador-eventos | proyector-resumen, proyector-etiquetas | `REMOVE` de un ítem `TX#` |
| `TransaccionSolicitada` v1 (etapa 6 o 7) | publicador-eventos | transacciones (consumidor de solicitudes) | Un contexto pide una transacción (recurrentes: `MODIFY` de `REC#` que cambia `ultimoMesGenerado`; importacion: según su ADR). Lleva el ID determinista de la transacción y sus datos. El consumidor la crea con `attribute_not_exists(PK)` (ADR 0005) |
| `ResumenMensualRecalculado` v1 | publicador-eventos | alertas-presupuesto | `INSERT` o `MODIFY` de un ítem `SUMMARY#` |

**`origen` y `origenId` en los eventos de transacción** (ADR 0005, revisión de arquitectura de la etapa 4): `TransaccionRegistrada` y las demás llevarán `origen` y `origenId` desde su v1. Plantillas los necesitará para el contador `usos` (consumidor futuro de `TransaccionRegistrada` con `origen = PLANTILLA`), y tickets para marcar un ticket confirmado (etapa 8).

**Cambio de fecha** (ADR 0002): no hay un evento propio. Llegan `TransaccionEliminada` (fecha vieja) y `TransaccionRegistrada` (fecha nueva). Como las proyecciones **se recalculan**, cada una recalcula su mes y los dos resúmenes quedan bien aunque los eventos lleguen desordenados o repetidos.

Cada esquema vive en `contratos/eventos/<Evento>.v<N>.json`, y hay un **test de contrato** que valida productor y consumidores contra él.
