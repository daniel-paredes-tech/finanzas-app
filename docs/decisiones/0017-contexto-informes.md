# 0017: Contexto informes: modelo de lectura, resumen mensual y etiquetas

- **Estado:** aceptada
- **Fecha:** 2026-12-06
- **Decidida por:** Claude, con la aprobación del usuario (decisión D1 del plan de la etapa 5 y plan del bloque C)

## Contexto
La etapa 5 trae el resumen mensual (tasa de ahorro, fijos y variables, por categoría y por método de pago) y la evolución de la tasa de ahorro. Los datos salen de las transacciones, que son del contexto transacciones. CLAUDE.md 3.2 prohíbe que un contexto lea ítems de otro, y CLAUDE.md 3.5 exige que las proyecciones se **recalculen**, nunca se incrementen.

Los eventos llegan "al menos una vez" y **en cualquier orden**: EventBridge invoca las Lambdas de forma asíncrona, con reintentos, y no garantiza el orden. Un cambio de fecha llega como `TransaccionEliminada` + `TransaccionRegistrada` (ADR 0002), y dos ediciones seguidas pueden llegar al revés.

## Decisión

### 1. Modelo de lectura propio (decisión D1, opción A)
Informes **no lee `TX#`**. Guarda una **copia mínima** de cada movimiento, escrita desde los eventos:
- **Clave:** `PK = USER#<sub>`, `SK = INFTX#<YYYY-MM>#<id>`. Así el mes de un movimiento se recorre con una sola `Query`.
- **Atributos:** `tipoEntidad = CopiaTransaccion`, `versionTx`, `fecha`, `tipo`, `importeCentimos`, `categoria`, `metodoPago` y `naturalezaGasto` (solo en los gastos). Sin etiquetas, sin nota y sin origen: el resumen no los usa.
- **`TransaccionRegistrada` y `TransaccionModificada`** (el `despues`): `Put` con `attribute_not_exists(PK) OR versionTx < :v`.
- **`TransaccionEliminada`:** `Put` de una **lápida** (`eliminada = true`, `expiraEn` a 30 días, sin importes) con `attribute_not_exists(PK) OR versionTx <= :v`. Una `TransaccionRegistrada` atrasada de la misma versión o anterior ya no resucita el movimiento.
- Si la condición falla, el evento es repetido o atrasado: la copia no cambia.
- La `version` de la transacción sube en cada edición y también al moverla de fecha, así que `versionTx` crece siempre para un mismo `id`. En un movimiento, la lápida queda en la clave del mes viejo y la copia nueva en la del mes nuevo.

### 2. Resumen mensual recalculado, con bloqueo optimista
- `SK = SUMMARY#<YYYY-MM>`, `tipoEntidad = ResumenMensual`, con `ingresos`, `gastos`, `fijos`, `variables`, `porCategoria` (mapa), `porMetodoPago` (mapa), `tasaAhorroPuntosBasicos`, `numTransacciones`, `recalculadoEn` y `version`.
- **Tras cada evento se recalcula el mes afectado, aunque la copia no haya cambiado.** Si la copia se escribió y la Lambda murió antes de recalcular, el reintento encuentra la copia ya escrita: si solo se recalculara cuando cambia, el resumen quedaría mal para siempre. Recalcular dos veces da lo mismo, así que es seguro.
- **Recálculo:**
  1. se lee el `SUMMARY` (su `version`, o que no existe);
  2. se leen las copias vivas del mes (`Query` por `INFTX#<mes>#`, `ConsistentRead`, sin las lápidas);
  3. se calcula;
  4. si el resultado es **igual** al guardado, no se escribe nada, así no sale un `ResumenMensualRecalculado` repetido;
  5. si no, `Put` con `version = :leida` (o `attribute_not_exists(PK)`) y `version + 1`.

  Si la condición falla, otro recálculo escribió entre medias: se repite desde el paso 1, hasta 3 veces. Si siguiera fallando, la Lambda falla y EventBridge reintenta.
