# 0005: Creación de transacciones desde otros contextos

- **Estado:** aceptada
- **Fecha:** 2026-12-06 (abierto el 2026-12-01 en el cierre de la etapa 0)
- **Decidida por:** Claude, con la aprobación del usuario ("haz lo que creas mejor")

## Contexto
La transacción (`TX#`) es del contexto **transacciones**, y la regla general dice que solo el dueño escribe sus ítems (ADR 0001, `docs/modelo-datos.md`). Pero varios contextos necesitan **crear** transacciones:

| Contexto | Cuándo | Etapa |
|---|---|---|
| plantillas | "Un toque = movimiento registrado" | 4 |
| importacion | Cada fila del CSV, con ID por hash; además quiere avisar de posibles duplicadas con los movimientos manuales | 6 |
| recurrentes | El cron diario, con ID `REC-<id>-<YYYY-MM>` y la marca `ultimoMesGenerado` | 7 |
| tickets | Al confirmar un ticket revisado | 8 |

CLAUDE.md 3.2 ("ningún contexto escribe ítems de otro") y 3.5 (recurrentes escribía el `TX#` en su propia `TransactWriteItems`) se contradecían. Lo detectó el `revisor-arquitectura` al cerrar la etapa 0.

## Decisión
**Solo el contexto transacciones escribe `TX#`. Los demás contextos piden transacciones; nunca las escriben.** Hay dos formas de pedirlas, según quién inicia la creación:

1. **La inicia una persona en la web (plantillas, tickets): el frontend compone la petición.**
   - El frontend lee la plantilla (o el ticket revisado) y llama a `POST /v1/transacciones` con los datos, `origen` (`PLANTILLA`, `TICKET`) y `origenId` (el ID de la plantilla o del ticket).
   - En el backend no hay ninguna relación entre contextos: el frontend ya conoce las dos APIs.
   - La ruta `POST /v1/plantillas/{id}/registrar` **desaparece**.
   - La idempotencia es la de cualquier alta: `id` UUID v4 generado por el cliente con `attribute_not_exists(PK)` e `Idempotency-Key` (CLAUDE.md 3.5).
   - `origenId` es informativo: transacciones no comprueba que la plantilla exista, porque no puede leer ítems de plantillas.

2. **La inicia el sistema (recurrentes, importacion): un evento de solicitud.**
   - El contexto solicitante escribe **solo en su tabla** un ítem propio del que nace la solicitud (recurrentes: la marca `ultimoMesGenerado` en `REC#`, con su condición; importacion: lo que decida su ADR en la etapa 6).
   - El `publicador-eventos` traduce esa escritura en un evento `TransaccionSolicitada` (outbox por Streams, CLAUDE.md 3.2): no hay "marqué pero no pedí".
   - El evento lleva un **ID de transacción determinista** (`REC-<idRecurrente>-<YYYY-MM>`, hash de la fila del CSV).
   - Un consumidor del contexto transacciones crea el `TX#` con `attribute_not_exists(PK)`: es **naturalmente idempotente**. Si el evento llega dos veces, la segunda escritura falla la condición y se da por hecha.

3. **La API solo acepta los orígenes que puede iniciar una persona:** `MANUAL` y `PLANTILLA` (y `TICKET` en la etapa 8). `RECURRENTE` e `IMPORTACION` dan **400** en la API: solo los usa el consumidor de eventos. Así un cliente no puede hacerse pasar por el sistema.

4. **`origen` y `origenId` no se editan.** Un `PUT` los conserva, igual que el `id`.

## Alternativas descartadas
- **B. Escritores autorizados:** `TX#` con un esquema de escritura publicado y una lista de contextos que pueden escribirlo. Es más simple hoy y mantiene la `TransactWriteItems` de recurrentes, pero cinco contextos conocerían la estructura de `TX#` y sus reglas (validación, `schemaVersion`, upcasters): cualquier cambio en la transacción obligaría a tocarlos todos. Rompe la regla que más protege el bajo acoplamiento.
- **Híbrido (A para unos, B para otros):** deja la regla con excepciones, que es justo lo que el revisor no puede comprobar de forma mecánica.
- **Llamada síncrona entre contextos** (la Lambda de plantillas invoca a la de transacciones): acopla en tiempo de ejecución y CLAUDE.md 3.2 lo prohíbe.

