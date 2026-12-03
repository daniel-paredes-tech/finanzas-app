# 0009: Concurrencia e idempotencia en la API

- **Estado:** aceptada
- **Fecha:** 2026-12-03

## Contexto
CLAUDE.md 3.4 y 3.5 piden bloqueo optimista (`ETag`/`If-Match`, 412) e idempotencia en los `POST` (`Idempotency-Key`, 24 h, 422). Al llevarlo a la API de transacciones quedaban detalles por decidir:
- El formato del `ETag` y qué hacer con un `If-Match` ausente o mal formado.
- Cómo distinguir "no existe" (404) de "versión distinta" (412) sin gastar una lectura extra.
- Cómo se forma la clave de idempotencia y durante cuánto tiempo se guarda la respuesta.
- Qué garantiza `attribute_not_exists(PK)` y qué no.

## Decisión
1. **`ETag` fuerte con la versión entre comillas** (`"3"`): `compartido/etag.py`.
2. **`If-Match`**, en este orden:
   - Sin la cabecera → **428 Precondition Required** (RFC 6585), para distinguirlo del 412.
   - `*`, ETags débiles (`W/"3"`) o listas → **400**: `*` se saltaría el bloqueo, e `If-Match` exige comparación fuerte.
   - Versión que no es la actual → **412**. Transacción que no existe → **404**.
3. **404 frente a 412 con una sola escritura**: las escrituras condicionales usan `ReturnValuesOnConditionCheckFailure=ALL_OLD`. Si la condición falla y DynamoDB devuelve el ítem, existía con otra versión (412); si no lo devuelve, no existía (404). En `TransactWriteItems` (cambio de fecha), `CancellationReasons` trae un motivo por operación, en orden: el del `Delete` da 404/412 y el del `Put` da 409.
4. **Editar lee antes de escribir** (para conservar `creado_en` y `origen`, y conocer la fecha). Si la versión leída no coincide, responde 412 **sin escribir**. La escritura sigue siendo condicional: si otro dispositivo guarda entre la lectura y la escritura, también da 412. Eliminar no lee: la propia escritura distingue 404 de 412.
5. **Edición = `PutItem` del ítem completo** con `version = :esperada`, no un `UpdateItem` de algunos atributos. Así, un ítem leído en una `schemaVersion` antigua se guarda entero en la actual, sin quedar mezcla de dos versiones (ADR 0006).
6. **Idempotencia del `POST` con Powertools** (`idempotent_function`) sobre `finanzas-idempotencia`:
   - Clave = `[usuario, Idempotency-Key]`: la misma clave de dos personas no choca.
   - Validación = el cuerpo: la misma clave con otro cuerpo → **422**.
   - **`expires_after_seconds = 86400`** (24 h). El valor por defecto de Powertools es 1 h (comprobado en su código, versión 3.41.0); un test comprueba la caducidad que queda guardada.
   - Lo que se guarda es el JSON de la transacción. Las excepciones **no se guardan**: tras un 400 o un 409, se puede corregir y reintentar con la misma clave.
   - Otra petición en curso con la misma clave → **409** (`peticion-en-curso`).
7. **La métrica `TransaccionesRegistradas` se emite dentro de la función idempotente**: una repetición devuelve la respuesta guardada sin volver a contar.
8. **Reintentos internos de boto3** (revisión de arquitectura de la etapa 2). botocore reintenta un `PutItem` si se pierde la respuesta, aunque DynamoDB ya lo haya aplicado; el reintento choca con su propia condición. Si la condición falla y el ítem que devuelve `ALL_OLD` es **exactamente** el que se quería escribir (mismo contenido, `version`, `creadoEn` y `actualizadoEn`), no es un conflicto: es nuestra escritura anterior y se trata como éxito. Vale para crear y para editar sin cambiar la fecha. `TransactWriteItems` (mover) no lo necesita: botocore le pone un `ClientRequestToken` y DynamoDB descarta la repetición.
9. **`TransactionConflict`** (otra escritura en curso sobre el mismo ítem, que DynamoDB rechaza en vez de esperar) → **412**: alguien está cambiando el ítem; el cliente relee y reintenta. Al crear → 409.

## Alternativas descartadas
- **`If-Match` opcional** (sin él, "gana la última escritura"): un cliente olvidadizo pisaría los cambios de otro dispositivo en silencio.
- **412 también cuando falta `If-Match`**: mezcla "te has olvidado de la cabecera" con "otro ha cambiado el recurso", que el cliente resuelve de forma distinta.
- **ETag como hash del contenido**: obliga a calcularlo en cada lectura y no aporta nada frente a `version`, que ya cambia en cada edición.
- **Leer siempre antes de escribir para distinguir 404 de 412**: una lectura más por operación y una ventana de carrera entre la lectura y la escritura.
- **Idempotencia con `@idempotent` sobre todo el handler**: haría idempotentes también los `GET`, `PUT` y `DELETE`, y la clave saldría del evento completo (con cabeceras que cambian en cada reintento).
- **Solo `attribute_not_exists(PK)`, sin Powertools**: un reintento de un alta correcta daría 409 en lugar de la respuesta original, y no se detectaría una clave reutilizada con otro cuerpo.

## Consecuencias
- **Repetir una petición que ya se aplicó** (p. ej. el cliente no recibió la respuesta):
  - `POST` con la misma `Idempotency-Key`: la respuesta guardada (24 h).
  - `POST` con otra clave y **exactamente** el mismo contenido en el mismo segundo: 201, porque es indistinguible de un reintento de boto3 (decisión 8). Con cualquier diferencia, 409.
  - `PUT` repetido: **412**, porque la versión ya subió. `DELETE` repetido: **404**. El cliente (etapa 4), ante un 412 o un 404 tras un reintento, debe releer con `GET` y comparar antes de mostrar un error: si lo que hay es lo que quería, la operación salió bien.
- **Límite conocido:** `attribute_not_exists(PK)` garantiza que no se repite la pareja (fecha, `id`), pero no el `id` en **otra** fecha. Lo cubren dos cosas: el `id` es un UUID v4 que genera el cliente, y durante 24 h un reintento con otro cuerpo da 422. Garantizarlo del todo exigiría un ítem de "reserva de id" en cada alta (más escrituras y más complejidad); no compensa ahora.
- `finanzas-idempotencia` guarda durante 24 h respuestas con importes: `borrar-usuario.sh` (etapa 9) tendrá que tenerlo en cuenta (ya anotado en `docs/estado.md`).
- El cliente (etapa 4) debe guardar el `ETag` de cada transacción, enviar `If-Match` en `PUT`/`DELETE`, generar una `Idempotency-Key` nueva por alta y reutilizarla en sus reintentos.
- La regla de 428/412/400 se reutilizará en plantillas y presupuestos (`compartido/etag.py`).