- Así dos recálculos simultáneos del mismo mes no pueden dejar el resultado del que leyó antes.
- **Un mes que se queda sin movimientos** guarda un resumen con ceros. No se borra: así su evento dice "ahora es cero".

### 3. Cálculos (funciones puras en `informes/dominio/`)
- `gastos = fijos + variables`; `numTransacciones` cuenta las copias vivas.
- `porCategoria`: céntimos por categoría, de gastos **e** ingresos (las categorías de unos y otros no se repiten). `porMetodoPago`: céntimos por método, **solo de los gastos** (la pregunta es "¿cómo pago?").
- **Tasa de ahorro** = `(ingresos − gastos) / ingresos`, en **puntos básicos enteros** (`tasaAhorroPuntosBasicos`, 10000 = 100 %), redondeada al más cercano y con los .5 lejos del cero. Sin ingresos, `null`. Ni en DynamoDB ni en JSON hay decimales.
- Informes **no copia los catálogos** de categorías y métodos: agrupa por esos textos tal como llegan, ya validados por el contrato del evento. Solo conoce `tipo` (`GASTO`/`INGRESO`) y `naturalezaGasto` (`FIJO`/`VARIABLE`), que cambian la forma de calcular. Añadir una categoría no obliga a tocar informes.

### 4. Índice de etiquetas (`proyector-etiquetas`)
- `SK = TAG#<etiqueta>#<YYYY-MM-DD>#<id>`, `tipoEntidad = IndiceEtiqueta`, con `importeCentimos`, `tipo` y `versionTx`. Lo leerá la API de etiquetas (etapa 6).
- Registrada: `Put` de cada etiqueta (`versionTx < :v`). Modificada: `Put` de las de `despues` y **lápida** de las que estaban en `antes` y ya no están (versión de `despues`, `versionTx <= :v`). Eliminada: lápida de todas (`<= :v`).
- Mismo patrón que las copias: naturalmente idempotente y tolerante al desorden, sin ítems `EVENTO#`.

### 5. Consumidores y API
- **Lambdas:** `finanzas-proyector-resumen` y `finanzas-proyector-etiquetas`, cada una con su regla en `finanzas-eventos` (`source = finanzas.transacciones` y los tres `detail-type`). El handler valida el `detail` en el borde y acepta la **v1** (la anterior, cuando haya una v2).
- **API** (`finanzas-informes-api`, solo lectura):
  - `GET /v1/informes/resumen?mes=YYYY-MM`: el resumen del mes, con ceros y `recalculadoEn: null` si no hay ninguno.
  - `GET /v1/informes/evolucion?hasta=YYYY-MM&meses=N` (N de 1 a 24, 6 por defecto): los N meses que acaban en `hasta`, también los que no tienen datos. **`hasta` es obligatorio**: el servidor no sabe en qué mes está la persona según su hora local; el frontend sí.
- `ResumenMensualRecalculado` v1 (`source = finanzas.informes`) lo publica el publicador con el traductor público de informes (`contextos/informes/publicacion/`, ADR 0015). Su consumidor (alertas de presupuesto) llega en la etapa 7.

### 6. Relleno inicial
Los movimientos anteriores a esta etapa no tienen copia. La **migración 0002** recorre los `TX#`, los traduce con el traductor público de transacciones (como haría el publicador) y les aplica el mismo código de proyección de informes. Es idempotente por construcción: mismas escrituras condicionales y recálculo. Sirve de **recuperación parcial** si se pierden eventos (ADR 0015: la cola de fallidos de Streams solo guarda metadatos): recupera las altas y ediciones perdidas, pero **no recupera** lo que se perdió de un **borrado** (una `TransaccionEliminada`, o el `REMOVE` de un cambio de fecha: la copia sigue viva y el resumen cuenta un movimiento que ya no existe) ni de una edición que **quitaba una etiqueta** (la entrada `TAG#` sigue viva), porque solo recorre los `TX#` que existen. Para eso hará falta una **reconciliación** (`docs/estado.md`): lápida en cada copia y cada entrada `TAG#` sin `TX#` que la respalde, y recálculo del mes. Revisión de arquitectura de la etapa 5, B1.