## Consecuencias
- La regla "solo el dueño escribe" queda **sin excepciones** para `TX#`. CLAUDE.md 3.2 y 3.5 y `docs/modelo-datos.md` se actualizan.
- **Consistencia eventual** en recurrentes e importación: la transacción aparece unos segundos después de la marca. Es aceptable en procesos que nadie mira en tiempo real.
- **Una Lambda más** en el contexto transacciones (consumidora de `TransaccionSolicitada`), con su cola de mensajes fallidos. Se crea en la etapa en que llegue el primer solicitante por eventos (6 o 7).
- **Recurrentes** ya no escribe el `TX#` en su `TransactWriteItems`: marca `ultimoMesGenerado` con `attribute_not_exists(ultimoMesGenerado) OR ultimoMesGenerado <> :mes`, y de esa escritura sale el evento. Cambiar `diaDelMes` a mitad de mes sigue sin duplicar: la marca lo impide y, aunque el evento se repita, el ID determinista también.
- El **filtro del mapeo de Streams** del publicador (etapa 5) tendrá que ampliarse a los ítems que originan solicitudes (`REC#` en la etapa 7, lo que corresponda en la 6).
- **Posibles duplicadas de importación:** importacion no puede leer los `TX#` manuales. Opciones para su ADR de la etapa 6: una proyección propia alimentada por `TransaccionRegistrada` (fecha, importe y origen) o que el consumidor de transacciones detecte la coincidencia y lo comunique con un evento.
- **Contador `usos` de las plantillas:** como plantillas no se entera de los registros, se mantiene en la etapa 5 con un consumidor de `TransaccionRegistrada` con `origen = PLANTILLA` (deduplicado por `idEvento`). Hasta entonces las plantillas se ordenan por `orden`.
- **Tickets (etapa 8, decidido en el ADR 0024):** el ticket se marca como confirmado **consumiendo `TransaccionRegistrada` con `origen = TICKET`**, sin ruta propia. La transacción lleva **el id del ticket** (`id = origenId`, lo exige la API): confirmarlo dos veces da 409 y no duplica. La API admite ahora `MANUAL`, `PLANTILLA` y `TICKET`.
- Se actualizan `docs/api.md` (sin `/registrar`, `origen` en el alta), `docs/eventos.md` (`TransaccionSolicitada`), `docs/arquitectura.md` (la Lambda consumidora) y `docs/etapas.md` (etapas 6 y 7). El `revisor-arquitectura` ya comprueba la propiedad con la columna "Dueño" de `docs/modelo-datos.md`, así que sus instrucciones no cambian.

## Enmienda (mejora 04, 17/12/2026): la condición de la marca de recurrentes usa `<`
Estado: **aceptada** (17/12/2026), auditoría H-08. Corrige la condición de la viñeta "Recurrentes" de las consecuencias.

- **Qué cambia:** la marca no se escribe con `ultimoMesGenerado <> :mes`, sino con `attribute_not_exists(ultimoMesGenerado) OR ultimoMesGenerado < :mes`, como decidió el **ADR 0023** (contexto recurrentes) y como hace el código (`backend/contextos/recurrentes/infraestructura/generacion_dynamodb.py:46`). Manda el ADR 0023; esta nota solo alinea el texto.
- **Por qué `<` y no `<>`** (ADR 0023, línea 39): con `<>`, una invocación manual con un mes **anterior** bajaría la marca y generaría un mes viejo. Con `<`, la marca solo avanza. Los meses tienen formato `YYYY-MM`, así que se comparan bien como texto.
- **Lo que no cambia:** solo transacciones escribe `TX#`; la solicitud sale de la marca por el outbox; cambiar `diaDelMes` a mitad de mes no duplica.
- **Alternativas descartadas:** dejar `<>` en el texto (el ADR contradiría al código y al ADR 0023, justo lo que CLAUDE.md 3.3 pide evitar); reescribir la viñeta original (se pierde el rastro de lo que se decidió en su día).
- **Consecuencias:** ninguna en el código ni en AWS.
