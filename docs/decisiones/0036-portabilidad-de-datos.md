# 0036: Portabilidad de los datos de cada persona (exportar e importar)

- **Estado:** aceptada (20/12/2026); ampliada el 21/12/2026 con D10 y las correcciones de la revisión (secciones 6 a 8)
- **Fecha:** 20/12/2026 (ampliación: 21/12/2026)
- **Decidida por:** diseño general y decisiones D1 a D6 aprobadas por el usuario el 20/12/2026 (`docs/estado.md`, "Mejora 05"). Desarrollo del `arquitecto`; D7 = A (7 Lambdas nuevas), D8 = A (5.000 transacciones por archivo) y D9 = A (formato v1 sin perfil), aprobadas por el usuario el 20/12/2026. **D10** (exportación siempre completa, importación tolerante por elemento) decidida por el usuario el 21/12/2026, tras la primera pasada del `revisor`. Plan: `docs/v2/05-exportar-datos.md` (sección 18 para D10 y las correcciones).

## Contexto
La cuenta de AWS se usará hasta agotar los créditos (hacia 03/2027) y la app seguirá en una cuenta nueva: Cognito nuevo, así que cada persona tendrá un `sub` nuevo. Cada persona debe poder llevarse sus datos y cargarlos en la otra instalación, como en una app real (portabilidad del RGPD), sin duplicar nada si repite la carga.

Lo condicionan reglas ya decididas:
- Los contextos **solo se hablan por eventos** y **solo el dueño escribe sus ítems** (CLAUDE.md 3.2, ADR 0001). Una pieza que lea o escriba los ítems de todos los contextos solo existe como herramienta local de administración (borrado, ADR 0027; migraciones, ADR 0006), nunca como Lambda: el ADR 0027 rechazó expresamente una Lambda con permiso sobre los datos de todos.
- **Solo transacciones escribe `TX#`** (ADR 0005); los demás la piden con `TransaccionSolicitada`, que entra por una cola dosificada y deja una guarda `TXID#` (ADR 0020).
- Idempotencia y "al menos una vez" en todo (CLAUDE.md 3.5); outbox por Streams (ADR 0015); un consumidor por regla con su cola de fallidos (ADR 0016).
- Plan gratuito, 10 de concurrencia de Lambda sin reservar, techos de 50 lecturas y 25 escrituras por segundo en la tabla (ADR 0019), sin Step Functions de pago ni servicios prohibidos.
- El precedente más cercano es la importación CSV (ADR 0020): presigned POST, procesador por S3, outbox `SOLICITUDTX#`, cupo diario.

## Decisión

### 1. Un contexto nuevo, `portabilidad`
Dueño de los ítems `EXPORT#<id>`, `IMPORTCOMPLETA#<id>`, `PORTSOLTX#<idTx>` y `PORTCUPO#<día>`, y del bucket `finanzas-portabilidad-<sufijo>` (D5). Orquesta, pero **no lee ni escribe ítems de otros contextos**: les pide su parte con eventos y recoge lo que dejan en S3 (scatter-gather).

### 2. Exportar (scatter-gather con S3)
1. `POST /v1/portabilidad/exportaciones` (cupo, `Idempotency-Key`) crea `EXPORT#` en `PREPARANDO` con la lista `partesEsperadas` y responde 202.
2. Del `INSERT` sale (outbox) `ExportacionSolicitada` v1, que solo lleva identificadores.
3. Cada contexto dueño (transacciones, plantillas, presupuestos, recurrentes) lee **sus** ítems y escribe su parte en `<sub>/exportaciones/<id>/<contexto>.parte.json`, **también vacía**.
4. Cada parte que llega dispara (notificación de S3) la montadora, que lista el prefijo: si están todas las de `partesEsperadas`, comprueba la **estructura** de cada una (`EstructuraDeParte`; desde D10, ni límites ni reglas de cada elemento, sección 6), genera el ZIP (`datos.json`, `transacciones.csv` y `LEEME.txt`) de forma determinista y pasa `PREPARANDO → LISTA` con una escritura condicional. Varias montadoras a la vez escriben el mismo ZIP y solo una transición gana: **naturalmente idempotente, sin bloqueo**.
5. `GET` firma una URL de descarga de 15 minutos. El ciclo de vida del bucket borra todo a 1 día.
6. **Plazo calculado al leer** (como importaciones y tickets, mantenimiento 01): `PREPARANDO` más de 15 minutos se muestra `FALLIDA`; si la montadora termina después, gana el estado real. Sin programaciones ni escrituras de vigilancia.