### 7. Reconciliación (mantenimiento 02, 13/12/2026)
Lo que la 0002 no recupera (borrados, cambios de fecha y etiquetas quitadas perdidos) lo corrige `scripts/reconciliar-informes.sh` (`backend/migraciones/reconciliar_informes/`):
- **Lee primero informes (copias, entradas del índice y meses con resumen) y después transacciones**, con lectura consistente. Un `Scan` no es una foto de un instante: si algo cambia durante la lectura, el evento de ese cambio lo arregla después, porque trae una versión mayor; por eso se repite la simulación tras `--aplicar`. Una copia solo existe después de su `TX#` (outbox), así que toda copia vista tiene ya su `TX#` escrito; al revés, una transacción creada entre las dos lecturas recibiría una lápida por error.
- **Sobra** una copia `INFTX#` cuya transacción ya no existe o está en otro mes, y una entrada `TAG#` cuya transacción ya no existe, ya no tiene esa etiqueta o tiene otra fecha. Se les pone una lápida con su propia `versionTx` y la condición de siempre (`versionTx <= :v`), así que nada más nuevo se pisa.
- **Lo que falta o está atrasado** (copias y entradas del índice) se reescribe desde cada `TX#`, como en la 0002, y se recalcula una vez cada mes con copias, transacciones **o resumen** (un mes cuyas copias son todas lápidas solo se encuentra por su resumen).
- **Los resúmenes no se comparan al simular:** tras una alarma se aplica siempre (recalcular lo que está bien no escribe nada).
- **Riesgo aceptado:** en el `PUT` de recurrentes las `etiquetas` son opcionales (como en plantillas): un cliente viejo que no las enviara las borraría. La web actual siempre las envía (`datosDe`).
- **Simula por defecto** (solo recuentos: ni `sub`, ni importes, ni etiquetas) y escribe con `--aplicar`, tras pedir `[s/N]`. Tiene las mismas protecciones que `migrar.sh` (perfil fijo y `CUENTA_AWS_ESPERADA`).
- No es una migración numerada: no se aplica una sola vez, sino cada vez que haga falta (un mensaje en `finanzas-publicador-fallidos`, un informe que no cuadra o una copia de la tabla restaurada). Como la 0002, es una excepción a "solo el dueño escribe".
- **No se ejecuta a la vez que `borrar-usuario.sh`** (revisión de seguridad del mantenimiento 02, R7): con `--aplicar` podría reescribir informes de una persona que se está borrando, con los `TX#` que leyó antes. Si coinciden, se repite la simulación del borrado.
- Límite que sigue: un id reutilizado tras un borrado con una copia de versión mayor (ver "Limitación conocida") no se corrige, porque la reescritura condicional no baja de versión.

## Alternativas descartadas
- **Leer `TX#` desde informes** (opción B de D1): más simple, pero acopla informes al formato de `TX#` y a sus upcasters, y sigue sin resolver el desorden.
- **Sumar o restar el importe de cada evento** (`ADD`): una proyección incrementada, prohibida por CLAUDE.md 3.5. Un evento repetido sumaría dos veces y un error solo se arreglaría con una migración.
- **Deduplicar por `idEvento`** (ítems `EVENTO#`) en lugar de `versionTx`: evita repetir un evento, pero no el desorden. Una edición atrasada pisaría a una más nueva.
- **Borrar la copia al eliminar** en vez de dejar una lápida: una `TransaccionRegistrada` atrasada la volvería a crear.
- **Saltarse el recálculo si la copia no cambia:** deja el resumen mal si la Lambda muere entre la copia y el recálculo (decisión 2).
- **Tasa de ahorro con decimales:** `0.1234` en JSON se lee distinto en cada lenguaje; los enteros, no.
- **`hasta` opcional con el mes actual del servidor (UTC):** entre la medianoche en España y la de UTC, el "mes actual" del servidor sería el anterior.

