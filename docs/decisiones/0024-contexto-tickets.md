# 0024: Contexto tickets

- **Estado:** aceptada e implementada (etapa 8)
- **Fecha:** 2026-12-10
- **Decidida por:** Claude, con la aprobación del usuario (decisión D2 del plan de la etapa 8 y los cuatro ajustes del contrato del 10/12/2026: descartar con `DELETE`, el mismo id para ticket y transacción, la lista sin filtro y el cupo con 429 por día UTC)

## Contexto
`docs/producto.md` (11) pide registrar un gasto desde la foto de un ticket, que la persona confirma antes de guardar. El ADR 0005 fijó que **solo transacciones escribe `TX#`** y que lo que inicia una persona en la web lo compone el frontend con `POST /v1/transacciones`, pero dejó abierto cómo se marca un ticket como confirmado. Faltaba decidir el ciclo de vida del ticket, cómo llega la foto, cuántas se admiten y cómo se evita registrar dos veces el mismo ticket. La lectura con IA está en el ADR 0025.

## Decisión

### 1. El ticket y sus estados
```
PROCESANDO ──leido──► PENDIENTE ──confirmar──► CONFIRMADO
    │                                              ▲
    └──fallido──► FALLIDO ──────confirmar──────────┘
```
- Ítem `RECEIPT#<id>` en la partición del usuario (`docs/modelo-datos.md`): `estado`, `datosExtraidos` (fecha, importe, categoría, método y comercio, cada uno opcional), `version` y `expiraEn` (30 días, como la foto). La clave de la foto **no se guarda**: es `<sub>/<id>.jpg`.
- Todas las transiciones se guardan con la condición de la versión leída: dos escrituras a la vez no se pisan.
- Se puede **confirmar desde cualquier estado abierto**: también desde `FALLIDO` (la persona lo rellenó a mano) o `PROCESANDO`. La transacción ya existe, así que el ticket tiene que acabar confirmado. `CONFIRMADO` es definitivo: una lectura que llega tarde se descarta.
- No hay estado `DESCARTADO`: descartar **borra** el ticket y su foto (punto 4).

### 2. La foto: presigned POST directa a S3
- `POST /v1/tickets/url-subida` crea el ticket en `PROCESANDO` y devuelve una **presigned POST** que fija la clave exacta (`<sub>/<id>.jpg`), el tipo (`image/jpeg`) y el tamaño (`content-length-range` de 1 a 2 MB). Una presigned PUT no puede limitar el tamaño. La URL vale 5 minutos.
- El navegador **comprime la foto** antes de subirla (1.600 px por el lado largo, JPEG 0,8) y, al volver a codificarla desde un canvas, **quita los metadatos EXIF** (ubicación GPS incluida).
- Bucket privado `finanzas-tickets-340cec2e`: sin acceso público, SSE-S3, solo TLS, CORS solo `POST` desde la web, y ciclo de vida de **30 días**.
  - **Cambio (mantenimiento 01, 13/12/2026; revisión de seguridad de la etapa 8, R2):** el procesador **borra la foto en cuanto la ha leído**, después de la transición a `PENDIENTE` o `FALLIDO` (o si ganó el cambio de la persona). Nadie la vuelve a usar (no hay vista previa). Si algo falla antes de la transición, la foto se queda para el reintento; los 30 días del ciclo de vida son la red de seguridad.
- La notificación del bucket va a una **cola SQS**, no a la Lambda directamente: así el mapeo de la cola limita la concurrencia del procesador (ADR 0025, D1).

### 3. Confirmar: el cliente registra y el ticket se confirma por evento (D2)
- El frontend llama a `POST /v1/transacciones` con `origen = TICKET`, `origenId` = el id del ticket **y el mismo id para la transacción**. La API lo exige (`id = origenId`, si no, 400).
- **Por qué el mismo id:** confirmar dos veces el mismo ticket, desde el móvil y el ordenador a la vez, da **409**, que el formulario ya trata como hecho. La transacción de un ticket se crea junto a la guarda `TXID#<id>` del ADR 0020 (en la misma `TransactWriteItems`): la guarda no lleva la fecha, así que también choca una segunda confirmación **con otra fecha**, o tras mover o borrar el movimiento. Al principio solo se contaba con el `attribute_not_exists` del `TX#`, que lleva la fecha en la SK: la revisión de arquitectura del cierre (B1) lo detectó y se corrigió con tests que lo reproducen.
- `finanzas-tickets-eventos` consume `TransaccionRegistrada` con `origen = TICKET` (regla de EventBridge) y pasa el ticket a `CONFIRMADO`. Es naturalmente idempotente: un evento repetido encuentra el ticket ya confirmado y no hace nada. Si el procesador escribe a la vez, reintenta hasta 3 veces releyendo.
- No hay ruta `POST /v1/tickets/{id}/confirmar` (la que preveía `docs/api.md`).

### 4. Descartar: `DELETE` con `If-Match`
`DELETE /v1/tickets/{id}` borra el ticket (condicional a la versión: 412 si ha cambiado, 428 sin cabecera) y después su foto. Si borrar la foto fallara, el ciclo de vida la borra a los 30 días, y una foto sin ticket que llegue a procesarse también se borra. El movimiento registrado con el ticket, si lo hay, no cambia.

