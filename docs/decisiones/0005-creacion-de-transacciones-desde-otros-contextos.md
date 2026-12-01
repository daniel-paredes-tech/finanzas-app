# 0005 — Creación de transacciones desde otros contextos

- **Estado:** pendiente (se decide antes de empezar la etapa 4)
- **Fecha:** — (abierto el 2026-12-01 en el cierre de la etapa 0)

## Contexto
La transacción (`TX#`) es del contexto **transacciones** y la regla general dice que solo el dueño escribe sus ítems (ADR 0001, `docs/modelo-datos.md`). Pero varios contextos necesitan **crear** transacciones:

| Contexto | Cuándo | Etapa |
|---|---|---|
| plantillas | "Un toque = movimiento registrado" | 4 |
| importacion | Cada fila del CSV, con ID por hash; además **lee** los `TX#` manuales para avisar de posibles duplicadas | 6 |
| recurrentes | El cron diario, con ID `REC-<id>-<YYYY-MM>` y `ultimoMesGenerado` en la **misma** `TransactWriteItems` (CLAUDE.md 3.5) | 7 |
| tickets | Al confirmar un ticket revisado | 8 |

CLAUDE.md 3.2 ("ningún contexto escribe ítems de otro") y 3.5 (recurrentes escribe el `TX#` en su transacción) se contradicen. Lo detectó el `revisor-arquitectura` al cerrar la etapa 0.

## Opciones a valorar
**A. Solo transacciones escribe `TX#`.** Los demás contextos piden la transacción y transacciones la crea:
- Recurrentes e importación: emiten un evento (p. ej. `TransaccionSolicitada`) con un **ID determinista**; un consumidor de transacciones la crea con `attribute_not_exists(PK)`, así que es naturalmente idempotente. Recurrentes marca `ultimoMesGenerado` de forma condicional **antes** de emitir (cambia CLAUDE.md 3.5).
- Plantillas y tickets: puede bastar con que el **frontend** llame a `POST /transacciones` con los datos de la plantilla o del ticket (sin acoplamiento entre contextos en el backend).
- Las posibles duplicadas de importación necesitan una proyección propia o que la detección la haga transacciones.
- Más puro y menos acoplado; más piezas (una Lambda consumidora) y consistencia eventual.

**B. Escritores autorizados.** `TX#` tiene un esquema de escritura publicado en `contratos/` y `docs/modelo-datos.md` lista a sus escritores (recurrentes, importacion, plantillas, tickets) con `origen`/`origenId`. Más simple y mantiene la `TransactWriteItems` de recurrentes; más acoplado (un cambio en `TX#` afecta a cinco contextos).

**Híbrido A/B**: a decidir según el caso.

## Decisión
— (pendiente)

## Consecuencias
— (pendiente). Sea cual sea, hay que actualizar CLAUDE.md 3.2 y 3.5, `docs/modelo-datos.md` (columna "Dueño" y reglas), `docs/eventos.md` si hay eventos nuevos, y las instrucciones del `revisor-arquitectura`.