### 3. Importar (validar, confirmar y repartir)
1. `POST /v1/portabilidad/importaciones/url-subida` (cupo) crea `IMPORTCOMPLETA#` en `ESPERANDO_ARCHIVO` y devuelve una presigned POST (5 MB, `application/zip`, clave fija bajo `<sub>/`).
2. La validadora (por S3) reserva el archivo por su ETag (como el ADR 0020, S-B1), abre el ZIP con protecciones contra ZIP bomb, valida la estructura de `datos.json` y **cada elemento por separado** contra `contratos/portabilidad/archivo.v1.json` y las reglas que JSON Schema no expresa (desde D10, sección 6: lo inválido se deja fuera y se cuenta), lo **reparte** en una parte por contexto (`<contexto>.import.json`), borra la subida y deja `BORRADOR` con el resumen, o `RECHAZADA`.
3. La persona confirma: `BORRADOR → CONFIRMADA` (condicional). De ese `MODIFY` sale `ImportacionConfirmada` v1.
4. Plantillas, presupuestos y recurrentes leen su parte y crean sus ítems con los **ids originales** y `attribute_not_exists`: **gana lo existente** (D3). Dejan su resultado en `<contexto>.resultado.json`.
5. Las transacciones las **pide** portabilidad: su Lambda de eventos escribe un outbox `PORTSOLTX#<idTx>` por transacción (10 por segundo, como el ADR 0020, E4) y de cada `INSERT` sale `TransaccionSolicitada` con `source = finanzas.portabilidad`, hacia la cola y `finanzas-solicitudes-transacciones`, que la crea una sola vez (guarda `TXID#`). Enmienda del ADR 0005.
6. La recogida de resultados es otro scatter-gather: la Lambda de archivos de portabilidad recoge cada `.resultado.json` y pasa a `COMPLETADA` cuando están todos.

### 4. Reglas de dominio resueltas en el diseño (R1 a R6 del plan)
- **R3, avisos de presupuesto (D4):** un mes pasado ya nunca se avisa (ADR 0022, D6 de la etapa 7). Para el mes en curso, la parte de presupuestos lleva `ultimoMesAvisado` y, al importar, presupuestos deja la marca `AVISOPRES#<categoría>#<mes>`: no se repite un email que la persona ya recibió. Sin tocar eventos, transacciones ni informes.
- **R4, origen de las transacciones:** se conservan `id`, `origen` y `origenId` originales. `origenId` sigue siendo informativo (ADR 0005): puede apuntar a un ticket que no se exporta, y el consumidor de tickets ya ignora un ticket que no existe. Así el contador de usos de las plantillas importadas se recalcula solo.
- **R5, recurrentes:** se conservan `ultimoMesGenerado` y `fechaGenerada`. Un `INSERT` de `REC#` no pide nada (el traductor solo pide en un `MODIFY` que cambia la marca, ADR 0023) y el ejecutor no repite el mes (`ultimoMesGenerado < :mes`). Además, la transacción `REC-<id>-<mes>` importada deja su guarda `TXID#`: doble protección.
- **R6, límites:** ZIP de 5 MB como mucho; `datos.json` de 10 MB descomprimido (contando los bytes reales, no los declarados); textos con `compartido/texto.py`; el archivo nunca lleva el `sub` ni campos internos (esquema cerrado y fitness function). **D8 reformulado con D10:** los límites de cantidad son **de la importación, no de la exportación**. Más de 5.000 transacciones rechaza el archivo entero (es lo que `finanzas-portabilidad-eventos` puede pedir en una invocación); pasar de 40 plantillas, 12 presupuestos o 40 recurrentes solo deja fuera los sobrantes (`limite-alcanzado`). La exportación no aplica ningún límite.