### 5. La lista y el cupo
- `GET /v1/tickets` devuelve siempre los **abiertos** (`PROCESANDO`, `PENDIENTE`, `FALLIDO`), los más recientes primero, como mucho 100 con `truncado`. Sin filtro por estado: es lo que necesita la pantalla.
- **10 fotos por persona y día UTC** (`RECEIPTQUOTA#<día>`, contador con TTL de 2 días). El ticket y su foto del cupo se crean **juntos** (`TransactWriteItems`): un id repetido no gasta cupo y sin cupo no se crea el ticket. La undécima da **429 `cupo-agotado`** con `Retry-After`, igual que el cupo general del ADR 0019 (día UTC por coherencia con él).
- `POST url-subida` con `Idempotency-Key` (prefijo `tickets-api.url`): repetirla devuelve la misma URL sin gastar otra foto.

## Alternativas descartadas
- **Ruta propia para confirmar** (`POST /v1/tickets/{id}/confirmar`): dos escrituras de contextos distintos que tendrían que ir a la par (la transacción y el ticket), o tickets escribiendo `TX#`, que el ADR 0005 prohíbe.
- **Un id nuevo para la transacción**: confirmar desde dos dispositivos crearía dos movimientos; evitarlo exigiría consultar las transacciones por `origenId`.
- **`POST /v1/tickets/{id}/descartar` y estado `DESCARTADO`**: la foto se quedaría 30 días sin motivo. Un `DELETE` cumple las reglas de la API (`If-Match`, 412, 428) sin `Idempotency-Key` y borra antes la foto.
- **Presigned PUT**: no limita el tamaño ni fija el tipo.
- **Notificación de S3 directa a la Lambda** (como la importación): la concurrencia del procesador no se podría limitar sin reservarla (ADR 0025).
- **Vista previa de la foto en la web**: exigiría `blob:` en `img-src` de la CSP y no ayuda a revisar los datos.
- **Consentimiento guardado en el dispositivo**: en el dispositivo solo se guarda el tema (ADR 0013). Un aviso fijo junto al botón informa cada vez.

## Consecuencias
- Nuevo bucket, dos colas (subidas y fallidos), tres Lambdas (`finanzas-tickets-api`, `finanzas-procesador-tickets`, `finanzas-tickets-eventos`), una regla de EventBridge y la CSP de CloudFront con el bucket en `connect-src`. Todo en `docs/registro-recursos.md`.
- La acción de Budgets cubre los tres roles nuevos (ADR 0019). `apagar-app.sh` para el mapeo de la cola de fotos.
- Una foto que no se pudo procesar tras 3 intentos acaba en `finanzas-tickets-fallidos` y su ticket se queda en `PROCESANDO` (la web lo muestra como "leyendo…" sin botones). **Limitación conocida:** no tiene salida desde la web; valorar un plazo (`procesandoDesde`) tras el que se pueda descartar, como la importación (Arch R4 de la etapa 6).
- Si se borra la transacción de un ticket, el ticket sigue `CONFIRMADO` (y caduca a los 30 días), y **no se puede volver a confirmar** (la guarda sigue): se registra a mano.
- `borrar-usuario.sh` (etapa 9) debe borrar también los objetos `<sub>/` del bucket de tickets.

## Implementación (etapa 8, 10/12/2026)
- Contrato: `contratos/api/openapi.yaml` (4 rutas, `TICKET` en `OrigenEntrada`). Código: `backend/contextos/tickets/` y `frontend/src/tickets/`.
- Prueba de extremo a extremo `scripts/probar-tickets.sh`: 0 fallos (idempotencia, 412, 428, aislamiento A/B, S3 rechaza 2,2 MB, confirmación por evento en 4 s, 409 al confirmar otra vez, 429 con `Retry-After`, logs sin datos personales). Prueba real desde el móvil con un ticket de verdad: correcta.

## Mantenimiento 01 (13/12/2026)
- **Plazo de procesado (B2; revisión de arquitectura de la etapa 8, R11).** Un ticket que sigue `PROCESANDO` 30 minutos después de crearse (5 de la URL + 3 entregas de 6 de la cola + margen) se **muestra** `FALLIDO` con `motivo: PLAZO_AGOTADO` (`Ticket.estado_visible`, en el dominio; lo aplica la representación de la API). No se escribe nada: si la lectura termina después, el ticket pasa a `PENDIENTE` como siempre. Descartado: un proceso programado que los pase a `FALLIDO` (otra Lambda, schedule y rol) y escribir la transición en un `GET` (efectos secundarios y carreras con el procesador).
- **En la web**, a los 20 s (la IA tarda unos segundos) un ticket que sigue `PROCESANDO` ofrece "Rellenar a mano" y "Descartar": confirmar desde `PROCESANDO` ya estaba permitido.
- **La foto se borra en cuanto se ha leído** (B1), y también si el procesador la encuentra con el ticket ya leído o rellenado a mano.
