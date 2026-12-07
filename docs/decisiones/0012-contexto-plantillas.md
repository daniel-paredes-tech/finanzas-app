# 0012: Contexto plantillas

- **Estado:** aceptada
- **Fecha:** 2026-12-06
- **Decidida por:** Claude, con la aprobación del usuario

## Contexto
La etapa 4 trae el "registro en 5 segundos" (docs/producto.md, 2): plantillas de movimientos frecuentes que se registran con un toque. El ADR 0005 ya decidió que registrar desde una plantilla lo compone el cliente con `POST /v1/transacciones` y `origen = PLANTILLA`, así que el contexto **plantillas** solo gestiona las plantillas (crear, ver, editar, borrar y listar).

Quedaban por decidir:
- qué comparte con transacciones, si los contextos no pueden importarse;
- qué campos tiene una plantilla;
- cómo se limita cuántas tiene cada persona;
- cómo se ordenan, ya que el contador `usos` del modelo de datos necesita saber cuándo se registra una transacción desde una plantilla.

## Decisión
1. **Lo técnico se comparte; las reglas de negocio se copian.**
   - A `compartido/` van las piezas técnicas del borde HTTP:
     - `peticion_http.py`: cabeceras, `Idempotency-Key`, `If-Match`, cuerpo JSON de 16 KB como máximo y campos que faltan o sobran.
     - `texto.py`: texto sin caracteres de control ni bidi.
     - No es negocio, y un arreglo de seguridad llega así a todas las APIs a la vez.
   - Los **catálogos** (tipo, categorías por tipo, método de pago, naturaleza) y la **normalización de etiquetas** se **copian** en `plantillas/dominio/`. Son reglas de negocio: en `compartido/` crearían acoplamiento entre contextos (CLAUDE.md 3.2).
   - **Dos tests impiden que las copias se separen:**
     - `test_listas_del_dominio.py` compara los catálogos de los dos contextos con `openapi.yaml`.
     - `test_etiquetas_iguales.py` pasa la misma batería de entradas por las dos normalizaciones y exige el mismo resultado.
2. **Campos:**
   - `nombre`: de 1 a 40 caracteres tras quitar los espacios de los lados, en una sola línea, sin control ni bidi.
   - `tipo`, `categoria`, `naturalezaGasto` y `etiquetas`: con las mismas reglas que una transacción.
   - `importeCentimos` y `metodoPago`, **opcionales**:
     - Sin importe, el toque abre el formulario con lo demás relleno (p. ej. "Súper", que nunca cuesta lo mismo).
     - Sin método, el cliente usa el último método empleado.
   - `orden`: de 0 a 999, 0 por defecto.
   - Sin fecha ni nota: la fecha es la del día del registro.
3. **Como mucho 30 plantillas por persona, con un límite blando.**
   - `CrearPlantilla` lee las que hay (como mucho 30) y, si ya tiene 30, responde **409** `limite-alcanzado`.
   - Dos altas a la vez desde dos dispositivos podrían dejar alguna más. Se acepta: es una protección contra el abuso y el coste, no una regla contable.
   - El listado lee como mucho **40** (`TOPE_DE_LECTURA`), así que las que pasen de 30 se siguen viendo y se pueden borrar. El contrato dice `maxItems: 40`.
   - Si la plantilla que se crea ya existe (un reintento de la número 30), decide el repositorio (reintento o 409 `conflicto`), no el límite.
   - El error del límite no se guarda en la idempotencia: tras borrar una, la misma `Idempotency-Key` funciona.
4. **Orden:** por `orden` y, a igual orden, por nombre sin distinguir mayúsculas; el `id` desempata. **`usos` no existe todavía**: plantillas no se entera de los registros (ADR 0005). Llega en la etapa 6 con un consumidor de `TransaccionRegistrada` y `TransaccionEliminada` con `origen = PLANTILLA` (ADR 0018, que sustituye la deduplicación por `idEvento` por marcas con `versionTx` y un contador recalculado).
5. **Lo demás, igual que transacciones** (ADR 0008 y 0009):
   - `id` UUID v4 del cliente con `attribute_not_exists(PK)`.
   - `Idempotency-Key` en el `POST`, con el prefijo fijo `plantillas-api.crear` y 24 h.
   - `ETag`/`If-Match` con 412 y 428, y `ALL_OLD` para distinguir el 404 del 412.
   - `PutItem` completo al editar, y el reintento propio reconocido.
   - `schemaVersion` 1 con su cadena de upcasters.
   - Logs sin nombres, importes ni tokens.
   - Borrar una plantilla no cambia las transacciones registradas con ella: su `origenId` queda como dato histórico.
6. **El `Logger`, el `Tracer` y `Metrics` llevan `service="plantillas"` en el código.** Los dos handlers comparten la sesión de pytest, y con el nombre por variable de entorno los dos loggers serían el mismo `logging.getLogger`.

## Alternativas descartadas
- **Catálogos y etiquetas en `compartido/`:** una sola copia, pero `compartido/` dejaría de ser "sin negocio" y un cambio de categorías tocaría a la vez a todos los contextos que la usan. Con la copia y sus tests, el cambio se hace a propósito en cada contexto, y el test avisa si se olvida uno.
- **Límite estricto con un contador** (`TransactWriteItems` que crea la plantilla y suma 1 a un ítem `TEMPLATECOUNT` con la condición `< 30`, y lo mismo al borrar): exacto, pero duplica las escrituras de cada alta y baja y añade un ítem que hay que mantener coherente para siempre. No compensa para un límite contra el abuso.
- **`importeCentimos` obligatorio:** más simple, pero obliga a crear una plantilla por importe para los gastos que varían.
- **`POST /v1/plantillas/{id}/registrar`:** descartado en el ADR 0005.

## Consecuencias
- Hay **tres copias** de las mismas listas: transacciones, plantillas y `openapi.yaml`. Añadir una categoría obliga a tocar las tres, y los tests lo exigen.
- `docs/modelo-datos.md` refleja los atributos reales de `TEMPLATE#`. ~~`usos` se añadirá en la etapa 5 con un upcaster que lo ponga a 0.~~ **Superado por el ADR 0018** (2026-12-06): `usos` va en un ítem aparte (`CONTEOUSOS#`), recalculado, y el `TEMPLATE#` no cambia.
- **ADR 0005 garantizado por el código, no por IAM** (revisión de seguridad de la etapa 4, R6): `LeadingKeys` solo limita la PK, así que el rol de plantillas podría escribir un `TX#` bajo `USER#*`. Un test de integración (`test_solo_escribe_items_template`) comprueba que el repositorio solo deja ítems `TEMPLATE#`.
- La Lambda `finanzas-plantillas-api` (etapa 4, paso 4) necesita su rol con `LeadingKeys` `USER#*` en `finanzas-datos` y `plantillas-api.*` en `finanzas-idempotencia`.