### 5. Lambdas (D7, recomendación A: 7 nuevas, 29 en total)
| Contexto | Lambda | Disparador |
|---|---|---|
| portabilidad | `finanzas-portabilidad-api` | HTTP (5 rutas) |
| portabilidad | `finanzas-portabilidad-archivos` | S3 (partes, subida y resultados; tres notificaciones por sufijo) |
| portabilidad | `finanzas-portabilidad-eventos` | Evento (`ImportacionConfirmada`: pide las transacciones) |
| transacciones | `finanzas-transacciones-portabilidad` | Evento (`ExportacionSolicitada`) |
| plantillas | `finanzas-plantillas-portabilidad` | Evento (`ExportacionSolicitada` e `ImportacionConfirmada`) |
| presupuestos | `finanzas-presupuestos-portabilidad` | Evento (los dos) |
| recurrentes | `finanzas-recurrentes-portabilidad` | Evento (los dos) |

Cada una cumple "una Lambda = un contexto y un tipo de disparador". Las dos operaciones de un mismo contexto comparten disparador (una regla de EventBridge) y tema (sus ítems en formato portable), así que van juntas; las Lambdas de eventos que ya existen (contador de usos, alertas) no se amplían, para no mezclar sus permisos (el email de las alertas con S3).

### 6. D10: la exportación siempre sale completa y la importación es tolerante por elemento (21/12/2026)
**Contexto de la decisión.** La primera versión validaba cada parte al montar con el validador estricto de la importación, topes incluidos: con más de 5.000 transacciones o con un solo elemento que no pasara una regla, la exportación entera quedaba `FALLIDA` y la persona se quedaba sin sus datos. Y la importación rechazaba el archivo entero por un elemento. El usuario lo resumió así: si la importación va a rechazar los datos, ¿para qué sirve exportarlos? Decidió D10.

**Exportar: solo estructura.** La montadora comprueba que cada parte es JSON y cumple `EstructuraDeParte` (`formatVersion` 1 y la lista de su contexto). No aplica topes de cantidad ni reglas de elementos; ordena de forma determinista también elementos raros (sección 18.2 del plan). `FALLIDA` queda solo para una parte con otra estructura, que es un fallo del contexto, no de los datos.

**Importar: estructura entera, elementos uno a uno.** La frontera está en `contratos/portabilidad/archivo.v1.json`:
- **Archivo** (`$defs/EstructuraDelArchivo`, más el lector seguro del ZIP): no es un ZIP, sin `datos.json`, más de 10 MB, JSON inválido, `formatVersion` desconocida o más nueva, primer nivel distinto, alguna de las cuatro listas que no es una lista, o **más de 5.000 transacciones** (D8). Cualquiera de estos casos deja la importación `RECHAZADA` con un texto fijo.
- **Elemento** (`$defs/Transaccion`, `Plantilla`, `Presupuesto`, `Recurrente` aplicados a cada elemento, más las reglas que el esquema no expresa): el que no pasa se deja fuera de su parte `.import.json` y se cuenta en `resumen.descartes` con su motivo. La persona lo ve **antes** de confirmar.
- La raíz del esquema sigue describiendo un archivo **conforme** (el que se carga entero). Cambio compatible: todo archivo válido antes sigue siéndolo, y se añaden dos `$defs`.

Por qué el esquema de cada elemento se aplica por elemento y no a la raíz: aplicarlo a la raíz haría que un elemento invalidara el archivo entero, justo lo que D10 descarta; y quitar las reglas de los elementos del contrato dejaría sin fuente de verdad las validaciones de la validadora y del dominio de cada contexto.

### 7. Catálogo de motivos
Códigos fijos, nunca con datos de la persona (`MotivoDePortabilidad` en `openapi.yaml`). Los tres primeros los escriben también los contextos en su `ResultadoDeParte`; `repetido` y `mes-posterior` solo los pone la validadora.

