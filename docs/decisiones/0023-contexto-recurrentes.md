# 0023: Contexto recurrentes

- **Estado:** aceptada e implementada (etapa 7, bloque B)
- **Fecha:** 2026-12-09
- **Decidida por:** Claude, con la aprobación del usuario (decisiones D3 y D5 del plan de la etapa 7; "hazlo todo como tenías previsto" en el diseño del recurrente y del Scheduler)

## Contexto
`docs/producto.md` (10) pide movimientos que se crean solos cada mes. El ADR 0005 ya fijó **cómo** se piden: recurrentes marca `ultimoMesGenerado` en su `REC#` y de esa escritura sale (outbox) `TransaccionSolicitada` con el ID `REC-<id>-<YYYY-MM>`; transacciones la crea una sola vez (`TXID#`, ADR 0020). Faltaba decidir el disparador diario, la zona horaria, los meses cortos, qué datos lleva un recurrente y cómo convive la edición de la persona con la marca del ejecutor. Criterios de `docs/etapas.md`: dos ejecuciones el mismo día crean una sola vez; cambiar `diaDelMes` después de generado no duplica; un 31 se crea el 30 de noviembre.

## Decisión

### 1. El recurrente
- Campos: `nombre` (1 a 40, una línea, mismas reglas que una plantilla), `tipo`, `importeCentimos`, `categoria`, `metodoPago`, `naturalezaGasto` (solo gastos), `diaDelMes` (1 a 31) y `activo`. Importe y método son **obligatorios**: nadie está delante para completarlos.
- El `nombre` viaja como `nota` de cada transacción creada ("Alquiler" en la lista de movimientos).
- ~~**Sin etiquetas** por ahora: copiar su normalización (90 líneas) a otro contexto no compensa; la solicitud lleva `etiquetas: []`.~~ Cambiado en el mantenimiento 02: ver "Etiquetas" al final.
- Como mucho 30 por persona (límite blando, como las plantillas). `POST` con `Idempotency-Key` (prefijo `recurrentes-api.crear`) e id UUID v4 del cliente; `PUT` y `DELETE` con `If-Match` (D3).

### 2. Disparador: EventBridge Scheduler a las 06:00 de Madrid (D5)
- `cron(0 6 * * ? *)` con `ScheduleExpressionTimezone = Europe/Madrid`: el Scheduler aplica el cambio de hora. Una regla de EventBridge con cron solo entiende UTC.
- La entrada es `{"programadoPara": "<aws.scheduler.scheduled-time>"}`: el ejecutor usa la **hora programada**, no la de la ejecución, así que un reintento que llegue pasada la medianoche procesa el día que tocaba.
- **Dos niveles de reintento** (el Scheduler invoca de forma **asíncrona**; revisión de arquitectura de la etapa 7, B1):
  - los del Scheduler (185 en 24 h) y su DLQ cubren solo los fallos de **entrega** (permisos, throttling);
  - los fallos **de la función** los reintenta Lambda (2 veces) y, al agotarse, el destino `OnFailure` (`put-function-event-invoke-config`) deja el evento en la misma cola, `finanzas-ejecutor-recurrentes-fallidos`. Sin ese destino, un error del ejecutor perdía el día sin rastro.
- El rol del Scheduler solo puede invocar el ejecutor y escribir en esa cola, y su confianza exige `aws:SourceAccount` y `aws:SourceArn` (las programaciones del grupo `finanzas-app`, revisión de seguridad R3).
  - **Corrección (etapa 9, 13/12/2026):** la condición del 09/12 usaba `ArnLike` `schedule/finanzas-app/*`, y AWS exige el ARN del **grupo**: *"Do not scope the aws:SourceArn statement to a specific schedule or a schedule name prefix. The ARN you specify must be a schedule group."* Desde el 09/12 el Scheduler no pudo asumir el rol: 5 invocaciones descartadas en silencio (ni siquiera a la DLQ, que escribe el mismo rol). Ahora `ArnEquals` `arn:aws:scheduler:eu-south-2:211107604348:schedule-group/finanzas-app`, comprobado con una programación de un solo uso. Los días perdidos no se recuperaron (datos de prueba). Lección: un cambio de confianza se prueba **de extremo a extremo** (una programación `at(...)`), no solo con Access Analyzer, que lo dio por válido.
- Grupo de programaciones `finanzas-app`: el Scheduler solo admite etiquetas en los grupos.
- La invocación manual `{"hoy": "YYYY-MM-DD"}` sirve para pruebas y para recuperar días perdidos (por ejemplo, con la app apagada). Solo pueden invocar la Lambda el Scheduler y el administrador. **Nunca posterior a hoy**: una fecha futura dejaría marcado un mes que aún no ha llegado y bloquearía la generación hasta entonces.

### 3. Fecha peninsular sin `zoneinfo`
"Hoy" es la fecha de la España peninsular (`compartido/hora_peninsular.py`, la regla de la UE escrita a mano). El runtime no garantiza la base de datos de zonas y las Lambdas no empaquetan dependencias (ADR 0010). Todas las personas de la app viven en la península.

### 4. Meses cortos
`dominio/calendario.py`: un día que el mes no tiene se crea el **último día** del mes. El último día de cada mes el ejecutor procesa los `diaDelMes` de hoy a 31 (consulta `REC#DIA#<dd>` en `GSI1` para cada uno). Un test recorre un año entero y comprueba que cada día del 1 al 31 se procesa exactamente una vez al mes; otros cubren febrero (28, 29 y años como 2100 y 2000).

