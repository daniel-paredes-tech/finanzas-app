# 0018: Contador de usos de las plantillas

- **Estado:** aceptada e implementada (etapa 6, bloque C)
- **Fecha:** 2026-12-06
- **Decidida por:** Claude, con la aprobación del usuario (decisión D2 del plan de la etapa 5)

## Contexto
`docs/modelo-datos.md` y el ADR 0012 anunciaban un atributo `usos` en las plantillas para ordenarlas por las más usadas. Plantillas no se entera de los registros (ADR 0005: el frontend llama a `POST /v1/transacciones` con `origen = PLANTILLA`), así que el contador tiene que salir de los eventos de transacción.

La revisión de arquitectura de la etapa 4 (R5) señaló tres problemas de la idea original (`ADD usos :1` en el ítem `TEMPLATE#`):
1. Es una **proyección incrementada**, y CLAUDE.md 3.5 dice que las proyecciones se **recalculan, nunca se incrementan**: un evento repetido sumaría dos veces.
2. No bajaría al borrar la transacción.
3. `guardar_edicion` escribe el `TEMPLATE#` completo con `PutItem`: un `usos` sumado entre la lectura y la escritura se perdería.

Además, los eventos pueden llegar **desordenados**. Mover una transacción de fecha emite `TransaccionEliminada` (versión `v`) y `TransaccionRegistrada` (versión `v + 1`) del mismo `id`, en cualquier orden.

## Decisión
Se sigue el mismo patrón que el modelo de lectura de informes (ADR 0017): **marcas por transacción y un contador recalculado**.

1. **Una marca por transacción registrada desde una plantilla:** `PK = USER#<sub>`, `SK = USOPLANTILLA#<idPlantilla>#<idTransaccion>`, con `versionTx` (la `version` de la transacción en el evento).
   - `TransaccionRegistrada` con `origen = PLANTILLA`: `Put` de la marca con la condición `attribute_not_exists(PK) OR versionTx < :v`.
   - `TransaccionEliminada` con `origen = PLANTILLA`: `Put` de una **lápida** (`eliminada = true`, `expiraEn` a 30 días) con la condición `attribute_not_exists(PK) OR versionTx <= :v`. Una `TransaccionRegistrada` atrasada de la misma versión o anterior ya no la resucita.
   - `TransaccionModificada`: no hace nada, porque `origen` y `origenId` no se editan (ADR 0005).
   - Si la condición falla, el evento es repetido o atrasado: se da por procesado sin más efectos. El consumidor es **naturalmente idempotente**, sin ítems `EVENTO#`.
2. **El contador se recalcula:** `SK = CONTEOUSOS#<idPlantilla>`, con `usos`, `version` y `recalculadoEn`. Tras cambiar una marca:
   - se lee el contador (su `version`);
   - se cuentan las marcas vivas de la plantilla (`Query` con `begins_with(SK, "USOPLANTILLA#<id>#")`, `Select = COUNT` y un filtro que excluye las lápidas);
   - se escribe el contador con `version = :leida` (o `attribute_not_exists`), reintentando ante un conflicto. Así dos recálculos a la vez no se pisan.
3. **El ítem `TEMPLATE#` no cambia** y no lleva `usos`: el `PutItem` de la edición no puede pisar el contador, y no hace falta un upcaster.
4. El listado (`GET /v1/plantillas`) lee también los `CONTEOUSOS#` (otra `Query`) y los une por `idPlantilla`; sin contador, `usos = 0`.
5. Borrar una plantilla no borra sus marcas ni su contador: quedan huérfanos y no se muestran. Los borra `borrar-usuario.sh` (etapa 9) con el resto de ítems del usuario.
6. Lambda `finanzas-contador-usos-plantillas` (contexto plantillas, disparador evento), con una regla de EventBridge que solo deja pasar los eventos con `detail.origen = PLANTILLA`.

## Alternativas descartadas
- **`ADD usos :delta` deduplicado con `EVENTO#`** en una `TransactWriteItems` (lo que se propuso al aprobar el plan): es correcto, porque la suma es conmutativa y la deduplicación evita contar dos veces. Pero sigue siendo una proyección incrementada, que CLAUDE.md 3.5 prohíbe sin excepciones, y un error de lógica solo se arreglaría con una migración, no recalculando.
- **`ADD usos :1` en el `TEMPLATE#`:** los tres problemas del contexto.
- **Contar en cada listado** (sin contador): una `Query` por plantilla, hasta 30 por listado, o leer todas las marcas del usuario, que crecen sin límite.
- **Marca con la fecha en la clave** (`USOPLANTILLA#<id>#<fecha>#<idTx>`): un movimiento de fecha deja dos marcas distintas, y la eliminada atrasada no se puede comparar con la registrada nueva.

## Consecuencias
- Se aplica el mismo patrón (copia condicional por `versionTx`, lápidas con TTL y recálculo con bloqueo optimista) en informes y en plantillas: se aprende una vez y se prueba con la misma batería.
- Cada uso cuesta un `Put` de la marca, una `Query` con `COUNT` y un `Put` del contador. Con el uso previsto, es irrelevante.
- Las lápidas caducan a los 30 días. Un evento atrasado más de 30 días (p. ej. un mensaje reprocesado a mano desde una DLQ) podría resucitar una marca: no se reprocesan mensajes de más de 30 días sin revisarlos.
- El rol de la Lambda necesita `LeadingKeys` `USER#*` en `finanzas-datos` y solo las acciones `GetItem`, `PutItem` y `Query`. Que solo toque `USOPLANTILLA#` y `CONTEOUSOS#` lo garantiza el código, con un test (como en el ADR 0012).

## Implementación (etapa 6, 07/12/2026)
- **Decisión C1 del usuario:** `usos` se **muestra** ("usada N veces") pero **no cambia el orden**, que sigue siendo `orden` (ADR 0012): los botones de registro rápido no se mueven solos.
- `usos` solo va en el listado (`GET /v1/plantillas`), opcional en el esquema `Plantilla`: así `GET`, `POST` y `PUT` de una plantilla no dependen del contador.
- El listado con usos es un caso de uso propio (`ListarPlantillasConUsos`) que compone `ListarPlantillas` con los contadores: `ListarPlantillas` no cambia.
- Plantillas tiene su propio lector de eventos (`entrada/eventos_de_uso.py`): ignora sin error otro origen y `TransaccionModificada` (la regla de EventBridge ya los filtra; es la defensa en profundidad).
- La regla usa el patrón `infra/eventos/patron-usos-plantillas.json`, que filtra por `detail.transaccion.origen = PLANTILLA`.

