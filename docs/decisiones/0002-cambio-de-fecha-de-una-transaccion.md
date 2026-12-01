# 0002 — Cambio de fecha de una transacción

- **Estado:** aceptada
- **Fecha:** 2026-11-30

## Contexto
La SK de una transacción es `TX#<YYYY-MM-DD>#<id>` para poder listar un mes con un `Query` por prefijo (`begins_with(SK, "TX#2026-11")`). Pero en DynamoDB no se puede cambiar la clave de un ítem: editar la fecha no es un `UpdateItem`. Además, el stream no emite un `MODIFY`, sino un `REMOVE` y un `INSERT`, así que `TransaccionModificada` con "antes/después" nunca saldría sola en ese caso.

## Decisión
Cambiar la fecha = **mover** el ítem con una sola `TransactWriteItems`:
- `Delete` del ítem viejo con `ConditionExpression: version = :esperada` (bloqueo optimista).
- `Put` del ítem nuevo con `attribute_not_exists(PK)`, la misma `id` y `version` + 1.

El publicador traduce el `REMOVE` a `TransaccionEliminada` y el `INSERT` a `TransaccionRegistrada`. `TransaccionModificada` se emite solo en ediciones que no cambian la fecha. La API responde con `Location` (la ruta nueva) y el `ETag` nuevo.

## Alternativas descartadas
- **SK `TX#<id>` y la fecha en GSI1**: la edición sería un `UpdateItem` normal, pero listar el mes pasaría a depender de un índice con consistencia eventual, y el GSI1 se compartiría con los recurrentes (más sobrecarga de claves que explicar).
- **Prohibir cambiar la fecha** (borrar y crear desde el cliente): peor experiencia y dos peticiones que pueden quedarse a medias.

## Consecuencias
- Las proyecciones ya se **recalculan**, así que cada evento recalcula su mes y los dos resúmenes quedan bien, aunque los eventos lleguen desordenados o repetidos.
- La transacción conserva su `id`; solo cambia su ruta en la API.
- Las transacciones de DynamoDB consumen el doble de capacidad de escritura: con tráfico mínimo y modo bajo demanda, es irrelevante.
- Hay que probar el caso en la etapa 2 (mover sin duplicar) y en la etapa 5 (ambos resúmenes actualizados).