| Código | Quién | Cuándo | Qué muestra la web |
|---|---|---|---|
| `datos-no-validos` | validadora y dominio de cada contexto | el elemento no cumple su esquema o sus reglas | aviso informativo: "no cumplen las reglas de la app" |
| `limite-alcanzado` | validadora (posición mayor que 40, 12 o 40) y contexto (límite de 30) | pasa del máximo | aviso informativo: "superan el máximo que admite la app" |
| `parte-no-encontrada` | contexto | no ha podido leer su parte (404, o 403 sin `s3:ListBucket`) | **alerta** (`role="alert"`): "No se han podido cargar tus <tipo>. Vuelve a importar el mismo archivo: no se duplicará nada." |
| `repetido` | validadora | id (en presupuestos, categoría) ya visto en un elemento válido anterior; se queda el primero | aviso informativo: "estaban repetidos en el archivo" |
| `mes-posterior` | validadora | `ultimoMesGenerado`, `ultimoMesAvisado` o el mes del id `REC-<id>-<YYYY-MM>` posterior al de la exportación o al actual | aviso informativo: "tenían meses posteriores a la exportación" |

La API los devuelve en `resultados.<tipo>.motivos` (sumando los descartes de la validadora a los del contexto) y en `resumen.descartes`.

### 8. Correcciones de la revisión (21/12/2026)
1. **Sin falso éxito.** Un contexto que no puede leer su parte deja `parte-no-encontrada` y la API lo expone: la web muestra la alerta, nunca "0 nuevas" a secas. Donde un 403 se convierte en "no está" se registra `logger.warning` con el código de error (nunca la clave, que lleva el `sub`). En `finanzas-portabilidad-archivos` solo se hace en `leer_parte_exportada` y `leer_subida`; las demás lecturas tratan el 403 como error (reintento y cola de fallidos). Sin ampliar `s3:ListBucket`.
2. **Borrado durante una importación grande.** `PedirTransaccionesImportadas` comprueba al empezar que la importación existe y está `CONFIRMADA` (o ya `COMPLETADA`) y la vuelve a leer **cada 100 solicitudes** (unos 10 s a 10 por segundo; 50 lecturas de más para 5.000 transacciones, un 1 %): si ha desaparecido, para sin guardar resultado. Enmienda del ADR 0027: el borrado quita primero los `IMPORTCOMPLETA#` y espera a que se vacíe la cola de solicitudes.
3. **Apagar y encender** desactivan y restauran las tres notificaciones del bucket de portabilidad, como las de importaciones (ADR 0020, E10).
4. **Pantalla:** a las 450 consultas (15 min) con la importación aún `CONFIRMADA`, estado final "Sigue importándose" con el formulario activo; `id` e `Idempotency-Key` de la subida conservados ante la duda; región `role="status"` siempre montada; sondeos cancelados al desmontar.
5. **Ids:** la validadora comprueba el mes del id `REC-<id>-<YYYY-MM>` contra el mismo tope que `ultimoMesGenerado` (se corrige la limitación conocida en vez de documentarla); plantillas y recurrentes pasan el `id` del archivo a su dominio sin convertirlo a texto, y es el dominio (UUID v4) quien lo rechaza.
6. **Fuera, por decisión del usuario:** la respuesta de `url-subida` se guarda 24 h en idempotencia (mismo precedente que la importación CSV y los tickets).