## Consecuencias
- Unos ítems más por movimiento (una copia y uno por etiqueta), y lápidas durante 30 días. Con el volumen previsto, el coste es irrelevante.
- Cada evento cuesta un `Put` condicional, un `GetItem`, una `Query` del mes y, si cambia, un `Put` del resumen.
- Un evento atrasado más de 30 días (reprocesado a mano desde una DLQ) podría resucitar una copia: no se reprocesan mensajes de más de 30 días sin revisarlos (como en el ADR 0018).
- El resumen es **eventualmente consistente**: tras registrar un gasto, el resumen tarda unos segundos en reflejarlo. La pantalla lo dice con `recalculadoEn`.
- **Limitación conocida (para la etapa 6): IDs deterministas reutilizados.** Si una transacción con ID determinista (`REC-...`, hash de una fila del CSV) se borra y se vuelve a crear con el mismo ID, la nueva empieza en `version` 1, y la lápida de la vieja (versión igual o mayor) la oculta hasta que caduca (30 días). Con UUID del cliente no pasa. Hay que resolverlo antes de que importación pueda recrear filas borradas, p. ej. añadiendo al evento una clave de orden que no se reinicie (`creadoEn` de la transacción) mientras el contrato v1 aún no está desplegado, o con una v2.
- El `SUMMARY` guarda el `correlationId` del evento que lo recalculó: `ResumenMensualRecalculado` comparte la correlación de la petición HTTP original (CLAUDE.md 3.6).
- Los roles de los proyectores necesitan `LeadingKeys` `USER#*` y solo `GetItem`, `PutItem` y `Query`. Que solo toquen `INFTX#`, `SUMMARY#` y `TAG#` lo garantiza el código, con un test (como en el ADR 0012).

## Enmienda (mejora 04, 17/12/2026): el índice `TAG#` no tiene lector
Estado: **aceptada** (17/12/2026), decisión del usuario (auditoría H-02, opción a). Sustituye la frase "Lo leerá la API de etiquetas (etapa 6)" de la decisión 4.

- **Qué pasó:** la "API de etiquetas" **no se hizo**. La web filtra por etiqueta con `GET /v1/transacciones?etiqueta=` (`frontend/src/api/transacciones.ts:24`), que resuelve el contexto transacciones sobre sus propios `TX#`. El índice `TAG#` se sigue escribiendo (`finanzas-proyector-etiquetas`) y la reconciliación lo mantiene (decisión 7), pero **nadie lo lee**: `con_etiqueta` solo existe en el puerto `informes/aplicacion/repositorio_indice_etiquetas.py` y en su adaptador, sin caso de uso ni ruta que lo use.
- **Qué cuesta mantenerlo:** una Lambda, su regla, su rol, su cola de fallidos, una de las 10 alarmas gratuitas (`proyector-etiquetas-fallidos`) e ítems `TAG#` con importes de cada persona (más datos que borrar y que conservar 35 días en PITR, ADR 0029).
- **Decisión:** se documenta ahora y **se retira en una mejora propia futura**: una migración idempotente que borra los `TAG#` (con copia previa por PITR), y la baja del proyector, la regla, el rol, la cola y la alarma, con un ADR que sustituya la decisión 4. No se mezcla con la auditoría de la mejora 04 porque borra datos reales y merece su bloque, su copia y su revisión.
- **Hasta entonces:** nada cambia en el comportamiento. La decisión 4 (formato, idempotencia y desorden), la 6 y la 7 siguen vigentes para `TAG#`. No se añade ningún lector nuevo del índice.
- **Alternativas descartadas:** retirarlo ya, dentro de la v2.1 (opción b de la auditoría: migración sobre datos reales mezclada con una auditoría); construir ahora la API de etiquetas para darle uso (la web ya resuelve el filtro sin ella, y sería una funcionalidad nueva sin demanda).
- **Consecuencias:** `docs/arquitectura.md` deja de decir que la API "lee etiquetas" (documentador) y la retirada queda en "Pendiente" de `docs/estado.md`. Cuando se retire, se libera una alarma gratuita para otra cola de fallidos (ADR 0016).
