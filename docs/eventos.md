# Eventos de dominio

Bus `finanzas-eventos`, `source = finanzas.<contexto>`. Cada evento lleva en `detail`: `version`, `idEvento`, `ocurridoEn`, `correlationId`, `usuarioId` y los datos.

| Evento | Productor | Consumidores | Se emite cuando... |
|---|---|---|---|
| `TransaccionRegistrada` v1 | publicador-eventos | proyector-resumen, proyector-etiquetas | `INSERT` de un ítem `TX#` |
| `TransaccionModificada` v1 (con antes y después) | publicador-eventos | proyector-resumen, proyector-etiquetas | `MODIFY` de un ítem `TX#`: edición **sin** cambio de fecha |
| `TransaccionEliminada` v1 | publicador-eventos | proyector-resumen, proyector-etiquetas | `REMOVE` de un ítem `TX#` |
| `ResumenMensualRecalculado` v1 | publicador-eventos | alertas-presupuesto | `INSERT` o `MODIFY` de un ítem `SUMMARY#` |

**Cambio de fecha** (ADR 0002): no hay un evento propio. Llegan `TransaccionEliminada` (fecha vieja) y `TransaccionRegistrada` (fecha nueva). Como las proyecciones **se recalculan**, cada una recalcula su mes y los dos resúmenes quedan bien aunque los eventos lleguen desordenados o repetidos.

Cada esquema vive en `contratos/eventos/<Evento>.v<N>.json`, y hay un **test de contrato** que valida productor y consumidores contra él.