## Alternativas descartadas
- **Step Functions** (un flujo que llama a cada contexto): acopla los contextos a un orquestador que los invoca, cuando solo se hablan por eventos (CLAUDE.md 3.2); y es una pieza más que mantener y facturar.
- **Una Lambda de portabilidad que lea toda la partición `USER#<sub>`**: rompe la propiedad de ítems y es justo lo que el ADR 0027 rechazó (un rol con acceso a los datos de todos, detrás de una API).
- **Un script local de administración** (como `borrar-usuario.sh`): no da a cada persona su derecho a llevarse los datos sin depender del propietario.
- **El evento lleva los datos** (plantillas y recurrentes en `ImportacionConfirmada`): sacaría nombres y notas al bus y a las colas de fallidos, y topa con los 256 KB de EventBridge. Los eventos solo llevan identificadores.
- **Cada contexto lee el archivo entero:** todos verían todo (las notas de las transacciones desde plantillas). La validadora reparte y cada rol solo puede leer su parte (IAM por sufijo de clave).
- **Origen nuevo `PORTABILIDAD`** para las transacciones importadas: perdería el enlace con plantillas y recurrentes (usos, guardas `REC-`) y obligaría a tocar el enumerado en la API, el frontend y los eventos.
- **Un bloqueo `MONTANDO` en la montadora:** un fallo a mitad lo dejaría atascado y pediría un plazo de toma; la montadora determinista sin bloqueo es más simple.
- **Una programación del Scheduler para detectar el plazo:** más recursos para algo que se puede calcular al leer.
- **Suprimir los avisos marcando las transacciones importadas** (un campo nuevo en el evento o en el resumen): obligaría a versionar eventos de transacciones e informes para un caso de una vez.
- **(D10) Aplicar los topes y las reglas al exportar:** la persona se queda sin sus datos justo cuando tiene muchos o cuando un dato antiguo no pasa una regla nueva. La copia es suya aunque otra instalación no pueda cargarla entera.
- **(D10) Rechazar el archivo entero por un elemento:** un dato raro bloquea todos los demás; la persona no puede hacer nada para arreglarlo (no debe editar `datos.json`).
- **(D10) Importar los elementos inválidos "arreglándolos"** (recortar textos, quitar marcas): cambiaría datos de la persona sin que lo sepa. Mejor dejarlos fuera y decirlo.
- **(D10) Un esquema de raíz tolerante** (listas sin `items`): perdería el contrato del archivo conforme y la fuente de verdad del validador; se añaden `EstructuraDelArchivo` y `EstructuraDeParte` en su lugar.
- **Dar `s3:ListBucket` a los roles de los contextos** para distinguir 404 de 403: amplía permisos sobre un bucket con los datos de todos para un caso que el aviso en los logs y `parte-no-encontrada` ya hacen visible.
- **Validar con `fastjsonschema` de la capa de Powertools:** no está comprobado que la capa gestionada lo incluya, y las Lambdas no empaquetan dependencias (ADR 0010). Se valida a mano, como los lectores de eventos, y un test de contrato pasa la misma batería por el validador y por el JSON Schema.

## Consecuencias
- 7 Lambdas, 7 roles (al corte de Budgets, ADR 0019), 7 grupos de logs, 5 reglas y 5 colas de fallidos, un bucket, 5 rutas. Detalle en el plan, sección 13.
- Se amplía `TransaccionSolicitada` v1 (fuente `finanzas.portabilidad`, cualquier origen, `origenId` opcional solo en `MANUAL`), compatible con lo anterior, como cuando entró recurrentes. El consumidor se despliega antes que el productor.
- El filtro del mapeo de Streams del publicador pasa de 2 a 4 patrones (`Exportacion` solo en `INSERT`, `SolicitudTransaccionPortabilidad` solo en `INSERT`, `ImportacionCompleta` solo al pasar a `CONFIRMADA`).
- Se redespliegan las Lambdas cuyo zip cambia (transacciones, plantillas, presupuestos, recurrentes y plataforma) para mantener la deriva a 0 (ADR 0035, punto 8).
- `borrar-usuario.sh` vacía también `<sub>/` del bucket nuevo y, desde el 21/12/2026, para antes las importaciones en curso (enmienda del ADR 0027).
- **D10:** `IMPORTCOMPLETA#` pasa a `schemaVersion` 2 (`resumen.descartes`; upcaster v1 → v2 con descartes a cero). Cambian el contrato de la API (campos nuevos en el resumen y en los resultados) y `archivo.v1.json` (dos `$defs` nuevos, compatible). Se redespliegan 15 Lambdas (plan, sección 18.9).
- **Limitaciones conocidas:**
  - Importar en la **misma** cuenta un archivo antiguo duplica una transacción manual que se movió de fecha después de exportar (las manuales no tienen guarda `TXID#`).
  - Un recurrente cuyo día cae entre la exportación y la importación no genera ese mes en la cuenta nueva (exportar justo antes de importar).
  - El recuento de transacciones no distingue las que ya existían, ni las que transacciones rechace después por sus reglas (no informa de vuelta); las que deja fuera la validadora sí se cuentan (D10).
  - Un archivo con **más de 5.000 transacciones** se exporta entero pero no se puede importar (D8): sirve como copia y como CSV. La web lo avisa al descargarlo.
  - Un archivo manipulado solo puede perjudicar a la propia persona. Los meses que solo escribe el sistema (`ultimoMesGenerado`, `ultimoMesAvisado` y, desde el 21/12/2026, el mes de los ids `REC-`) no pueden ser posteriores al de la exportación ni al actual: el elemento se deja fuera con `mes-posterior`.
  - Con un permiso de S3 roto, un contexto ve un 403 y deja `parte-no-encontrada` en vez de fallar: la importación termina con la alerta visible y un `warning` en los logs con el código, pero sin reintento automático.