### 5. La marca: condicional, solo hacia delante y subiendo la versión
`UpdateItem` del `REC#` con
`attribute_exists(PK) AND activo = :si AND diaDelMes = :dia AND (attribute_not_exists(ultimoMesGenerado) OR ultimoMesGenerado < :mes)`,
que escribe `ultimoMesGenerado`, `fechaGenerada`, `correlationId`, `actualizadoEn` y **sube `version`**.
- `< :mes` en vez del `<> :mes` del ADR 0005: la marca solo avanza. Una invocación manual con un mes anterior no genera un mes viejo.
- `diaDelMes = :dia`: `GSI1` es de lectura eventual; si la persona acaba de cambiar el día, el índice puede ir atrasado, y la condición sobre el ítem real lo corrige.
- `creadoEn <= :hasta` (revisión de seguridad de la etapa 7, R1): un recurrente creado después del instante que se procesa no cuenta. `:hasta` es la hora programada (Scheduler), el final de ese día en UTC (manual) o ahora (sin campos). Sin esta condición, recuperar a mano el 30/11 el día 3/12 creaba un movimiento de noviembre a un recurrente dado de alta el 1/12. La prueba E2E retrocede la `creadoEn` de los recurrentes ficticios para poder probar fechas pasadas.
- **Subir `version`**: el `ETag` cambia, así que una edición basada en una lectura anterior a la marca da 412 en vez de pisarla. La edición (`PutItem` completo) conserva la marca que leyó. Coste: si alguien edita justo a las 06:00, vuelve a leer.
- `fechaGenerada` se guarda con la marca, para que el traductor no recalcule la fecha (con el `diaDelMes` de ese momento).

### 6. El outbox: solo un `MODIFY` que cambia la marca
`contextos/recurrentes/publicacion/traductor.py` emite `TransaccionSolicitada` solo si `ultimoMesGenerado` de la imagen nueva es distinto del de la vieja. El alta (sin marca), las ediciones (que la conservan) y el borrado no piden nada. `Recurrente` se añade al filtro del stream; el código del publicador se subió **antes** que el filtro, para que ningún `REC#` llegara a un publicador sin su traductor.

## Alternativas descartadas
- **Regla de EventBridge con cron en UTC:** sin zona horaria; la hora bailaría con el cambio de hora o habría que cambiar la regla dos veces al año.
- **Recuperar días perdidos procesando del 1 a hoy cada día:** más robusto ante un día sin ejecución, pero 31 consultas diarias y un recurrente creado el día 15 con día 3 se generaría al momento (D5 dice que empieza el mes siguiente). Los días perdidos se recuperan a mano con `{"hoy": ...}`.
- **Marca sin subir `version`:** la edición de la persona (`PutItem` completo) podría devolver la marca a un mes anterior.
- **`TransactWriteItems` de la marca y el `TX#`:** rompe la propiedad de los ítems (ADR 0005).

## Consecuencias y limitaciones conocidas
- **Cambiar `diaDelMes` a un día ya pasado de un mes aún no generado** (por ejemplo, el día 10 pasar uno del 20 al 5) hace que ese mes no se cree: el ejecutor ya no pasará por ningún día que coincida. Se puede recuperar a mano con `{"hoy": ...}`.
- **Uno creado después de su día de este mes empieza el mes siguiente**, también si se crea el mismo día después de las 06:00.
- **Uno pausado durante su día y reactivado después, ese mismo mes, no se genera hasta el mes siguiente** (revisión de arquitectura R7). Se recupera a mano con `{"hoy": ...}`.
- Con la app apagada (`apagar-app.sh` pone la programación en `DISABLED`), esos días no se generan; `encender-app.sh` lo recuerda.
- La proyección de informes sigue contando 0 de "recurrentes pendientes" (D4, en "Pendiente").
- La cola de fallidos del Scheduler no tiene alarma (ya hay 10, las gratuitas).

## Implementación (etapa 7, 09/12/2026)
- Código en `backend/contextos/recurrentes/`; programación en `infra/scheduler/ejecutor-recurrentes.json`; contrato productor y consumidor en `tests/contratos/test_recurrentes.py`; la cadena entera en moto en `tests/integracion/recurrentes/test_ejecutor.py`.
- `scripts/probar-recurrentes.sh`: 0 fallos con la cadena real (dos ejecuciones el 30/11 → dos transacciones; el 31 con fecha 30/11; tras cambiar `diaDelMes`, ninguna más; las colas de fallidos vacías). Antes de invocar el ejecutor comprueba que los días 30 y 31 solo tienen recurrentes de `prueba-a`.

## Etiquetas (mantenimiento 02, 13/12/2026)
- Un recurrente lleva `etiquetas` (opcionales, como mucho 10), y cada transacción que genera las recibe en `TransaccionSolicitada` (el evento ya tenía el campo).
- **Normalización copiada** en `recurrentes/dominio/etiquetas.py`, como en plantillas (ADR 0012): los contextos no se importan y `compartido/` no lleva reglas de negocio. El test de contrato `test_etiquetas_iguales.py` pasa la misma batería por las tres copias.
- **Primer upcaster real del proyecto:** el ítem `REC#` pasa a `schemaVersion` 2 y el paso `v1 → v2` añade `etiquetas: []`. Los recurrentes existentes no se reescriben: se leen como v2 y se guardan como v2 en su siguiente edición. La marca del ejecutor es un `UpdateItem` que no toca `schemaVersion`, así que un ítem v1 puede seguir siéndolo tras generar.
- **Orden de despliegue:** el publicador (que lee `REC#` con el traductor de recurrentes) se despliega a la vez que la API y el ejecutor. Si un código viejo leyera un ítem v2, lo rechazaría como "de un código más nuevo" (`VersionDeEsquemaFutura`) y el evento iría a la cola de fallidos.
- En la web, el `PUT` (pausar o reanudar desde la lista) envía también las etiquetas, porque sustituye el recurrente entero.