- Se actualizan `docs/arquitectura.md`, `docs/modelo-datos.md` (también: el ítem `PROFILE` no existe en el código, D9), `docs/eventos.md`, `docs/api.md`, `docs/producto.md` ("Privacidad") y `docs/uso.md`.
- **Aplazado el 21/12/2026** (plan 18; se hace lo que afecta a la migración y lo demás queda en "Pendiente" de `docs/estado.md`, por coste en tokens). Cada punto con su limitación mientras tanto:
  - **Borrar a una persona durante una importación grande** (18.4, paso 2b de la enmienda del ADR 0027): `borrar-usuario.sh` no espera a que se vacíe la cola de solicitudes. Regla de operación: no borrar a nadie mientras importa; el borrado es manual y somos pocas personas.
  - **Notificaciones del bucket en `apagar-app.sh` y `encender-app.sh`** (18.5): no se desactivan al apagar. Paso manual anotado en `docs/uso.md`.
  - **Pantalla** (18.6): sin el estado "Sigue importándose" con "Comprobar de nuevo", sin la región `role="status"` siempre montada, sin conservar la clave de `url-subida` ante un fallo de red y sin cancelar el sondeo al salir. Recargar la página lo resuelve; la importación sigue en el servidor y no se duplica nada.
  - **El 403 en `finanzas-portabilidad-archivos`** (`almacen_s3.py`, 18.3): sigue tratándose como "no está" en todas las lecturas, sin aviso en los logs. Los tres contextos sí avisan, y la exportación y la importación terminan en `FALLIDA` o `INCOMPLETA`, nunca en falso éxito.
  - **`PedirTransaccionesImportadas` no relee la importación cada 100 solicitudes** (18.4). Solo importa si se borra a la persona a mitad (ver el primer punto).

## Enmienda (mantenimiento 05, 21/12/2026): el ZIP rehecho por el Mac

- **Contexto:** en la primera prueba real, Safari descomprimió la descarga ("abrir archivos seguros") y el Finder la recomprimió: las tres entradas quedaron en `mis-datos-finanzas/` y aparecieron cuatro `__MACOSX/._*` (metadatos AppleDouble). El lector (R6) rechazaba toda entrada con `/`, así que la importación daba "El ZIP tiene entradas que no se pueden leer con seguridad". Le pasaría a cualquier persona con Mac al migrar.
- **Decisión:** se ignoran las entradas `__MACOSX/` y se acepta una única carpeta común (`datos.json` en la raíz o en `<carpeta>/`). Siguen rechazándose `..` en cualquier posición, `\`, rutas absolutas, carpetas anidadas o distintas y raíz y carpeta mezcladas; el tope de 10 entradas las cuenta todas. El lector sigue sin escribir a disco y solo lee `datos.json`, así que el *zip slip* no tiene dónde actuar; las barreras se mantienen como defensa en profundidad.
- **Alternativa descartada:** pedir a cada persona que desactive la opción de Safari. Es un fallo que aparecería justo al migrar, y explicarlo cuesta más que tolerarlo.
