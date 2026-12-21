# Mejora 05: exportar e importar los datos de cada persona (plan)

- **Rama:** `mejoras/05-exportar-datos` (desde `main` en `1612484`).
- **Fecha del plan:** 20/12/2026. Diseño general y decisiones D1 a D6 aprobados por el usuario el 20/12/2026 (`docs/estado.md`, "Mejora 05"); este documento los desarrolla. **Aprobado por el usuario el 20/12/2026, con D7 = A, D8 = A y D9 = A** (sección 15).
- **ADR:** 0036, portabilidad de datos (**aceptado, 20/12/2026**). Enmiendas **aceptadas**: ADR 0005 (portabilidad también pide transacciones) y ADR 0027 (el borrado vacía `<sub>/` del bucket nuevo).
- **Contratos escritos en este paso:** `contratos/api/openapi.yaml` (5 rutas), `contratos/eventos/ExportacionSolicitada.v1.json`, `contratos/eventos/ImportacionConfirmada.v1.json`, `contratos/eventos/TransaccionSolicitada.v1.json` (ampliación compatible) y `contratos/portabilidad/archivo.v1.json` (el archivo).
- **Comandos:** `docs/comandos/mejora-05.sh` (sin secretos; el ID de cuenta como `<CUENTA>`).
- **Actualización del 21/12/2026:** D10 (decisión del usuario) y correcciones de la primera pasada del `revisor`, en la **sección 18**. Donde 3.1, 3.4, 8, 12 o D8 digan otra cosa, manda la sección 18.

## 1. Objetivo

Que cada persona, desde "Mi cuenta", **descargue todos sus datos** en un archivo y los **vuelva a cargar** en otra instalación de la app (la cuenta de AWS nueva, hacia 03/2027, con un Cognito nuevo y por tanto un `sub` nuevo). La importación asigna los datos al usuario del token: no hay que reasignar ningún `sub`. **Reimportar no duplica nada.**

## 2. Alcance

### 2.1 Dentro
- Exportar (D2): **transacciones, plantillas, presupuestos y recurrentes**. Un ZIP con `datos.json` (versionado, para importar), `transacciones.csv` (para leer en Excel) y `LEEME.txt` (D1).
- Importar ese ZIP: validar, enseñar un resumen, confirmar y cargar, fusionando con lo que haya y **ganando lo existente** (D3), sin avisos de presupuesto por meses importados (D4).
- Cupo de 3 exportaciones y 3 importaciones al día por persona (D6). Bucket propio (D5).
- "Mi cuenta" en la web: exportar (estado y descarga) e importar (subida, resumen, confirmación y resultado).
- Privacidad: nada de contenido en logs; el borrado de una persona vacía el bucket nuevo (enmienda del ADR 0027).

### 2.2 Fuera (D2 y decisiones de este plan)
- Tickets, historial de importaciones CSV (`IMPORT#`, `SOLICITUDTX#`, `IMPHUELLA#`), resúmenes, copias de informes, copias de resumen-ia, marcas de uso de plantillas y conteos: o caducan, o **se recalculan solos** en la otra instalación a partir de los eventos de las transacciones importadas.
- El tema de la web (es una preferencia del dispositivo, en `localStorage`, `frontend/src/tema/tema.ts`).
- Migrar las cuentas de Cognito o las suscripciones de email: cada persona se da de alta en la instalación nueva con el código de invitación (ADR 0030).
- Importar un CSV del banco (ya existe, ADR 0020) o importar desde otras apps.

### 2.3 Pregunta sobre D2: el "perfil" no existe (D9)
D2 incluye "perfil (preferencias)". Al revisar el código: **ningún código escribe el ítem `USER#<sub>` / `PROFILE`** que describe `docs/modelo-datos.md` (solo aparece en fixtures de tests del borrado), y la única preferencia que hay (el tema) vive en el navegador. No hay nada que exportar. Recomendación: el formato v1 **no lleva perfil**; si algún día existe, entra en un `formatVersion` 2 con su upcaster (la importación acepta la versión actual y la anterior). Ver D9 en la sección 15. Esto además ahorra que transacciones consuma `ImportacionConfirmada`.

## 3. Diseño

### 3.1 Exportar

```
Navegador                         portabilidad                          contextos dueños
   │ POST /v1/portabilidad/exportaciones (Idempotency-Key, {id})
   ├──────────────────────────────► portabilidad-api
   │                                 ├─ cupo PORTCUPO#<día> (ADD condicional, máx. 3)
   │                                 └─ PutItem EXPORT#<id> PREPARANDO, partesEsperadas
   │ 202 + Location                           │ Streams (INSERT)
   │◄──────────────────────────────           ▼
   │                                 publicador-eventos ──► ExportacionSolicitada v1 (solo ids)
   │                                                              │ EventBridge (una regla por consumidor)
   │                               ┌───────────────┬──────────────┼───────────────┐
   │                               ▼               ▼              ▼               ▼
   │                    transacciones-    plantillas-     presupuestos-    recurrentes-
   │                    portabilidad      portabilidad    portabilidad     portabilidad
   │                    (Query TX#)       (TEMPLATE#)     (BUDGET#,        (REC#)
   │                               │               │       AVISOPRES#)    │
   │                               ▼               ▼              ▼               ▼
   │                S3 finanzas-portabilidad-<sufijo>/<sub>/exportaciones/<id>/<contexto>.parte.json
   │                                    (las 4, también vacías)
   │                                              │ notificación S3 (sufijo .parte.json), una por parte
   │                                              ▼
   │                                 portabilidad-archivos (montadora)
   │                                 ├─ List del prefijo: ¿están todas las de partesEsperadas? si no, termina
   │                                 ├─ Get y valida cada parte contra su $defs del contrato
   │                                 ├─ Put mis-datos-finanzas.zip (datos.json + transacciones.csv + LEEME.txt)
   │                                 ├─ UpdateItem PREPARANDO → LISTA (condicional), recuento y tamaño
   │                                 └─ borra las partes (si falla, el ciclo de vida a 1 día)
   │ GET /v1/portabilidad/exportaciones/{id} (cada 2 s)
   ├──────────────────────────────► portabilidad-api: LISTA → firma GET de 15 min (Content-Disposition)
   │ <a href=urlDescarga>  ─────────────────────────────────────────► S3 (descarga, navegación)
```

### 3.2 Importar

```
Navegador                         portabilidad                          contextos dueños
   │ POST /v1/portabilidad/importaciones/url-subida (Idempotency-Key, {id})
   ├──────────────────────────────► portabilidad-api: cupo, IMPORTCOMPLETA# ESPERANDO_ARCHIVO,
   │◄────────────────────────────── presigned POST (5 MB, application/zip, 5 min)
   │ POST multipart ─────────────► S3 <sub>/importaciones/<id>/archivo.subida.zip
   │                                              │ notificación S3 (sufijo .subida.zip)
   │                                              ▼
   │                                 portabilidad-archivos (validadora)
   │                                 ├─ ESPERANDO_ARCHIVO → VALIDANDO con el ETag (como ADR 0020, S-B1)
   │                                 ├─ Get If-Match; ZIP seguro; datos.json ≤ 10 MB; esquema y reglas
   │                                 ├─ Put <contexto>.import.json (4 partes, también vacías)
   │                                 ├─ VALIDANDO → BORRADOR (resumen, validadaEn) o → RECHAZADA (motivo)
   │                                 └─ borra la subida
   │ GET .../{id} → BORRADOR con resumen; la persona confirma (diálogo)
   │ POST .../{id}/confirmar (Idempotency-Key)
   ├──────────────────────────────► portabilidad-api: BORRADOR → CONFIRMADA (condicional, ≤ 12 h)
   │ 202                                      │ Streams (MODIFY a CONFIRMADA)
   │                                          ▼
   │                                 publicador-eventos ──► ImportacionConfirmada v1 (solo ids)
   │                       ┌──────────────────┬──────────────────┬───────────────┐
   │                       ▼                  ▼                  ▼               ▼
   │              portabilidad-eventos  plantillas-        presupuestos-   recurrentes-
   │              (Get transacciones.   portabilidad       portabilidad    portabilidad
   │               import.json)         Put TEMPLATE#      Put BUDGET#     Put REC#
   │              Put PORTSOLTX#<idTx>  attribute_not_     (+AVISOPRES#)   attribute_not_
   │              a 10/s, condicional   exists, límite 30  attr_not_exists exists, límite 30
   │              resultados.transacc.        │                  │               │
   │                       │                  ▼                  ▼               ▼
   │                       │        S3 <sub>/importaciones/<id>/<contexto>.resultado.json
   │                       │                  │ notificación S3 (sufijo .resultado.json)
   │                       │                  ▼
   │                       │        portabilidad-archivos (recogida): resultados.<contexto>;
   │                       │        con las 4, CONFIRMADA → COMPLETADA y borra las .import.json
   │                       ▼ Streams (INSERT de PORTSOLTX#)
   │              publicador ──► TransaccionSolicitada (source finanzas.portabilidad)
   │                             ──► cola finanzas-solicitudes-transacciones (MaximumConcurrency 2)
   │                             ──► solicitudes-transacciones: TX# + TXID# (attribute_not_exists)
   │                             ──► TransaccionRegistrada ──► proyectores (resúmenes recalculados)
```

### 3.3 Claves de S3 (bucket `finanzas-portabilidad-<sufijo>`)

| Clave | La escribe | La lee | Notificación |
|---|---|---|---|
| `<sub>/exportaciones/<id>/<contexto>.parte.json` | cada contexto dueño | montadora | sufijo `.parte.json` |
| `<sub>/exportaciones/<id>/mis-datos-finanzas.zip` | montadora | la persona (URL firmada por la API) | ninguna |
| `<sub>/importaciones/<id>/archivo.subida.zip` | la persona (presigned POST) | validadora | sufijo `.subida.zip` |
| `<sub>/importaciones/<id>/<contexto>.import.json` | validadora | su contexto (transacciones: portabilidad-eventos) | ninguna |
| `<sub>/importaciones/<id>/<contexto>.resultado.json` | plantillas, presupuestos, recurrentes | recogida | sufijo `.resultado.json` |

- `<contexto>` ∈ `transacciones`, `plantillas`, `presupuestos`, `recurrentes`. Los tres sufijos no se solapan (ninguno es sufijo de otro), así que S3 admite las tres configuraciones hacia la misma Lambda.
- `<sub>` siempre sale del token (API) o de la clave validada con `compartido.ids.es_sub` (eventos y S3), nunca del cuerpo ni del archivo.
- El nombre de cada objeto lleva su contexto: así la política IAM de cada rol solo puede tocar **su** parte (sección 9.1).

### 3.4 Estados

**Exportación (`EXPORT#`)**: `PREPARANDO` → `LISTA` (montadora, condicional) o `FALLIDA` (montadora, si una parte no tiene la estructura del contrato; desde D10 nunca por el contenido de un elemento ni por cantidad, sección 18.2). Calculados al leer (no se escriben): `FALLIDA` si sigue `PREPARANDO` a los 15 minutos de crearse; `CADUCADA` si está `LISTA` y han pasado 24 h desde `listaEn` (el ciclo de vida ya puede haber borrado el ZIP). Si la montadora termina después del plazo, gana el estado real (precedente: ADR 0020 y 0024, mantenimiento 01).

**Importación (`IMPORTCOMPLETA#`)**: `ESPERANDO_ARCHIVO` → `VALIDANDO` (con `etagArchivo`) → `BORRADOR` o `RECHAZADA`; `BORRADOR` → `CONFIRMADA` (API, condicional y antes de `validadaEn + 12 h`) → `COMPLETADA` (recogida, con las 4 partes). Calculados al leer: `RECHAZADA` si sigue `ESPERANDO_ARCHIVO` o `VALIDANDO` a los 30 minutos; `CADUCADA` si sigue `BORRADOR` pasadas las 12 h; `INCOMPLETA` si sigue `CONFIRMADA` a los 60 minutos de confirmarse. Las 12 h garantizan que las partes `.import.json` siguen ahí al confirmar (el ciclo de vida las borra entre 24 y 48 h después de crearlas).

### 3.5 Punto 1: qué Lambdas hacen falta (D7)

Hoy plantillas, presupuestos y recurrentes no tienen un consumidor de eventos que sirva (el contador de usos y las alertas tienen otro trabajo y otros permisos; recurrentes solo tiene el ejecutor programado), y transacciones solo tiene el consumidor de la cola.

**Recomendación (D7 = A): 7 Lambdas nuevas, 29 en total.**

| Contexto | Lambda | Disparador | Responsabilidad única |
|---|---|---|---|
| portabilidad | `finanzas-portabilidad-api` | HTTP | Pedir exportaciones e importaciones, consultar su estado y confirmar |
| portabilidad | `finanzas-portabilidad-archivos` | S3 | Reaccionar a lo que llega al bucket: montar el ZIP, validar la subida y recoger resultados (tres casos de uso, uno por sufijo) |
| portabilidad | `finanzas-portabilidad-eventos` | Evento | Pedir las transacciones de una importación confirmada (outbox `PORTSOLTX#`) |
| transacciones | `finanzas-transacciones-portabilidad` | Evento | Escribir la parte de transacciones de una exportación |
| plantillas | `finanzas-plantillas-portabilidad` | Evento | Exportar e importar las plantillas en formato portable |
| presupuestos | `finanzas-presupuestos-portabilidad` | Evento | Exportar e importar los presupuestos en formato portable |
| recurrentes | `finanzas-recurrentes-portabilidad` | Evento | Exportar e importar los recurrentes en formato portable |

Por qué así:
- **Una Lambda de eventos por contexto, con los dos eventos:** comparten contexto, disparador (una regla con dos `detail-type`) y tema (sus ítems en formato portable). La regla "una Lambda = un contexto y un tipo de disparador" lo permite y el handler solo traduce cada evento a su caso de uso (un archivo por caso de uso en `aplicacion/`).
- **No se amplían las Lambdas de eventos existentes** (opción B de D7): `alertas-presupuesto` tiene permiso para enviar emails y `contador-usos-plantillas` un trabajo muy concreto; darles S3 y escritura de `BUDGET#`/`TEMPLATE#` mezcla permisos y responsabilidades.
- **`portabilidad-eventos` consume un evento de su propio contexto.** Es la forma de colgar trabajo largo de la confirmación sin perder el outbox: la API no puede escribir 5.000 solicitudes en los 30 s de API Gateway, y escribirlas desde la propia petición sería un "guardé pero no pedí".
- **Concurrencia (10 en la cuenta):** el número de Lambdas no la gasta; lo que cuenta son las ejecuciones simultáneas. Exportar: 4 consumidores y hasta 4 montadoras durante segundos. Importar: 4 consumidores durante segundos; después, `portabilidad-eventos` ocupa 1 durante hasta 8 minutos y la cola de solicitudes 2 (su `MaximumConcurrency`), más los proyectores de cada transacción. Es el mismo perfil que la importación CSV de 500 filas (ADR 0020: 7 invocaciones frenadas y reintentadas, sin pérdidas), alargado. Riesgo en la sección 16.

### 3.6 Punto 2: cómo sabe la montadora que están todas

- `EXPORT#` guarda `partesEsperadas` (la lista que también viaja en el evento). Cada contexto escribe su parte **siempre**, aunque esté vacía (`{"formatVersion": 1, "plantillas": []}`).
- Cada parte dispara la montadora. Esta lee el ítem: si no está `PREPARANDO`, termina (ya está lista o fallida). Si lo está, lista `<sub>/exportaciones/<id>/` (`ListObjectsV2` con prefijo; S3 es fuertemente consistente desde 2020) y compara con `partesEsperadas`. Si falta alguna, termina sin hacer nada: la llegada de la última la volverá a disparar.
- **Sin bloqueo:** si llegan dos partes a la vez y las dos montadoras ven las 4, las dos montan. El ZIP es **determinista** (entradas ordenadas, fecha fija tomada de `creadoEn` de la exportación, JSON con claves ordenadas), así que escriben los mismos bytes; la transición `PREPARANDO → LISTA` es condicional y solo una gana. Como mucho se monta 4 veces un archivo de pocos cientos de KB.
- Si una montadora borra las partes mientras otra las lee, la segunda falla al leer, Lambda la reintenta, y el reintento ve `LISTA` y termina.
- **Plazo vencido:** calculado al leer (3.4). No hace falta una programación del Scheduler ni un ítem de vigilancia. Una parte que no llega (consumidor en su cola de fallidos) deja la exportación `FALLIDA` a la vista a los 15 minutos; la persona pide otra.

## 4. Modelo de datos nuevo (tabla `finanzas-datos`)

Todos en `PK = USER#<sub>`, con `tipoEntidad`, `schemaVersion`, `creadoEn`, `actualizadoEn` (salvo el contador, como `IMPORTCUPO#`).

| Entidad | Dueño | SK | Atributos |
|---|---|---|---|
| Exportación | portabilidad | `EXPORT#<id>` | `tipoEntidad = Exportacion`, schemaVersion 1. id (UUID v4 del cliente), estado (`PREPARANDO`, `LISTA`, `FALLIDA`), formatVersion, partesEsperadas (lista), listaEn, recuento (mapa: transacciones, plantillas, presupuestos, recurrentes), tamanoBytes, motivoFallo (código fijo), correlationId, expiraEn (2 días). Sin `version`: solo cambia por transiciones condicionales de estado (como `IMPORT#`, revisión de la etapa 6, Arch R3) |
| Importación de portabilidad | portabilidad | `IMPORTCOMPLETA#<id>` | `tipoEntidad = ImportacionCompleta`, schemaVersion 1. id, estado (`ESPERANDO_ARCHIVO`, `VALIDANDO`, `BORRADOR`, `RECHAZADA`, `CONFIRMADA`, `COMPLETADA`), etagArchivo, resumen (mapa: formatVersion, exportadoEn, recuento, primeraFecha, ultimaFecha), motivoRechazo (código fijo), validadaEn, confirmadaEn, resultados (mapa por contexto, cada uno escrito con `SET resultados.#c = :r` y `attribute_not_exists(resultados.#c)`: el primer resultado completo gana), correlationId, expiraEn (7 días). Sin `version` |
| Solicitud de transacción de portabilidad | portabilidad (outbox) | `PORTSOLTX#<idTx>` | `tipoEntidad = SolicitudTransaccionPortabilidad`, schemaVersion 1. La transacción pedida (con su nota, su origen y su origenId originales) e idImportacion. `attribute_not_exists`: si ya existe (otra importación de los últimos 30 días), cuenta como `yaPedida`; si existe con el **mismo** idImportacion (un reintento), cuenta como pedida (se sabe sin otra lectura con `ReturnValuesOnConditionCheckFailure = ALL_OLD`). Su `INSERT` lo publica el publicador como `TransaccionSolicitada`. expiraEn (30 días): a diferencia de `SOLICITUDTX#`, no hace falta que sea permanente, porque lo que impide duplicar es la guarda `TXID#` de transacciones, y así no se guarda una segunda copia de las notas para siempre |
| Cupo de portabilidad | portabilidad | `PORTCUPO#<YYYY-MM-DD>` | exportaciones e importaciones (contadores, máximo 3 cada uno, día UTC), expiraEn (2 días). `ADD` condicional, como `IMPORTCUPO#`. Sin `schemaVersion` (excepción de contadores, ADR 0035, punto 7) |

Ítems de otros contextos que escriben las Lambdas nuevas, **todos de su propio contexto**: `TEMPLATE#` (plantillas-portabilidad), `BUDGET#` y `AVISOPRES#` (presupuestos-portabilidad), `REC#` con su `GSI1PK`/`GSI1SK` (recurrentes-portabilidad). Cada uno con el repositorio y el formato de su contexto, `schemaVersion` actual, `version = 1` y `creadoEn` = el momento de la importación.

Upcasters: cadenas para `Exportacion`, `ImportacionCompleta` y `SolicitudTransaccionPortabilidad` (FF-12). El formato del archivo tiene su propio número (`formatVersion`), independiente del `schemaVersion` de los ítems: el archivo es un contrato público y estable, los ítems no salen nunca.

## 5. Eventos

| Evento | Productor | Consumidores | Se emite cuando... |
|---|---|---|---|
| `ExportacionSolicitada` v1 (nuevo) | publicador (traductor de portabilidad) | transacciones-, plantillas-, presupuestos-, recurrentes-portabilidad | `INSERT` de `EXPORT#` |
| `ImportacionConfirmada` v1 (nuevo) | publicador (traductor de portabilidad) | portabilidad-eventos, plantillas-, presupuestos-, recurrentes-portabilidad | `MODIFY` de `IMPORTCOMPLETA#` con `estado` viejo `BORRADOR` y nuevo `CONFIRMADA` |
| `TransaccionSolicitada` v1 (ampliado) | publicador (traductor de portabilidad) | solicitudes-transacciones (cola) | `INSERT` de `PORTSOLTX#` |

- Los dos eventos nuevos **solo llevan identificadores** (`id`, `formatVersion`, `partes`) y la envoltura: ningún dato financiero viaja por el bus ni acaba en sus colas de fallidos.
- `source = finanzas.portabilidad` en los tres.
- `TransaccionSolicitada` v1 se amplía de forma **compatible** (precedente: la entrada de recurrentes en la etapa 7, que también amplió la v1): `source` añade `finanzas.portabilidad`; `origen` admite los 5 valores (con importacion y recurrentes sigue fijado al suyo); `origenId` pasa a ser obligatorio salvo en `MANUAL`. Todo evento válido antes lo sigue siendo. El consumidor se despliega antes que el productor (sección 13.3).

## 6. Reglas de dominio resueltas (puntos 3, 4 y 5)

### R3. Avisos de presupuesto (D4), con el menor acoplamiento
- **Ya resuelto para los meses pasados:** `AvisarPresupuestosSuperados` no avisa nunca de un mes anterior al actual (`resumen.mes < mes_actual`, decisión D6 de la etapa 7). Importar meses viejos no manda nada, sin tocar nada.
- **El mes en curso:** la parte de presupuestos lleva, por presupuesto, `ultimoMesAvisado` (el mes de la marca `AVISOPRES#` más reciente, solo si es el mes de la exportación o posterior). Al importar, presupuestos-portabilidad escribe `AVISOPRES#<categoría>#<mes>` (`attribute_not_exists`, `expiraEn` como en el ADR 0022) para los meses que no sean anteriores al mes actual. Así la cuenta nueva sabe que ese aviso **ya se envió** y no lo repite.
- **Por qué así:** todo queda dentro de presupuestos (su dato, su marca, su Lambda). Las alternativas (marcar las transacciones importadas con un campo, una marca en `ResumenMensualRecalculado`, que informes sepa de dónde viene cada movimiento) obligaban a versionar eventos de transacciones e informes y a tocar tres contextos para un caso de una vez.
- **Lo que queda (aceptado):** las marcas se escriben en segundos y las transacciones llegan después, por la cola (unas 4 por segundo), así que en la práctica la marca está antes que el primer resumen recalculado; en el peor caso, un email repetido, que es el hueco que ya acepta el ADR 0022. Y si la cuenta nueva **ya tenía datos** del mes (fusión, D3) y la suma supera un presupuesto que en la cuenta vieja no se había superado, sí llega el aviso: es información nueva, no un aviso repetido.

### R4. El `origen` de las transacciones importadas
- **Se conservan `id`, `origen` y `origenId` originales** (enmienda del ADR 0005). La regla de ids sigue igual para todos (`IMP-` con `IMPORTACION`, `REC-` con `RECURRENTE`, ningún prefijo del sistema en los demás, `id = origenId` en `TICKET`).
- Toda transacción pedida por portabilidad deja **guarda `TXID#`**, también las manuales: repetir la importación nunca duplica, aunque se haya movido o borrado en la cuenta nueva.
- **`origenId` que apunta a algo que no existe:** es informativo (ADR 0005, punto 1). Efectos comprobados en el código:
  - `PLANTILLA`: las plantillas se importan con su mismo id, así que el contador de usos (`contador-usos-plantillas`, ADR 0018) las cuenta solo, en cualquier orden de llegada (marcas `USOPLANTILLA#` y recálculo). Si la plantilla no se importó (límite de 30), queda un conteo huérfano inofensivo que el borrado quita.
  - `TICKET`: los tickets no se exportan. `tickets-eventos` recibe `TransaccionRegistrada` con `origen = TICKET` y `MarcarConfirmado` ya es un no-op si el ticket no existe (`marcar_confirmado.py`, línea 4).
  - `RECURRENTE`: el recurrente se importa con su id; la guarda `TXID#REC-<id>-<mes>` refuerza R5.
  - `IMPORTACION`: el historial de importaciones CSV no se exporta. Si la persona vuelve a importar el mismo extracto del banco en la cuenta nueva, la `SOLICITUDTX#` no existe y el informe dirá "nuevas", pero la guarda `TXID#IMP-...` hace que transacciones no las duplique (`YA_PEDIDA`). El informe CSV cuenta de más; los datos están bien. Limitación documentada.
  - `huellas` de importación: las transacciones importadas que no son `IMPORTACION` generan sus `IMPHUELLA#` (ADR 0020, E8), así que un CSV posterior detecta posibles duplicadas como siempre.
- Alternativa descartada: un origen nuevo `PORTABILIDAD` (ver ADR 0036).

### R5. Recurrentes sin generación duplicada
- El archivo lleva `ultimoMesGenerado` y `fechaGenerada` (juntos o ninguno). recurrentes-portabilidad los conserva en el `REC#` nuevo.
- El `INSERT` de un `REC#` **no pide nada**: el traductor de recurrentes solo emite `TransaccionSolicitada` en un `MODIFY` que cambia la marca (ADR 0023, punto 6).
- El ejecutor solo marca con `ultimoMesGenerado < :mes`: si la cuenta vieja ya generó el mes en curso, la nueva no lo repite.
- Doble protección: la transacción `REC-<id>-<mes>` importada deja su guarda `TXID#`, así que aunque el ejecutor pidiera ese mes, transacciones respondería `YA_PEDIDA`.
- **La validadora rechaza** un `ultimoMesGenerado` posterior al mes de `exportadoEn` (y al mes actual): un archivo manipulado podría, si no, bloquear la generación de los meses futuros de la propia persona.
- `creadoEn` del `REC#` nuevo = el momento de la importación. Consecuencia (aceptada, ADR 0023): un recurrente cuyo día de este mes cae **entre** la exportación y la importación no genera ese mes ni en la cuenta vieja (ya se exportó) ni en la nueva (se creó después de su día). La guía dirá: exportar justo antes de importar.

### R6. Límites y validación (punto 6)
Ver la sección 8.

## 7. API y frontend (punto 9)

### 7.1 Rutas (contrato en `openapi.yaml`, etiqueta `portabilidad`)

| Método | Ruta | Respuesta | Notas |
|---|---|---|---|
| POST | `/v1/portabilidad/exportaciones` | 202 + `Location` | `Idempotency-Key`; cuerpo `{id}`; cupo 3/día (429 `cupo-agotado` con `Retry-After`) |
| GET | `/v1/portabilidad/exportaciones/{id}` | 200 | Con `LISTA`, `urlDescarga` (15 min) y `urlCaducaEn`; cada consulta firma una URL nueva |
| POST | `/v1/portabilidad/importaciones/url-subida` | 201 | `Idempotency-Key`; cuerpo `{id}`; presigned POST de 5 MB; cupo 3/día |
| GET | `/v1/portabilidad/importaciones/{id}` | 200 | Resumen en `BORRADOR`, resultados desde `CONFIRMADA` |
| POST | `/v1/portabilidad/importaciones/{id}/confirmar` | 202 | `Idempotency-Key`, sin cuerpo; naturalmente idempotente; 409 si no está en `BORRADOR` ni ya confirmada |

- Prefijos de idempotencia (FF-17): `portabilidad-api.exportar`, `portabilidad-api.url-subida`, `portabilidad-api.confirmar`, con `LeadingKeys` `portabilidad-api.*` en `finanzas-idempotencia`.
- El cupo D6 sigue el precedente de tickets (429 `cupo-agotado`, ADR 0024), no el de la importación CSV (409): es un límite de uso que se renueva con el día. Además aplica el cupo general de la API (300 escrituras y 3.000 lecturas al día, ADR 0019).
- Throttling por ruta (`infra/apigateway/stage.json`, FF-25): los dos `GET` a 5/10; los `POST`, el 1/5 por defecto.
- Ningún tipo de problema nuevo: se reutilizan `validacion`, `no-encontrada`, `conflicto`, `peticion-en-curso`, `clave-de-idempotencia-reutilizada` y `cupo-agotado`.
- CORS de la API: sin cambios (métodos `GET` y `POST`, cabecera `idempotency-key` y `Location` expuesta ya están; FF-23 lo comprueba).

### 7.2 "Mi cuenta" en la web
Una sección nueva **"Tus datos"** en `PantallaCuenta`, en un componente propio (`frontend/src/portabilidad/`), con el sistema de diseño de la v2 (ADR 0034) y sin dependencias nuevas.

- **Exportar:** botón "Descargar mis datos" → `POST` con `id` y `Idempotency-Key` generados antes del primer intento y conservados ante la duda (`comun/useEnvioIdempotente.ts`) → consulta cada 2 s (máximo 15 min) con un texto de estado ("Preparando tu archivo…") → con `LISTA`, el recuento ("312 movimientos, 6 plantillas, 4 presupuestos, 5 recurrentes") y un **enlace** "Descargar" (`<a href={urlDescarga}>`, navegación: no necesita `connect-src` ni CORS de `GET`). Si el enlace caducó (15 min), "Descargar" vuelve a consultar y usa la URL nueva. `FALLIDA`: "No se ha podido preparar. Vuelve a intentarlo." `CADUCADA`: ofrece pedir otra.
- **Importar:** selector de archivo (`accept=".zip,application/zip"`), con comprobación de tamaño en el navegador (5 MB) antes de pedir la URL → `POST url-subida` → subida con `api/subidaS3.ts` (como la importación CSV) → consulta cada 2 s → `BORRADOR`: resumen (recuento, de qué fecha a qué fecha, cuándo se exportó) y el aviso de D3 ("Si ya tienes alguno de estos datos, se conserva el tuyo. No se duplica nada.") → `DialogoConfirmacion` → `POST confirmar` con su `Idempotency-Key` → consulta hasta `COMPLETADA`, mostrando por tipo "nuevas / ya las tenías / no importadas" y, para las transacciones, que aparecen poco a poco. `RECHAZADA` muestra `motivoRechazo` (texto fijo). `INCOMPLETA`: "Algo no terminó; vuelve a importar el mismo archivo, no se duplicará nada."
- Cliente: `frontend/src/api/portabilidad.ts`, tipos generados de `openapi.yaml` (`esquema.d.ts`). 429 sin reintento automático, con el texto de "vuelve mañana".
- **CSP:** `connect-src` añade el origen del bucket nuevo (la subida es un `fetch`); la descarga es navegación y no lo necesita. Cambia la política de cabeceras de CloudFront (sección 13).
- **Accesibilidad:** estados anunciados con `role="status"`, errores con `role="alert"`, el enlace de descarga con texto propio (no "aquí"), contraste AA con los tokens del tema (ADR 0034). Sin atributo `style` en JSX (ESLint y test).
- No se hacen maquetas HTML nuevas: la sección reutiliza tarjeta, botones, lista de definiciones y diálogo ya existentes. Si el usuario quiere una maqueta antes, se añade en `docs/v2/maquetas/`.

## 8. Límites y validación (punto 6)

> **Desde D10 (21/12/2026):** estos límites son de la **importación**, y solo rechazan el archivo entero los de estructura, tamaño y las 5.000 transacciones. Lo demás se aplica a cada elemento (se deja fuera y se cuenta). Ver la sección 18.1.

| Límite | Valor | Dónde se impone |
|---|---|---|
| Tamaño de la subida | 5 MB (5.242.880 bytes) | S3 (`content-length-range` de la presigned POST) y la web antes de pedir la URL |
| Tipo de la subida | `application/zip`, clave fija `<sub>/importaciones/<id>/archivo.subida.zip` | condiciones de la presigned POST |
| Validez de la URL de subida | 5 minutos | presigned POST (como ADR 0020, E6) |
| `datos.json` descomprimido | 10 MB | validadora, contando los bytes **reales** al leer (no el tamaño declarado en el ZIP, que puede mentir) |
| Transacciones | 5.000 (D8) | esquema (`maxItems`) y validadora |
| Plantillas / recurrentes / presupuestos | 40 / 40 / 12 | esquema; al importar, el límite real de 30 de cada contexto |
| Textos | `nombre` 1 a 40, una línea; `nota` 1 a 500, varias líneas | esquema (longitud) y `compartido/texto.py` (caracteres de control, C1 y bidi), en la validadora y otra vez en el dominio de cada contexto |
| Ids | únicos en cada lista; transacciones `[A-Za-z0-9-]{1,128}` con su prefijo según el origen; plantillas y recurrentes UUID v4 | validadora |
| Meses que solo escribe el sistema | `ultimoMesGenerado`, `ultimoMesAvisado` y `fechaGenerada` no posteriores al mes de `exportadoEn` ni al actual | validadora |
| `formatVersion` | la actual (1) o la anterior; una mayor, `RECHAZADA` ("el archivo es de una versión más nueva de la app") | validadora |

**Protección contra ZIP bomb y archivos raros** (validadora; todo en memoria, nunca se extrae a disco):
- Como mucho 10 entradas en el ZIP; solo se lee `datos.json` (`transacciones.csv` y `LEEME.txt` se ignoran: el CSV es para personas, D1).
- Nombres sin `/`, `\` ni `..`; sin entradas cifradas (bit 0 del *flag*); método `STORED` o `DEFLATED`.
- Antes de leer, `file_size` declarado ≤ 10 MB; al leer, por trozos, contando bytes, y se aborta al pasar de 10 MB. Relación de compresión > 100:1, rechazo.
- `json.loads` con el texto ya acotado; un `RecursionError` (anidamiento absurdo) es `RECHAZADA`, no un error de la Lambda.
- Validación a mano en el dominio de portabilidad (como los lectores de eventos), con el JSON Schema como fuente de verdad en los tests (sección 12).
- **El archivo nunca lleva el `sub` ni campos internos:** el esquema está cerrado en todos los niveles y no tiene ninguna de esas propiedades (FF-28), y un test de integración exporta en moto y comprueba que el `sub` no aparece en ningún byte del ZIP.

**`transacciones.csv`** (D1, legible): UTF-8 con BOM, separador `;`, columnas `fecha;tipo;importe;categoria;metodo;naturaleza;concepto;etiquetas;origen`, con las convenciones del ADR 0020, E1 (fecha `dd/mm/aaaa`, importe con coma y signo, categoría por su nombre en español). **Inyección de fórmulas** (pendiente "Sec R8" de la etapa 6, que pedía revisarlo si algún día se exportaba): las celdas de texto (`concepto`, `etiquetas`) que empiecen por `=`, `+`, `-`, `@`, tabulador o retorno de carro llevan delante un `'`. Las etiquetas de las categorías se copian al dominio de portabilidad, con un test que las mantiene iguales que las de importación (precedente: etiquetas copiadas entre contextos, ADR 0023).

## 9. Seguridad, IAM y privacidad (puntos 7 y 8)

### 9.1 Permisos mínimos de cada rol nuevo
`B` = `finanzas-portabilidad-<sufijo>`. Todos llevan además: `logs:CreateLogStream` y `logs:PutLogEvents` en **su** grupo, `xray:PutTraceSegments` y `xray:PutTelemetryRecords` (`*`, el servicio no admite recursos; justificado con el `Sid`, FF-14). DynamoDB siempre sobre `table/finanzas-datos` con `ForAllValues:StringLike dynamodb:LeadingKeys = USER#*`.

| Rol | DynamoDB | S3 | Otros |
|---|---|---|---|
| `finanzas-portabilidad-api` | `GetItem`, `PutItem`, `UpdateItem` | `s3:PutObject` en `B/*/importaciones/*/archivo.subida.zip` (para firmar la subida); `s3:GetObject` en `B/*/exportaciones/*/mis-datos-finanzas.zip` (para firmar la descarga) | `finanzas-idempotencia`: `GetItem`, `PutItem`, `UpdateItem`, `DeleteItem` con `LeadingKeys portabilidad-api.*`; el cupo diario (`cupo#*`, mismos atributos que las otras APIs) |
| `finanzas-portabilidad-archivos` | `GetItem`, `UpdateItem` | `s3:GetObject` en `B/*/exportaciones/*/*.parte.json`, `B/*/importaciones/*/archivo.subida.zip` y `B/*/importaciones/*/*.resultado.json`; `s3:PutObject` en `B/*/exportaciones/*/mis-datos-finanzas.zip` y `B/*/importaciones/*/*.import.json`; `s3:DeleteObject` en `B/*/exportaciones/*/*.parte.json`, `B/*/importaciones/*/archivo.subida.zip` y `B/*/importaciones/*/*.import.json`; `s3:ListBucket` en `B` con `StringLike s3:prefix` `*/exportaciones/*` (saber qué partes hay; sin él, S3 da 403 en vez de 404) | `sqs:SendMessage` a `finanzas-portabilidad-fallidos` |
| `finanzas-portabilidad-eventos` | `GetItem`, `PutItem`, `UpdateItem` | `s3:GetObject` en `B/*/importaciones/*/transacciones.import.json` | `sqs:SendMessage` a `finanzas-portabilidad-fallidos` |
| `finanzas-transacciones-portabilidad` | `Query` (solo lectura) | `s3:PutObject` en `B/*/exportaciones/*/transacciones.parte.json` | `sqs:SendMessage` a su cola de fallidos |
| `finanzas-plantillas-portabilidad` | `Query`, `PutItem` | `s3:PutObject` en `B/*/exportaciones/*/plantillas.parte.json` y `B/*/importaciones/*/plantillas.resultado.json`; `s3:GetObject` en `B/*/importaciones/*/plantillas.import.json` | ídem |
| `finanzas-presupuestos-portabilidad` | `Query`, `PutItem` | lo mismo con `presupuestos` | ídem |
| `finanzas-recurrentes-portabilidad` | `Query`, `PutItem` | lo mismo con `recurrentes` | ídem |

- **Cambia** el rol `finanzas-solicitudes-transacciones`: nada (ya puede escribir `TX#` y `TXID#`). Cambia la **regla** `finanzas-solicitudes-transacciones` (su patrón añade `finanzas.portabilidad`) y nada más.
- **Confianza** de los 7: solo `lambda.amazonaws.com` (FF-15).
- **Corte de Budgets (ADR 0019, FF-16):** los 7 roles nuevos entran en `infra/politicas/finanzas-budgets-accion/permisos.json` y en la lista de roles de la acción de Budgets (`update-budget-action`). Sin eso, el corte no pararía S3 ni DynamoDB en estas Lambdas.
- `LeadingKeys USER#*` no limita la SK (riesgo aceptado, `docs/estado.md`, "Pendiente"): que cada rol solo escriba sus prefijos lo garantizan el código y los tests.
- Riesgo de IAM conocido: S3 no puede limitar el `<sub>` de la clave por persona (el rol no conoce al usuario final, lección de la etapa 3); lo garantiza el código (`es_sub` y la clave construida por el servidor).

### 9.2 El bucket
- `finanzas-portabilidad-<sufijo aleatorio>`, en `eu-south-2`.
- **Block Public Access** con los 4 en `true` (además del de la cuenta, mejora 04, H-23).
- **Cifrado SSE-S3** (`AES256`, sin KMS propio, CLAUDE.md 4) explícito; propiedad `BucketOwnerEnforced` (sin ACL).
- Política: solo TLS (`aws:SecureTransport = false` → Deny), como los otros buckets.
- **Sin versionado** (lo borrado se borra de verdad, como en los otros dos).
- **Ciclo de vida:** expirar todo a **1 día** y abortar subidas multiparte a 1 día (como importaciones; S3 redondea a la medianoche UTC siguiente, así que como mucho unos 2 días).
- **CORS:** `POST` desde los dos orígenes de CloudFront (producción y staging), cabeceras `*`, como el bucket de importaciones. Sin `GET` (la descarga es navegación). `scripts/cors-desarrollo.sh` lo incluye.
- **Notificaciones:** tres configuraciones `s3:ObjectCreated:*` hacia `finanzas-portabilidad-archivos`, por sufijo (3.3). Antes, `add-permission` de `s3.amazonaws.com` con `SourceArn` del bucket y `SourceAccount`.
- `scripts/apagar-app.sh` y `encender-app.sh` desactivan y restauran estas notificaciones (precedente: ADR 0020, E10).

### 9.3 Privacidad
- **Logs:** nunca contenido (ni importes, ni notas, ni nombres, ni el `sub`); solo el id de la exportación o importación como `correlation_id`, estados, recuentos y códigos de motivo. Los errores con `compartido/errores_en_logs.py` (FF-26). Métricas sin `sub`: `ExportacionesListas`, `ImportacionesConfirmadas`, `ImportacionesRechazadas` (con dimensión `motivo`), `TransaccionesPedidasPorPortabilidad`.
- **Lo que dura cada cosa:** partes y ZIP de exportación ≤ 1 día (la montadora borra las partes al montar); la subida se borra al validar; las partes `.import.json` se borran al completar (o a 1 día); los ítems `EXPORT#` 2 días e `IMPORTCOMPLETA#` 7 días (solo recuentos); `PORTSOLTX#` 30 días (copia de cada transacción pedida, con nota, como `SOLICITUDTX#` pero con caducidad).
- **Colas de fallidos:** los eventos de portabilidad no llevan datos; la cola de la Lambda de archivos guarda como mucho la clave de S3 (con el `sub`), sin contenido. `TransaccionSolicitada` sigue con la excepción conocida del ADR 0020, E5 (la nota en la cola de solicitudes y su cola de fallidos, 4 días, SSE-SQS).
- **El enlace de descarga** da acceso a todos los datos de la persona durante 15 minutos a quien lo tenga: la web nunca lo registra ni lo comparte, y la guía avisa de no reenviarlo. La URL firmada con credenciales temporales de Lambda puede caducar antes si caducan esas credenciales; la web lo resuelve volviendo a consultar.
- **Borrado (enmienda del ADR 0027):** `borrar-usuario.sh` vacía también `<sub>/` del bucket de portabilidad.
- `docs/producto.md`, "Privacidad", añade un apartado "Exportar e importar" (lo escribe el `documentador`).

## 10. Publicador de eventos

- Traductor nuevo en `contextos/portabilidad/publicacion/traductor.py`, registrado en `plataforma/publicador/entrada/dependencias.py` para tres `tipoEntidad`: `Exportacion` (solo `INSERT` → `ExportacionSolicitada`), `ImportacionCompleta` (solo `MODIFY` de `BORRADOR` a `CONFIRMADA` → `ImportacionConfirmada`) y `SolicitudTransaccionPortabilidad` (solo `INSERT` → `TransaccionSolicitada` con `source = finanzas.portabilidad`). Todo lo demás devuelve `None`.
- **Filtro del mapeo de Streams** (`infra/eventos/filtro-publicador.json`): de 2 a 4 patrones (el máximo son 5), para no invocar al publicador en cada cambio de estado ni con los borrados por TTL:
  - `{"eventName":["INSERT"],"dynamodb":{"NewImage":{"tipoEntidad":{"S":["Exportacion","SolicitudTransaccionPortabilidad"]}}}}`
  - `{"eventName":["MODIFY"],"dynamodb":{"NewImage":{"tipoEntidad":{"S":["ImportacionCompleta"]},"estado":{"S":["CONFIRMADA"]}}}}`
  - Los dos de siempre, sin cambios.
  El traductor comprueba igualmente el estado viejo (`BORRADOR`): los `MODIFY` de resultados mientras está `CONFIRMADA` pasan el filtro pero no publican nada.
- Orden de despliegue (precedente del ADR 0023): **primero el código del publicador, después el filtro**.

## 11. Fitness functions (punto 10, ADR 0035)

Se amplían solas al aparecer el contexto (sin cambiar el test, solo los datos que ya descubren): FF-02 (capas), FF-03 (contextos que no se importan), FF-04, FF-05, FF-06, FF-07, FF-09b (las 5 rutas, idempotencia en los 3 `POST`), FF-11 (eventos nuevos cerrados y versionados), FF-14, FF-15, FF-16 (los 7 roles, en cuanto existan sus `infra/politicas/*/confianza.json`), FF-17 (prefijo `portabilidad-api.*`), FF-18, FF-20 (cupo en la API nueva), FF-23, FF-24, FF-25 (los 2 `GET` nuevos a 5/10), FF-26.

Se **ajustan**:
- **FF-12:** cadenas de upcasters para `Exportacion`, `ImportacionCompleta` y `SolicitudTransaccionPortabilidad`, documentadas en `docs/modelo-datos.md`; `PORTCUPO#` entra en `EXCEPCIONES` como contador con TTL (ADR 0035, punto 7).
- **FF-22:** si fija la lista exacta de `connect-src`, se actualiza con el origen del bucket nuevo (añadir un origen concreto no es relajar la CSP; `*` o `https:` sí lo serían).

**Nuevas** (cada una con su test del comprobador con un ejemplo malo sintético y la prueba de mutación del hilo principal, ADR 0035, punto 4):
- **FF-27, S3 por contexto:** en `infra/politicas/`, toda sentencia sobre el bucket de portabilidad de un rol `finanzas-<contexto>-portabilidad` solo nombra objetos que terminan en `/<contexto>.parte.json`, `/<contexto>.import.json` o `/<contexto>.resultado.json` de **su** contexto; y ningún rol que no sea de portabilidad tiene `s3:ListBucket` ni `s3:GetObject` sobre `mis-datos-finanzas.zip` o `archivo.subida.zip`.
- **FF-28, archivo sin campos internos:** `contratos/portabilidad/archivo.v1.json` tiene `additionalProperties: false` en cada objeto y ninguna propiedad de la lista prohibida (`PK`, `SK`, `GSI1PK`, `GSI1SK`, `sub`, `usuarioId`, `schemaVersion`, `version`, `correlationId`, `expiraEn`, `creadoEn`, `actualizadoEn`).
- **FF-29, borrado completo:** cada bucket de `infra/s3/<nombre>/` que guarda claves `<sub>/` (todos salvo los de la web) aparece en `scripts/borrar-usuario.sh`.
- **FF-30, traductores y filtro:** cada `tipoEntidad` de `TRADUCTORES` (publicador) aparece en algún patrón de `infra/eventos/filtro-publicador.json`, y cada `tipoEntidad` del filtro tiene traductor. Hoy lo pide un comentario de `dependencias.py`; con 7 tipos, mejor un test.

## 12. Plan de pruebas para el `tester` (punto 11)

Todos los tests nacen en rojo por el motivo correcto. Los datos son ficticios (`prueba-a`, `prueba-b`, UUID inventados).

### 12.1 Unitarios (dominio y casos de uso con puertos falsos)
**portabilidad / dominio**
- `Exportacion`: transiciones válidas (`PREPARANDO → LISTA`, `PREPARANDO → FALLIDA`) y rechazo de las demás; `visible_en(ahora)`: `FALLIDA` a los 15 min exactos (límite: 14:59 sigue `PREPARANDO`, 15:00 ya no); `CADUCADA` a las 24 h de `listaEn`; una `LISTA` real gana aunque haya pasado el plazo de preparación.
- `ImportacionCompleta`: transiciones (incluida `BORRADOR → CONFIRMADA` solo antes de `validadaEn + 12 h`: 11:59:59 sí, 12:00:00 no); estados calculados (`RECHAZADA` a los 30 min sin validar, `CADUCADA`, `INCOMPLETA` a los 60 min de confirmar con 3 de 4 resultados; con 4 de 4 es `COMPLETADA` aunque haya pasado el plazo).
- `partes_completas(esperadas, presentes)`: todas, falta una, sobra una desconocida (se ignora), lista vacía.
- Validador del archivo: un archivo válido mínimo (listas vacías) y uno completo; cada regla en rojo por separado: `formatVersion` 0, 2 (más nueva) y ausente; `app` distinto; campo desconocido en la raíz y dentro de una transacción; `sub` o `usuarioId` en cualquier nivel; 5.000 transacciones (vale) y 5.001 (no); 40 y 41 plantillas; 12 y 13 presupuestos; ids repetidos en cada lista; presupuesto repetido por categoría; `REC-` con origen `MANUAL`; `IMP-` con `RECURRENTE`; UUID con `RECURRENTE`; `TICKET` con `id ≠ origenId`; `MANUAL` con `origenId`; `PLANTILLA` sin `origenId`; gasto sin `naturalezaGasto`; ingreso con ella; categoría de ingreso en un gasto; importe 0, 100.000.000 (vale) y 100.000.001; `nota` de 500 (vale) y 501; nombre de 40 y 41; nota con bidi (`\u202e`), con C1 (`\x9b`) y con un salto de línea (vale en nota, no en nombre); `ultimoMesGenerado` sin `fechaGenerada`; `ultimoMesGenerado` posterior al mes de `exportadoEn`; `ultimoMesAvisado` futuro; fechas imposibles (`2027-02-30`).
- Lector seguro del ZIP: sin `datos.json`; 11 entradas; nombre con `../`; entrada cifrada; `file_size` declarado de 10 MB + 1; `file_size` declarado pequeño pero contenido real mayor de 10 MB (el contador de bytes lo corta); relación > 100:1; JSON con 10.000 niveles de anidamiento (`RECHAZADA`, no excepción); bytes que no son ZIP.
- Montaje: `datos.json` determinista (mismas partes → mismos bytes del ZIP, dos veces); `transacciones.csv` con BOM, cabecera exacta, fecha `dd/mm/aaaa`, importe `-12,50` y `1.250,00`, categoría en español; **inyección de fórmulas**: conceptos `=1+1`, `+34...`, `-5`, `@SUMA`, `\tX` salen con `'` delante, y uno normal sin él.
- Upcaster del formato: la cadena existe y hoy es la identidad (v1).
**portabilidad / aplicación**
- `PedirExportacion`: cupo (3 vale, la 4.ª da `CupoAgotado` con segundos hasta medianoche UTC), id repetido (`conflicto`).
- `MontarExportacion`: no hace nada si faltan partes; no hace nada si no está `PREPARANDO`; con todas, monta, escribe y pasa a `LISTA`; dos montadoras a la vez: una transición gana y la otra no es un error; parte que no cumple el contrato → `FALLIDA` con el código del contexto.
- `ValidarImportacion`: reserva por ETag (un ETag distinto con `VALIDANDO` no entra); `BORRADOR` con resumen correcto (recuento, primera y última fecha, `null` sin transacciones); `RECHAZADA` con el motivo fijo de cada caso; escribe las 4 partes también vacías; borra la subida en los dos casos.
- `ConfirmarImportacion`: `BORRADOR` → `CONFIRMADA`; ya `CONFIRMADA` o `COMPLETADA` → devuelve el estado sin escribir; `RECHAZADA`, `CADUCADA` o sin validar → `conflicto`.
- `PedirTransaccionesImportadas`: escribe una solicitud por transacción; la que ya existe de **otra** importación cuenta `yaPedidas`; la que ya existe de **esta** (reintento) cuenta `pedidas`; ritmo de 10/s con un reloj falso (no duerme de verdad); guarda el resultado solo una vez.
- `RecogerResultado` y `CompletarSiProcede`: con 3 de 4 no completa; con 4 completa y borra las partes; un resultado repetido no cambia el primero.
**transacciones**
- `leer_solicitud`: `finanzas.portabilidad` acepta los 5 orígenes; `MANUAL` sin `origenId` vale solo con portabilidad; con `finanzas.importacion` y `MANUAL` sigue siendo `SolicitudNoValida`; `finanzas.recurrentes` con `IMPORTACION` sigue fallando (regresión).
- `CrearTransaccionSolicitada`: con portabilidad, cualquier origen con su regla de id; `REC-` con `MANUAL` → `OrigenNoSolicitable`; deja guarda también en `MANUAL`.
- `ExportarTransacciones`: mapea cada `TX#` al formato portable (sin `version`, `correlationId` ni fechas técnicas; `nota` y `origenId` solo si existen); paginación de 100 en 100 con pausa (techo de 50 lecturas/s); sin transacciones → parte vacía.
**plantillas, presupuestos y recurrentes**
- Exportar: formato portable exacto y parte vacía.
- Importar: nueva (`nuevas`), ya existente por id o categoría (`yaExistian`, la de la cuenta no cambia), dato inválido para su dominio (`noImportadas`, motivo `datos-no-validos`), límite: con 25 existentes y 10 en el archivo se crean 5 y 5 son `limite-alcanzado`; parte que no existe (caducada) → resultado con `parte-no-encontrada`.
- Presupuestos: `ultimoMesAvisado` del mes actual deja la marca `AVISOPRES#`; uno de un mes pasado no deja nada; exportar toma la marca más reciente no anterior al mes actual.
- Recurrentes: conserva `ultimoMesGenerado` y `fechaGenerada`; `version = 1`; `GSI1PK` con el día en dos cifras.

### 12.2 Integración con moto (S3 incluido)
- **Cadena de exportación completa:** ítem `EXPORT#` → traductor → las 4 Lambdas de contexto (llamando a sus handlers con el evento) → objetos en S3 → montadora por cada notificación → ZIP en S3 y `LISTA`. Abrir el ZIP: 3 entradas, `datos.json` válido contra el JSON Schema, **el `sub` no aparece en ningún byte**.
- **Cadena de importación:** subida → validadora → partes → confirmación → eventos → consumidores → resultados → `COMPLETADA`; las solicitudes `PORTSOLTX#` en la tabla; con el stream de moto, `TransaccionSolicitada` llega a la cola y `solicitudes-transacciones` crea `TX#` y `TXID#`.
- **Reimportar el mismo archivo:** 0 transacciones nuevas en `TX#`, `yaExistian` en todo lo demás.
- **Ida y vuelta:** exportar de `prueba-a`, importar en `prueba-b`, exportar de `prueba-b`: los dos `datos.json` son iguales salvo `exportadoEn` (y el orden, que el montaje fija).
- Repositorios: `IMPORTCOMPLETA#` con `resultados.#c` y `attribute_not_exists`; `PORTSOLTX#` con `ALL_OLD`; `ListObjectsV2` con prefijo; `GetObject` con `IfMatch` (412 con otro ETag); `PutObject` con `IfNoneMatch: *` del resultado (moto lo admite; si no, se documenta y se prueba con el Stubber).
- Presigned POST y GET: condiciones de tamaño y tipo en la política firmada; `ResponseContentDisposition` en la URL; caducidad de 15 min.
- Borrado: con tres buckets, la simulación lista los objetos de portabilidad y el borrado los quita.

### 12.3 Contratos
- Cada evento nuevo: productor (traductor) y consumidores contra su esquema; un evento con un campo de más falla (`unevaluatedProperties`).
- `TransaccionSolicitada` ampliado: los ejemplos de importacion y recurrentes de siempre siguen validando (compatibilidad); uno de portabilidad con `MANUAL` sin `origenId` valida; uno de importacion con `MANUAL` no.
- `archivo.v1.json`: **la misma batería** de archivos válidos e inválidos de 12.1 pasa por el validador a mano y por el JSON Schema, con el mismo veredicto (salvo las reglas que el esquema no puede expresar, marcadas en la batería). El registro de esquemas de los tests carga `contratos/portabilidad/` y la referencia a `comun.v1.json`.
- Partes: lo que escribe cada contexto valida contra su `$defs/Parte*`; `ResultadoDeParte` también.
- API: las respuestas de los handlers contra `openapi.yaml` (202 con `Location`, 201, 409, 429 con `Retry-After`, 404).
- Listas: las etiquetas de categorías del CSV de portabilidad iguales que las de importación.

### 12.4 Vitest (frontend)
- `api/portabilidad.ts`: rutas, `Idempotency-Key` en los 3 `POST`, conservar `id` y clave ante la duda (red, 5xx) y cambiarlos tras éxito o 422.
- Exportar: estados (`PREPARANDO` con `role="status"`, `LISTA` con recuento y enlace, `FALLIDA`, `CADUCADA`), el enlace es un `<a>` con la URL (no `fetch`), renovar el enlace volviendo a consultar, dejar de consultar a los 15 min, 429 sin reintento con su mensaje.
- Importar: rechaza en el navegador un archivo de 5 MB + 1 sin pedir URL; subida con todos los campos y `file` el último; `BORRADOR` con resumen y aviso de D3; el diálogo; confirmar dos veces seguidas solo envía una petición (botón desactivado y promesa compartida); `COMPLETADA` con resultados por tipo; `RECHAZADA` con el motivo; `INCOMPLETA`.
- Sin atributo `style`; contraste de los textos nuevos con los tokens de cada tema (como en la mejora 03).

### 12.5 E2E en staging (paso 5, hilo principal)
Con las cuentas `prueba-a` y `prueba-b` (sin email real), creadas para la prueba y borradas al final con `borrar-usuario.sh` (en los tres buckets):
1. Datos de `prueba-a`: unas 50 transacciones de 3 meses (manuales, de plantilla, de recurrente y alguna con nota con tildes), 3 plantillas, 2 presupuestos (uno superado este mes, para que haya marca de aviso) y 2 recurrentes (uno ya generado este mes).
2. Exportar de `prueba-a`: 202, `LISTA` en segundos, descargar el ZIP, abrirlo: `datos.json` válido, el CSV se abre en Excel con tildes, **el `sub` no aparece**.
3. **Misma `Idempotency-Key`** en el `POST` de exportación: misma respuesta, el cupo no baja. Una 4.ª exportación del día: 429 con `Retry-After`.
4. **Enlace caducado:** esperar 15 min (o firmar con una caducidad corta en una invocación de prueba), la URL da 403; volver a consultar da una nueva que funciona.
5. Importar en `prueba-b` (vacía): `BORRADOR` con el recuento correcto; confirmar con la misma `Idempotency-Key` dos veces (una sola confirmación); `COMPLETADA`; tras unos minutos, los **resúmenes de los 3 meses de `prueba-b` son iguales** a los de `prueba-a` (`GET /v1/informes/resumen`); plantillas con sus `usos`; ningún email de presupuesto en `prueba-b` (comprobar la métrica de envíos o que no se publicó en `finanzas-avisos`); el recurrente no se genera otra vez este mes.
6. **Reimportar** el mismo archivo en `prueba-b`: `yaExistian` y `yaPedidas`, ninguna transacción nueva (recuento de `GET /v1/transacciones` de cada mes igual).
7. **Archivo inválido:** un ZIP con un `datos.json` con un campo de más → `RECHAZADA` con su motivo; un archivo de 5 MB + 1 → S3 lo rechaza (403/400 del POST) y la importación queda `ESPERANDO_ARCHIVO` y luego `RECHAZADA` visible; un ZIP bomb sintético pequeño → `RECHAZADA`, sin errores de Lambda.
8. Colas de fallidos vacías (las 5 nuevas y las de siempre); en los logs (Logs Insights, solo `stats count(*)` por nombres de campo) 0 coincidencias de `nota`, `importeCentimos`, `nombre` o el `sub`.
9. CORS: la subida funciona desde staging y producción; la descarga, desde las dos.

## 13. Recursos de AWS (punto 12; paso 4, hilo principal con confirmación)

Etiquetas en todo: `Proyecto=finanzas-app`, `Etapa=v2-05`, `Contexto=<contexto>` (`portabilidad`, `transacciones`, `plantillas`, `presupuestos` o `recurrentes`), `GestionadoPor=cli`. Todo en `docs/registro-recursos.md` y `docs/comandos/mejora-05.sh`.

### 13.1 Crear
**S3**
1. Bucket `finanzas-portabilidad-<sufijo>` (`create-bucket`, `LocationConstraint=eu-south-2`), con `put-bucket-tagging`.
2. `put-public-access-block` (4 en `true`).
3. `put-bucket-encryption` (SSE-S3, `AES256`).
4. `put-bucket-ownership-controls` (`BucketOwnerEnforced`).
5. `put-bucket-policy` (`infra/s3/portabilidad/politica.json`: solo TLS).
6. `put-bucket-lifecycle-configuration` (`infra/s3/portabilidad/ciclo-de-vida.json`: 1 día y multiparte a 1 día).
7. `put-bucket-cors` (`infra/s3/portabilidad/cors.json`).
8. `put-bucket-notification-configuration` (`infra/s3/portabilidad/notificacion.json`: 3 configuraciones), **después** del permiso 26.

**SQS** (SSE-SQS, retención 4 días, ADR 0016)
9. `finanzas-portabilidad-fallidos` (Lambda de archivos y de eventos, y DLQ de la regla de portabilidad-eventos), con su política (`infra/politicas/finanzas-portabilidad-eventos/cola-fallidos.json`: solo esa regla).
10. a 13. `finanzas-transacciones-portabilidad-fallidos`, `finanzas-plantillas-portabilidad-fallidos`, `finanzas-presupuestos-portabilidad-fallidos`, `finanzas-recurrentes-portabilidad-fallidos`, cada una con su política (solo su regla).

**IAM** (por cada uno de los 7 roles de la sección 9.1)
14. a 20. `create-role` con `infra/politicas/<rol>/confianza.json` y etiquetas; `put-role-policy` en línea con `permisos.json` (validada antes con `accessanalyzer validate-policy`).
21. `finanzas-budgets-accion`: `put-role-policy` con los 7 ARN nuevos; y `update-budget-action` con la lista de roles ampliada (29).

**CloudWatch Logs**
22. 7 grupos `/aws/lambda/<función>` con retención de 7 días y etiquetas, **antes** de crear cada función.

**Lambda** (Python 3.13, arm64, capa gestionada de Powertools, X-Ray activo)
23. Las 7 funciones. Memoria 256 MB salvo `finanzas-portabilidad-archivos` (512 MB: abre el ZIP y el JSON en memoria). Tiempo máximo: API 29 s; archivos 60 s; contextos 60 s; `finanzas-portabilidad-eventos` 900 s (5.000 a 10/s son unos 500 s). Variables: `TABLA`, `BUCKET_PORTABILIDAD`, y en la API además `TABLA_IDEMPOTENCIA`, `CUPO_ESCRITURAS_DIA`, `CUPO_LECTURAS_DIA`, `CUPO_EXPORTACIONES_DIA=3`, `CUPO_IMPORTACIONES_DIA=3`; `POWERTOOLS_SERVICE_NAME` en todas.
24. `put-function-event-invoke-config` en las 6 asíncronas: 2 reintentos, 1 h de edad máxima, `OnFailure` a su cola.

**EventBridge** (bus `finanzas-eventos`)
25. 5 reglas con su patrón (`infra/eventos/patron-portabilidad-*.json`) y su destino con `RetryPolicy` por defecto y `DeadLetterConfig` a su cola: `finanzas-transacciones-portabilidad` (`ExportacionSolicitada`), `finanzas-plantillas-portabilidad`, `finanzas-presupuestos-portabilidad` y `finanzas-recurrentes-portabilidad` (los dos `detail-type`), `finanzas-portabilidad-eventos` (`ImportacionConfirmada`). `add-permission` de `events.amazonaws.com` en cada función con el `SourceArn` de su regla.

**Permisos de invocación**
26. `add-permission` de `s3.amazonaws.com` en `finanzas-portabilidad-archivos` (`SourceArn` del bucket, `SourceAccount`).
27. `add-permission` de `apigateway.amazonaws.com` en `finanzas-portabilidad-api` (`SourceArn` de la API y sus rutas).

**API Gateway**
28. Integración Lambda (payload 2.0) hacia `finanzas-portabilidad-api`.
29. 5 rutas con el authorizer `finanzas-cognito`.
30. `stage.json`: los 2 `GET` a 5/10 (los `POST` heredan 1/5).

### 13.2 Cambiar
31. **Mapeo de Streams** del publicador: `FilterCriteria` con los 4 patrones (sección 10), **después** de desplegar su código.
32. **Regla** `finanzas-solicitudes-transacciones`: patrón con `finanzas.portabilidad` (`infra/eventos/patron-solicitudes.json`), **después** de desplegar `finanzas-solicitudes-transacciones`.
33. **CloudFront:** política de cabeceras (`infra/cloudfront/cabeceras-seguridad.json`), `connect-src` con el origen del bucket nuevo. Afecta a producción y a staging si comparten la política (comprobarlo con `get-distribution-config`).
34. Alarma `finanzas-lambda-errores`: **sin cambios** (suma `Errors` de toda la cuenta, así que ya cubre las funciones nuevas). No se crean alarmas: ya hay 10 (las gratuitas).

### 13.3 Despliegues y orden
1. **Consumidor antes que productor:** redesplegar `finanzas-solicitudes-transacciones` (acepta `finanzas.portabilidad`) y cambiar su regla (32).
2. Crear las 4 Lambdas de contexto y sus reglas (consumidores de los eventos nuevos).
3. Crear bucket, colas, `finanzas-portabilidad-archivos`, `finanzas-portabilidad-eventos` y sus reglas y notificaciones.
4. Redesplegar el **publicador** (traductor de portabilidad) y **después** su filtro (31).
5. Crear `finanzas-portabilidad-api`, integración y rutas (la funcionalidad queda accesible solo ahora).
6. CSP de CloudFront y la web (staging al fusionar; producción con la etiqueta `v2.2.0`).

**Lambdas existentes a redesplegar** (su zip cambia; deriva 0 con `scripts/comprobar-deriva.sh`, que pasa a 29 funciones): `finanzas-transacciones-api` y `finanzas-solicitudes-transacciones` (zip de transacciones); `finanzas-plantillas-api` y `finanzas-contador-usos-plantillas` (plantillas); `finanzas-presupuestos-api` y `finanzas-alertas-presupuesto` (presupuestos); `finanzas-recurrentes-api` y `finanzas-ejecutor-recurrentes` (recurrentes); `finanzas-publicador-eventos`, `finanzas-pre-registro` y `finanzas-tras-confirmar` (zip de plataforma, que incluye el paquete `publicacion/` de portabilidad). **11 redespliegues**, con copia de vuelta atrás previa (como en la mejora 04).

## 14. Archivos afectados y pasos del bucle (ADR 0031)

### 14.1 Archivos
- **Contratos (hechos en el paso 1):** `contratos/api/openapi.yaml`, `contratos/eventos/ExportacionSolicitada.v1.json`, `contratos/eventos/ImportacionConfirmada.v1.json`, `contratos/eventos/TransaccionSolicitada.v1.json`, `contratos/portabilidad/archivo.v1.json`. **Por qué `contratos/portabilidad/`:** el archivo no es una API ni un evento; es un contrato entre los contextos (las partes) y con otras instalaciones (el ZIP), con forma propia. Sigue el precedente de `contratos/ia/` y `contratos/cognito/`: una carpeta por tipo de contrato, y el número de versión en el nombre como en `contratos/eventos/`.
- **Backend (implementador):** `backend/contextos/portabilidad/` entero (dominio, aplicación, infraestructura, entrada con 3 handlers, publicación); en transacciones, plantillas, presupuestos y recurrentes, sus casos de uso de exportar e importar, un handler `entrada/portabilidad.py` cada uno y sus adaptadores de S3; `contextos/transacciones/entrada/evento_solicitud.py` y `aplicacion/crear_transaccion_solicitada.py`; `plataforma/publicador/entrada/dependencias.py`; `plataforma/borrado/` (tercer bucket).
- **Infra (implementador):** `infra/s3/portabilidad/` (política, ciclo de vida, CORS, notificación), `infra/politicas/<7 roles>/` (confianza, permisos y colas de fallidos), `infra/politicas/finanzas-budgets-accion/permisos.json`, `infra/eventos/` (3 patrones nuevos, `patron-solicitudes.json`, `filtro-publicador.json`), `infra/apigateway/stage.json`, `infra/cloudfront/cabeceras-seguridad.json`.
- **Scripts (implementador):** `scripts/borrar-usuario.sh`, `scripts/apagar-app.sh`, `scripts/encender-app.sh`, `scripts/cors-desarrollo.sh`, `scripts/comprobar-deriva.sh` (29 funciones).
- **Frontend (implementador):** `frontend/src/portabilidad/` (componente y tests los escribe el tester), `frontend/src/api/portabilidad.ts`, `frontend/src/api/esquema.d.ts` (regenerado), `frontend/src/autenticacion/PantallaCuenta.tsx` (monta la sección).
- **Configuración de tests y lint (hilo principal, si hace falta):** no se prevé tocar `Makefile`, `pyproject.toml` ni `package.json`: S3 ya está en `boto3-stubs` y en `banned-api` (se comprueba al empezar). Si el registro de esquemas de los tests de contrato vive en un `conftest.py`, lo cambia el tester (es código de test), no la configuración.
- **Docs (documentador, paso 7):** `docs/arquitectura.md` (29 Lambdas, diagrama), `docs/modelo-datos.md` (4 entidades nuevas, dueños nuevos de `AVISOPRES#`, nota de que `PROFILE` no existe), `docs/eventos.md`, `docs/api.md`, `docs/producto.md` ("Privacidad" y "Derecho a borrar"), `docs/uso.md` (aviso a las personas antes de 03/2027: exportar justo antes de importar), `docs/registro-recursos.md`, CHANGELOG `2.2.0`.

### 14.2 Pasos
1. **arquitecto** (este documento, contratos y ADR). **El usuario aprueba** el plan y decide D7 a D9.
2. **tester:** tests de la sección 12 (12.1 a 12.4) y FF-27 a FF-30, en rojo por el motivo correcto.
3. **implementador:** en este orden, con `make lint test` en verde en cada parte tocada: (a) transacciones (ampliación de la solicitud); (b) dominio y aplicación de portabilidad; (c) infraestructura y handlers de portabilidad; (d) exportar e importar en plantillas, presupuestos, recurrentes y transacciones; (e) traductor y publicador; (f) borrado y scripts; (g) `infra/`; (h) frontend.
4. **Hilo principal:** recursos de la sección 13 con confirmación, en el orden de 13.3; `/registrar-recurso` de cada uno; deriva 0 (29 de 29).
5. **E2E en staging** (12.5) y borrado de las cuentas de prueba (y repetir la simulación 1 h y 24 h después, ADR 0027).
6. **revisor** hasta `Veredicto: SIN BLOQUEANTES` (arquitectura, seguridad e interfaz).
7. **documentador.**
8. Commits agrupados al final (el usuario), PR y etiqueta `v2.2.0` (el usuario).

## 15. Decisiones del usuario

### D7. Cuántas Lambdas nuevas
| Opción | Qué cambia | Coste y riesgo |
|---|---|---|
| **A (recomendada): 7 nuevas (29 en total)** | Una de API, una de S3 y una de eventos en portabilidad; una de eventos por cada contexto dueño, con exportar e importar juntos | 7 roles, 7 grupos de logs, 5 colas. Cada rol con lo justo; ninguna Lambda existente cambia de responsabilidad |
| B: 5 nuevas (27) | Plantillas y presupuestos reutilizan `contador-usos-plantillas` y `alertas-presupuesto` (su regla añade los eventos de portabilidad) | 2 Lambdas menos, pero un rol que envía emails gana S3 y escritura de `BUDGET#`, y el contador de usos deja de tener una sola tarea. Rompe el espíritu de SRP |
| C: 8 nuevas (30) | Como A, con la montadora, la validadora y la recogida en Lambdas S3 separadas | Roles de S3 aún más estrechos, a cambio de una Lambda y un grupo de logs más, y tres notificaciones repartidas. Poco beneficio: las tres son del mismo contexto y el mismo bucket |

### D8. Límite de transacciones por archivo
| Opción | Qué cambia |
|---|---|
| **A (recomendada): 5.000** | `portabilidad-eventos` pide las 5.000 a 10 por segundo en unos 8 minutos, dentro de una sola invocación (máximo 15 min), sin tocar los techos de la tabla. Da para unos 3 o 4 años de uso intenso; hoy cada persona tiene unos meses de datos. Si alguien supera el límite, la exportación sale completa y la importación lo rechaza con un mensaje claro (así lo hace el código desde D10, sección 18; la primera implementación dejaba la exportación `FALLIDA`) |
| B: 20.000 | Hace falta un escritor reanudable (guardar por dónde va y volver a dispararse) o subir el ritmo de escritura cerca del techo de 25 por segundo, con riesgo de frenar la API durante la importación. Más código para un caso que hoy no existe |

### D9. El perfil (D2) no existe en el backend
| Opción | Qué cambia |
|---|---|
| **A (recomendada): el formato v1 sin perfil** | Nada que exportar ni importar; el tema sigue siendo del dispositivo. Si algún día hay perfil, entra en `formatVersion` 2 con su upcaster. Transacciones solo consume `ExportacionSolicitada` |
| B: crear ahora el perfil (`PROFILE`, con moneda y método de pago por defecto) | Una entidad, una API y una pantalla nuevas que hoy nadie pide; alarga la mejora y la aleja de su objetivo |
| C: exportar el tema desde el navegador | El ZIP lo monta el servidor; habría que mandar el tema por la API solo para esto. No compensa |

## 16. Riesgos y fuera de alcance

**Riesgos**
- **Concurrencia de la cuenta (10):** durante una importación grande conviven `portabilidad-eventos` (1, hasta 8 min), la cola de solicitudes (2) y los proyectores de cada transacción. Una petición de la API podría recibir un 503 puntual, como con la importación CSV (ADR 0020, "Lo medido"). Mitigación: el ritmo de 10/s y la cola dosificada; se mide en el E2E. Pedir el aumento de concurrencia sigue pendiente.
- **Lectura de 5.000 transacciones al exportar:** páginas de 100 con pausa, para no pasar del techo de 50 lecturas por segundo (ADR 0019). Exportar 5.000 tarda unos 10 a 15 s.
- **La URL firmada caduca antes** si caducan las credenciales temporales de la Lambda: la web vuelve a consultar.
- **El estado "real" frente al calculado:** una exportación `FALLIDA` a la vista puede pasar a `LISTA` si llega tarde la última parte; la web lo muestra al volver a consultar. Es el comportamiento aceptado en importaciones y tickets.
- **Recuento de transacciones:** `pedidas` no distingue las que ya existían en la cuenta (se descartan solas en transacciones, que no informa de vuelta). Los demás tipos sí lo distinguen.
- **Importar en la misma cuenta** de la que salió el archivo duplica una transacción **manual** que se movió de fecha después de exportar (las manuales creadas por la API no tienen guarda `TXID#`). Raro y visible; documentado en el ADR 0036. Una migración que escribiera guardas para todas las transacciones lo cerraría, fuera de alcance.
- **Recurrente cuyo día cae entre exportar e importar:** ese mes no se genera en ninguna de las dos (R5). La guía dirá "exporta justo antes de importar".
- **Dos instalaciones vivas a la vez:** si la cuenta vieja sigue funcionando tras importar, puede mandar el resumen con IA del mes y avisos de presupuesto otra vez. La guía dirá: apagar la app vieja (`apagar-app.sh`) después de que todos hayan importado.
- **Archivo manipulado:** solo puede afectar a la propia persona (se carga en su partición). Las reglas de la sección 8 cierran lo que podría bloquear sus datos futuros (meses posteriores a la exportación).
- **PITR (ADR 0029):** los ítems importados entran en las copias continuas como cualquier otro.

**Fuera de alcance**
- Perfil y preferencias (D9), tickets, historial CSV, resúmenes (D2).
- Migrar cuentas de Cognito o suscripciones de email.
- Exportar en otros formatos (OFX, QIF) o importar desde otras apps.
- Programar exportaciones periódicas o enviarlas por email.
- Una migración que escriba guardas `TXID#` para las transacciones manuales existentes.

## 17. Terminado cuando
- `make lint test contratos` en verde, con FF-27 a FF-30 nuevas (cada una con su prueba de mutación anotada aquí).
- E2E de staging (12.5) superado, incluidos la misma `Idempotency-Key`, el reimportar sin duplicar, el archivo inválido y el grande, y el enlace caducado.
- Recursos de la sección 13 creados, registrados y sin secretos en `docs/comandos/mejora-05.sh`; `scripts/comprobar-deriva.sh` da 29 de 29.
- ADR 0036 y las enmiendas a 0005 y 0027 aceptados.
- `revisor` con `Veredicto: SIN BLOQUEANTES`.
- Docs y CHANGELOG `2.2.0` al día; `docs/uso.md` con el aviso a las personas antes de 03/2027.

## 18. Correcciones tras la revisión y D10 (21/12/2026)

Origen: primera pasada del `revisor` (`docs/estado.md`, "Mejora 05", paso 6) y **D10**, decidida por el usuario: la exportación siempre sale completa; la importación carga lo válido, cuenta lo inválido con su motivo visible y solo rechaza el archivo entero si está roto o lleva más de 5.000 transacciones. ADR 0036 ampliado (secciones 6 a 8) y enmienda del ADR 0027 ampliada (punto 4). Fuera, por decisión del usuario: la respuesta de `url-subida` guardada 24 h en idempotencia.

**Regla para no multiplicar redespliegues:** nada de esto toca `compartido/`. Si cambiara, cambiarían los 29 zips. Los códigos nuevos (`repetido`, `mes-posterior`) viven en el dominio de portabilidad.

### 18.1 D10 en la validadora (`portabilidad/dominio/archivo.py`)

**Nivel archivo (`RECHAZADA`, texto fijo).** Lo que ya hacía `lector_zip.py` (no es ZIP, sin `datos.json`, más de 10 MB, entradas raras, JSON inválido o anidado sin fin) más `_validar_cabecera` y las listas:
- La raíz no es un objeto o no tiene exactamente las 7 claves: `MOTIVO_ESTRUCTURA`.
- `formatVersion` mayor que la actual: `MOTIVO_VERSION_NUEVA`; no entera o no aceptada: `MOTIVO_ESTRUCTURA`.
- `app` distinta o `exportadoEn` que no es un instante válido: `MOTIVO_ESTRUCTURA`.
- Alguna de las cuatro listas no es una lista: `MOTIVO_ESTRUCTURA`.
- `len(transacciones) > 5000`, contando **todos** los elementos (también los que no serían válidos): `MOTIVO_DEMASIADAS_TRANSACCIONES` = "El archivo tiene más de 5.000 movimientos, el máximo que se puede importar de una vez." (nuevo; sustituye a `MOTIVO_DEMASIADOS`).
- Desaparecen como motivos de rechazo: `MOTIVO_DEMASIADOS`, `MOTIVO_TRANSACCION`, `MOTIVO_PLANTILLA`, `MOTIVO_PRESUPUESTO`, `MOTIVO_RECURRENTE`, `MOTIVO_REPETIDOS` y `MOTIVO_MES_FUTURO`: pasan a ser motivos de elemento.

Esto es exactamente `$defs/EstructuraDelArchivo` del contrato (más el lector seguro y las reglas del ZIP, que no son JSON).

**Nivel elemento (se deja fuera y se cuenta).** Por cada lista, en el orden del archivo, cada elemento pasa por estas comprobaciones **en este orden**, y se queda con el primer motivo que le toque:
1. **Posición** (solo plantillas, presupuestos y recurrentes): el elemento número 41 de plantillas (13 de presupuestos, 41 de recurrentes) y siguientes: `limite-alcanzado`, sin validarlos. Las transacciones no tienen esta regla (su tope es de archivo).
2. **Forma y reglas** (`_es_transaccion_valida`, `_es_plantilla_valida`...; ya existen y no cambian, salvo el punto 3): `datos-no-validos`. Un elemento que no es un objeto (número, texto, `null`, lista) también.
3. **Mes posterior**: `ultimoMesAvisado` (presupuestos), `ultimoMesGenerado` (recurrentes) o, **nuevo**, el mes del id de una transacción con origen `RECURRENTE` posterior al tope (`min(mes de exportadoEn, mes actual)`, el mismo que ya se usa): `mes-posterior`. El id `REC-` pasa a exigir la forma exacta `REC-<uuid v4>-<YYYY-MM>` con un mes válido (la única que genera `recurrentes/dominio/calendario.py`); otra forma es `datos-no-validos` en el paso 2. No se exige que `fecha` caiga en ese mes (la persona puede haber editado la fecha).
4. **Repetido**: el id (en presupuestos, la categoría) ya está en un elemento **aceptado** anterior: `repetido`. Un primer elemento inválido no "ocupa" su id: si el segundo es válido, se acepta.

**Lo que devuelve.** `validar_archivo(datos, ahora) -> ArchivoValido` sigue lanzando `ArchivoNoValido` solo en el nivel archivo. `ArchivoValido` lleva, además de las cuatro tuplas (ya solo con lo aceptado), `descartes: Mapping[str, Descartes]` para los cuatro contextos. Piezas nuevas del dominio de portabilidad, un archivo cada una:
- `dominio/motivos.py`: las cinco constantes (`DATOS_NO_VALIDOS`, `REPETIDO`, `MES_POSTERIOR`, `LIMITE_ALCANZADO`, `PARTE_NO_ENCONTRADA`) y `MOTIVOS` (el conjunto). Los tres que comparte con los contextos tienen el mismo texto que `compartido/partes_portables.py` (un test lo comprueba; no se importa de allí para no acoplar el dominio a una pieza técnica).
- `dominio/descartes.py`: `Descartes(no_validos: int, motivos: tuple[str, ...])` inmutable, con un método que añade un motivo (cuenta uno más y lo añade a `motivos` si no estaba, en orden de aparición), como `ResultadoEnCurso`.
- `Resumen` gana `descartes`. `ArchivoValido.resumen()`: `recuento` = aceptados; `primera_fecha` y `ultima_fecha` solo de las transacciones aceptadas (`None` si no hay ninguna).
- Si todo es inválido, **no** se rechaza: `BORRADOR` con recuento 0 y los descartes. La persona decide si confirma.

**Persistencia.** `IMPORTCOMPLETA#` pasa a `schemaVersion` **2**: `resumen.descartes` (mapa de los cuatro contextos, cada uno `{noValidos, motivos}`). Upcaster v1 → v2 en `infraestructura/esquemas.py`: si hay `resumen` sin `descartes`, se añaden los cuatro a `{noValidos: 0, motivos: []}`; sin `resumen`, solo sube la versión. El repositorio escribe v2. El documentador lo anota en `docs/modelo-datos.md` (FF-12).

### 18.2 D10 en el montaje (`portabilidad/dominio/montaje.py` y `csv_transacciones.py`)

**Qué valida** (es `$defs/EstructuraDeParte`): cada parte es JSON (`_cargar` ya lo hace), es un objeto con exactamente `formatVersion` y la lista **de su contexto**, `formatVersion` es el entero 1 (no `True`) y la lista es una lista. Si no: `ParteNoValida(contexto)` y `FALLIDA` con `parte-no-valida-<contexto>`, como hoy.

**Qué deja de validar:** `_validar_lista` desaparece. Ni topes (5.001 transacciones o 41 plantillas salen en el ZIP), ni reglas de elementos (importe 0, nota de 501, campo desconocido, mes futuro, ids repetidos, elementos que no son objetos: todo sale tal cual).

**Orden determinista con cualquier contenido.** Hoy `_ORDEN` hace `e["fecha"]`, que falla con un elemento sin `fecha` o que no es un objeto, y mezclar `int` con `str` en `orden` lanza `TypeError`. Nueva clave de orden por contexto: para cada campo de la lista actual (`fecha`, `id`; `orden`, `id`; `categoria`; `id`), `(0, valor)` si el valor tiene el tipo esperado (texto, o entero que no sea `bool` en `orden`) y `(1, json.dumps(valor, sort_keys=True, ensure_ascii=False))` si no (también para un campo que falta o un elemento que no es un objeto, con `valor = None`); y al final, como desempate, el JSON canónico del elemento entero. Con datos normales el orden es el mismo que hoy (el test de ida y vuelta no cambia).

**CSV tolerante.** `csv_de_transacciones` no puede fallar por un elemento: un elemento que no es un objeto no genera fila (sí va en `datos.json`); un campo que falta o de otro tipo da celda vacía; una categoría desconocida (texto) se escribe tal cual; un importe que no es entero da celda vacía. La protección contra fórmulas (`'` delante de `=`, `+`, `-`, `@`, tabulador, retorno) se aplica a **todas las celdas de texto** salvo `fecha` e `importe`, que formatea el propio código (un importe `-12,50` no se toca).

**Recuento:** `len` de cada lista, como hoy. El LEEME no cambia.

### 18.3 Motivos visibles y sin falso éxito

**API (contrato ya escrito en `openapi.yaml`):**
- `ResumenDelArchivo.descartes` (`DescartesDelArchivo`: por tipo, `{noValidos, motivos}`) y `recuento` = válidos.
- `ResultadoDeParteImportada.motivos` y `ResultadoDeTransaccionesImportadas.noImportadas` y `motivos`. Todos obligatorios en la respuesta.
- `MotivoDePortabilidad`: los cinco códigos; catálogo y textos en el ADR 0036, sección 7.

**Dónde se combinan.** Un archivo nuevo del dominio de portabilidad, `dominio/resultados_visibles.py`, con una función `combinar_con_descartes(resultados, descartes)`: para plantillas, presupuestos y recurrentes, `noImportadas` = descartes + contexto y `motivos` = los de la validadora y después los del contexto, sin repetir; para transacciones, `noImportadas` y `motivos` salen de los descartes. Una parte cuyo contexto aún no ha terminado sigue `null`. La llama `ObtenerImportacion` (y la respuesta de `confirmar`), y `entrada/respuestas.py` solo traduce a JSON. `ResultadoDeTransacciones` almacenado **no cambia** (sigue `{pedidas, yaPedidas}`).

**403 que pasa a "no está", con aviso.** Solo en estas lecturas, y en ninguna más:
| Adaptador | Lectura | 404 | 403 | Otro error |
|---|---|---|---|---|
| `portabilidad/infraestructura/almacen_s3.py` | `leer_parte_exportada` | `None` | `None` y aviso | se lanza |
| ídem | `leer_subida` | `None` | `None` y aviso | se lanza (412 sigue siendo `ArchivoCambiado`) |
| ídem | `leer_parte_importada`, `leer_resultado` | `None` | **se lanza** (reintento y cola de fallidos; la importación acaba `INCOMPLETA`, no en falso éxito) | se lanza |
| `plantillas`, `presupuestos`, `recurrentes`: `infraestructura/almacen_partes_s3.py` | `leer_parte_importada` | `None` | `None` y aviso | se lanza |

- **El aviso:** cada adaptador recibe en su constructor una función `avisar_acceso_denegado: Callable[[str], None]` (por defecto, no hace nada, para los tests). La construye `entrada/dependencias.py` de cada Lambda con su `logger`: `logger.warning("Parte no accesible (403): se trata como no encontrada", extra={"codigo_error": codigo})`. Solo el código de S3 (`AccessDenied` o `403`); **nunca la clave** (lleva el `sub`) ni el id. Así el `Logger` sigue viviendo en `entrada/`, como en el resto del proyecto (ningún adaptador crea el suyo).
- En `_leer` de `almacen_s3.py`, un parámetro explícito (`tratar_403_como_no_esta: bool`) en vez de ampliar `_NO_EXISTE` para todas.
- Sin cambios de IAM (no se amplía `s3:ListBucket`).

**Lo que ve la persona:** sección 18.6.

### 18.4 Borrado de una persona durante una importación grande

**`portabilidad/aplicacion/pedir_transacciones_importadas.py`:**
- `ejecutar` devuelve `ResultadoDeTransacciones | None`. `None` = "no se ha pedido nada más porque la importación no existe o no está confirmada".
- **Al empezar:** si `obtener` da `None`, o el estado real no es `CONFIRMADA` ni `COMPLETADA`, devuelve `None` sin leer la parte ni escribir nada. Si ya tiene resultado de transacciones, lo devuelve (como hoy).
- **Cada 100 solicitudes** (`RELECTURA_CADA = 100`; a 10 por segundo, unos 10 s; 50 lecturas de más para 5.000, un 1 % del coste): antes de registrar la solicitud de las posiciones 100, 200, 300..., vuelve a leer la importación. Si ya no existe, para y devuelve `None` sin `guardar_resultado`. Por qué 100: más a menudo apenas acorta la espera del borrado (que espera 30 s de todos modos) y gasta lecturas; menos a menudo deja escribir más solicitudes que habrá que borrar.
- **Handler** (`entrada/eventos.py`): con `None`, `logger.info` con el código `importacion-no-disponible` y termina sin error (no hay nada que reintentar).

**Borrado (`plataforma/borrado/aplicacion/borrar_usuario.py`, enmienda del ADR 0027, punto 4):** paso 2b entre la suscripción y los archivos, sin puertos nuevos:
1. De `datos.claves(usuario)`, las que empiezan por `IMPORTCOMPLETA#`: `datos.borrar(usuario, esas)`.
2. Si había alguna, `espera(30)` (`SEGUNDOS_TRAS_PARAR_IMPORTACIONES`).
3. Siempre (también la importación CSV usa esa cola): mirar `colas.con_mensajes()` cada 15 s (`SEGUNDOS_ENTRE_CONSULTAS_DE_COLA`) hasta que `finanzas-solicitudes-transacciones` (`COLA_DE_SOLICITUDES`) no aparezca **dos veces seguidas**, con un máximo de 1.200 s (`MAX_ESPERA_COLA`). Las demás colas (las de fallidos) no hacen esperar.
4. Si se agota: `BorradoIncompleto` **antes** de borrar archivos e ítems; la cuenta queda desactivada y sin borrar.
5. `InformeDeBorrado` gana `segundos_esperando_cola` y `importaciones_paradas`; el CLI los imprime. La simulación no espera.

### 18.5 Apagar y encender (`scripts/apagar-app.sh` y `scripts/encender-app.sh`)
Diseño confirmado, el mismo que el bucket de importaciones (ADR 0020, E10):
- `apagar-app.sh`: `put-bucket-notification-configuration` con `'{}'` en `BUCKET_PORTABILIDAD` (variable con el valor por defecto del registro de recursos, como `BUCKET_IMPORTACIONES`), y comprobación: `length(LambdaFunctionConfigurations || \`[]\`)` debe dar `0`; si no, `FALLO` y salida 1.
- `encender-app.sh`: restaura desde `infra/s3/portabilidad/notificacion.json` (`file://`) y comprueba que hay **3** configuraciones; si no, `FALLO` y salida 1. Las dos lo hacen después de lo que ya hacen con importaciones, con todo comando `aws` con `--profile finanzas`.
- Mientras está apagada, una exportación pedida antes del apagado no se monta (las partes no disparan nada) y se ve `FALLIDA` a los 15 min; una subida no se valida y se ve `RECHAZADA` a los 30. Es lo esperado: la API también está apagada.
- Probarlos de verdad apaga producción: lo decide y lo ejecuta el usuario cuando le venga bien (como en el mantenimiento 01, A3). El tester añade una comprobación estática (que los dos scripts nombran el bucket, la configuración vacía, el archivo de `infra/` y el recuento 0 y 3).

### 18.6 Pantalla "Tus datos" (`frontend/src/portabilidad/TusDatos.tsx`)

**Importar:**
- **Subida idempotente:** una segunda instancia de `useEnvioIdempotente` para `url-subida` (`enviarSubida((id, clave) => pedirUrlDeSubidaDePortabilidad(cliente, id, clave))`): `id` y clave preparados antes del primer intento, conservados ante la duda (red, 5xx, 409 en curso) y renovados tras éxito, 422 o 409 `conflicto`, como exportar. El `id` del sondeo sale de la respuesta.
- **Tope del sondeo tras confirmar:** a las 450 consultas (15 min) con la importación aún `CONFIRMADA`, estado final nuevo `sigue`: texto "Sigue importándose; vuelve más tarde. Tus movimientos irán apareciendo en la lista.", el formulario activo (se puede revisar otro archivo) y un botón "Comprobar de nuevo" que hace otra ronda de hasta 450 consultas de la misma importación. Sin `localStorage`.
- **Una región `role="status"` siempre montada** (un `<p role="status">`, vacío en el estado inicial), con una frase corta por estado; los detalles (resumen, resultados) van fuera de ella para no leerlos enteros en cada cambio:

| Estado | Texto de la región `role="status"` |
|---|---|
| inicial, error, `RECHAZADA`, `CADUCADA` | (vacío; los errores siguen en `role="alert"`) |
| trabajando | el paso: "Preparando la subida…", "Subiendo el archivo…", "Comprobando el archivo…" |
| borrador | "Archivo comprobado. Revisa lo que lleva antes de importarlo." |
| cargando (`CONFIRMADA`) | "Importando tus datos…" |
| `COMPLETADA` sin `parte-no-encontrada` | "Importación terminada." |
| `COMPLETADA` con `parte-no-encontrada` | "Importación terminada con avisos." |
| `sigue` | "Sigue importándose; vuelve más tarde. Tus movimientos irán apareciendo en la lista." |
| `INCOMPLETA` | "Algo no terminó; vuelve a importar el mismo archivo, no se duplicará nada." |

- **Descartes en `BORRADOR`** (tras el recuento): por cada tipo con `noValidos > 0`, "<n> <tipo> no se importará(n): <motivos>." con los textos de la tabla de abajo unidos por "; ". Ejemplos: "2 movimientos no se importarán: no cumplen las reglas de la app; estaban repetidos en el archivo." y "1 plantilla no se importará: superan el máximo que admite la app." Sin descartes, nada.
- **Resultados en `COMPLETADA`:** la línea de cada tipo como hoy y, si `motivos` tiene algo distinto de `parte-no-encontrada`, entre paréntesis los textos: "Plantillas: 3 nuevas, 0 ya las tenías, 2 no importadas (estaban repetidos en el archivo)." En movimientos, si `noImportadas > 0`: "<n> no se han importado (<motivos>)." Con `parte-no-encontrada` en un tipo, además un `role="alert"`: "No se han podido cargar tus <plantillas|presupuestos|recurrentes>. Vuelve a importar el mismo archivo: no se duplicará nada."
- Textos por código, en un módulo propio `frontend/src/portabilidad/motivos.ts` tipado como `Record<MotivoDePortabilidad, string>` (con el tipo generado: si el contrato añade un código, TypeScript obliga a darle texto):

| Código | Texto |
|---|---|
| `datos-no-validos` | "no cumplen las reglas de la app" |
| `repetido` | "estaban repetidos en el archivo" |
| `mes-posterior` | "tenían meses posteriores a la exportación" |
| `limite-alcanzado` | "superan el máximo que admite la app" |
| `parte-no-encontrada` | (no va entre paréntesis: alerta propia, arriba) |

**Exportar:** con `LISTA` y `recuento.transacciones > 5000`, un aviso (párrafo normal, no alerta): "Tu archivo tiene más de 5.000 movimientos: sirve como copia, pero otra instalación de la app no podrá cargarlo (el máximo son 5.000 por archivo)."

**Los dos (exportar e importar): cancelar al desmontar.** Un `useEffect` de limpieza marca el componente como desmontado (una referencia) y los bucles de sondeo lo comprueban después de cada `await` (de `esperar` y de cada consulta): si está desmontado, salen sin consultar ni cambiar estado. Sin dependencias nuevas.

**Accesibilidad y CSP:** sin atributo `style`; los avisos usan las clases que ya existen (texto normal y `.error` para las alertas), así que el contraste AA de los temas no cambia (el tester lo comprueba con los tokens, como en la mejora 03).

### 18.7 Menores de backend
- **Ids de plantillas y recurrentes:** `importar_plantillas.py` (línea 43) e `importar_recurrentes.py` (línea 85) pasan `elemento.get("id")` **sin** `str(...)`. El dominio (`Plantilla` y `Recurrente`, que ya validan UUID v4 en minúsculas y que sea texto) lo rechaza y el caso de uso lo cuenta como `datos-no-validos`. Hoy `str(None)` da `"None"` y `str(123)` da `"123"`: los rechaza igual, pero por casualidad; y un tipo raro podría convertirse en un texto válido.
- **Mes del id `REC-`:** se comprueba (18.1, paso 3). Decisión: corregirlo en vez de documentar la limitación, porque cuesta unas líneas en la validadora y cierra el único hueco por el que un archivo manipulado bloqueaba meses futuros de la propia persona. Transacciones no cambia.

### 18.8 Plan de pruebas para el `tester` (en rojo por el motivo correcto)

**Unitarios, validadora (`archivo.py`):**
- Archivo entero `RECHAZADA`: raíz que es una lista; una clave de más en la raíz; falta `recurrentes`; `formatVersion` 2 (versión nueva), `"1"` y `True`; `app` distinta; `exportadoEn` `2026-02-30T00:00:00Z`; `transacciones` como objeto; `plantillas` `null`; **5.000** transacciones válidas → `BORRADOR`; **5.001** → `MOTIVO_DEMASIADAS_TRANSACCIONES`; 5.001 con una inválida → sigue `RECHAZADA` (cuenta todas).
- Por elemento (cada uno en un archivo por lo demás válido, comprobando recuento, descartes y lo que va en la parte): importe 0 y 100.000.001 (`datos-no-validos`) y 100.000.000 (vale); nota de 500 (vale) y 501; nombre de 40 y 41; campo desconocido; `sub` dentro de un elemento; elemento `5`, `"x"`, `null` y `[]`; gasto sin naturaleza; `REC-` con `MANUAL`; `REC-<uuid>-2026-13`, `REC-abc-2026-12`, `REC-<UUID en mayúsculas>-2026-12` y `REC-<uuid>-2026-12-x` (`datos-no-validos`).
- Límite por posición: 40 plantillas (0 descartes), 41 (1 `limite-alcanzado`, la última); el elemento 41 inválido también cuenta como `limite-alcanzado` (la posición va antes); 12 y 13 presupuestos; 40 y 41 recurrentes.
- `mes-posterior`, con `exportadoEn` en 12/2026 y `ahora` en 12/2026: `ultimoMesGenerado` `2026-12` vale y `2027-01` no; `ultimoMesAvisado` `2027-01` no; transacción `REC-<uuid>-2026-12` vale y `REC-<uuid>-2027-01` no; con `exportadoEn` en 01/2027 y `ahora` en 12/2026 (reloj atrasado), el tope es 12/2026.
- `repetido`: dos transacciones válidas con el mismo id (se queda la primera: comprobarlo con un campo que las distinga); primera inválida y segunda válida con el mismo id (se acepta la segunda, 1 `datos-no-validos`); dos presupuestos de la misma categoría; una con mes posterior y otra válida con el mismo id (se acepta la válida).
- Orden y unicidad de `motivos`: tres descartes con dos motivos dan los dos, en orden de aparición, una vez cada uno.
- Todo inválido: `BORRADOR`, recuento 0, `primera_fecha` y `ultima_fecha` `None`, descartes con todo.
- Privacidad: con una nota reconocible en un elemento inválido, ni `ArchivoNoValido` ni los descartes ni el resumen la contienen (como texto).

**Unitarios, montaje:**
- Ya no falla: 5.001 transacciones; 41 plantillas; importe 0; nota de 501; campo desconocido; `ultimoMesGenerado` futuro; ids repetidos; elemento `5` y `{"id": 3}` en transacciones. Todo sale en `datos.json` tal cual.
- `FALLIDA` (`parte-no-valida-<contexto>`): parte que no es JSON; con una clave de más; con la lista de otro contexto; `formatVersion` 2 y `True`; la lista como objeto.
- Determinismo: las mismas partes en dos órdenes de llegada y dos veces dan los mismos bytes, también con `orden` `"x"` junto a `2` (sin `TypeError`) y con elementos sin `fecha`. Con datos normales, el orden de hoy (fecha e id; orden e id; categoría; id).
- CSV: un elemento que no es objeto no genera fila; un campo que falta da celda vacía; una categoría desconocida `=HOLA` sale `'=HOLA`; un importe `-1250` sale `-12,50` sin `'`; las de siempre (`=1+1`, `+34...`, `@SUMA`, tabulador) con `'`.

**Unitarios, `PedirTransaccionesImportadas`:**
- Importación que no existe al empezar → `None`, 0 solicitudes, sin leer la parte ni guardar resultado; en `BORRADOR` o `RECHAZADA` → igual.
- 250 transacciones: `obtener` se llama 3 veces (al empezar y antes de las posiciones 100 y 200); 100 → 1 vez; 101 → 2 veces.
- Desaparece en la relectura de la posición 200 → exactamente 200 solicitudes, sin `guardar_resultado`, devuelve `None`.
- Ya con resultado de transacciones → lo devuelve sin pedir nada (regresión).
- Handler: con `None`, termina sin excepción y registra `importacion-no-disponible`.

**Unitarios, resultados visibles y API:**
- `combinar_con_descartes`: plantillas `{1, 0, 0, []}` con descartes `{2, [repetido]}` → `{1, 0, 2, [repetido]}`; contexto `{0, 0, 0, [parte-no-encontrada]}` con descartes `{1, [datos-no-validos]}` → `motivos [datos-no-validos, parte-no-encontrada]`; transacciones `{3, 0}` con `{1, [datos-no-validos]}` → `{3, 0, 1, [datos-no-validos]}`; parte sin resultado → `null`.
- Respuesta de `BORRADOR` con `descartes`; de `COMPLETADA` con `motivos`; todas validan contra `openapi.yaml`.

**Unitarios, borrado (dobles):**
- Orden: desactivar → suscripción → borrar solo las claves `IMPORTCOMPLETA#` → esperar 30 s → cola → archivos → ítems.
- Sin `IMPORTCOMPLETA#`: no espera los 30 s pero sí mira la cola.
- La cola aparece en las dos primeras consultas y luego falta dos veces seguidas → sigue; una cola de fallidos con mensajes no hace esperar.
- La cola no se vacía en 1.200 s → `BorradoIncompleto`, sin borrar archivos ni ítems ni la cuenta.
- Simulación: no espera ni borra.

**Integración (Stubber de botocore; moto da 404 donde S3 da 403):**
- Contextos: `AccessDenied` → `None` y la función de aviso recibe `"AccessDenied"`; `NoSuchKey` → `None` sin aviso; `InternalError` → se lanza. El argumento del aviso no contiene el `sub` ni la clave.
- `almacen_s3.py`: `leer_parte_exportada` y `leer_subida` con 403 → `None` y aviso; `leer_parte_importada` y `leer_resultado` con 403 → se lanza.
- Handler de un contexto con 403: el resultado escrito es `parte-no-encontrada`, el log tiene el `warning` con `codigo_error` y sin el `sub` (capturando la salida del `Logger`).
- Repositorio: escribe `IMPORTCOMPLETA#` v2 con `resumen.descartes`; lee un v1 sin `descartes` (con y sin `resumen`) mediante el upcaster.
- Cadena completa en moto: un archivo con 1 transacción inválida, 1 plantilla repetida y el resto válido → `BORRADOR` con descartes → confirmar → `COMPLETADA` con `noImportadas` y `motivos` en la respuesta. Y una exportación con 5.001 transacciones → `LISTA` y el ZIP las lleva todas (su importación da `RECHAZADA`).
- Plantillas y recurrentes: id `123`, `None` y UUID en mayúsculas → `datos-no-validos`.

**Contratos:**
- La batería de 12.3 se parte en dos: los casos de estructura, contra `$defs/EstructuraDelArchivo`, con el mismo veredicto que el validador (`RECHAZADA`); los de elemento, cada elemento contra su `$defs/<Tipo>`, con el mismo veredicto que el validador para ese elemento (salvo las reglas marcadas que el esquema no expresa: repetidos, mes posterior, forma de `REC-`, caracteres prohibidos, posición).
- Un archivo conforme valida contra la raíz; las partes que escriben los contextos validan contra `EstructuraDeParte`.
- `MotivoDePortabilidad` (API) = `dominio/motivos.py::MOTIVOS` y contiene el `enum` de `ResultadoDeParte` de `archivo.v1.json`; los tres compartidos tienen el mismo texto que `compartido/partes_portables.py`.

**Arquitectura:** FF-28 sigue en verde con los dos `$defs` nuevos (están cerrados y sus listas no declaran objetos abiertos).

**Estáticos de scripts:** 18.5.

**Vitest (`TusDatos.test.tsx`):**
- Subida: fallo de red en el primer `POST url-subida` y reintento → mismo `id` y misma `Idempotency-Key`; tras un 201, una revisión nueva usa otros; tras 422, otros.
- 450 consultas con `CONFIRMADA` → estado `sigue` con su texto, el formulario y "Revisar archivo" activos; "Comprobar de nuevo" hace otra consulta y, con `COMPLETADA`, muestra el resultado.
- La región `role="status"` existe en el estado inicial (vacía) y tiene el texto de la tabla en cada estado.
- Desmontar a mitad del sondeo (exportar e importar): ninguna consulta más después de desmontar.
- `parte-no-encontrada` en plantillas → `role="alert"` con su texto y la región dice "Importación terminada con avisos."
- Cada código con su texto; descartes en `BORRADOR` (singular y plural); sin descartes, sin línea.
- Exportar: 5.001 transacciones → el aviso; 5.000 → sin aviso.
- Contraste de los textos nuevos con los tokens de cada tema; sin `style`.

### 18.9 Lambdas que cambian y AWS
**Redespliegues (15), con copia de vuelta atrás previa** (como en el paso 4) y `scripts/comprobar-deriva.sh` a 29 de 29 al final:
- Zip de portabilidad: `finanzas-portabilidad-api`, `finanzas-portabilidad-archivos`, `finanzas-portabilidad-eventos`.
- Zip de plantillas (adaptador con aviso, id sin `str`): `finanzas-plantillas-api`, `finanzas-contador-usos-plantillas`, `finanzas-plantillas-portabilidad`.
- Zip de presupuestos (adaptador con aviso): `finanzas-presupuestos-api`, `finanzas-alertas-presupuesto`, `finanzas-presupuestos-portabilidad`.
- Zip de recurrentes (adaptador con aviso, id sin `str`): `finanzas-recurrentes-api`, `finanzas-ejecutor-recurrentes`, `finanzas-recurrentes-portabilidad`.
- Zip de plataforma (lleva portabilidad y los contextos con `publicacion/`, sin sus `entrada/`): `finanzas-publicador-eventos`, `finanzas-pre-registro`, `finanzas-tras-confirmar`.
- **No cambian:** el zip de transacciones (y sus 3 Lambdas) ni los de informes, importación, tickets y resumen-ia. Si `comprobar-deriva.sh` dijera otra cosa, es que se ha tocado algo de más (por ejemplo `compartido/`).

**Orden:** primero las Lambdas de los contextos y la de eventos de portabilidad (aceptan lo de siempre), después archivos y API (escriben y leen `IMPORTCOMPLETA#` v2: el upcaster lee los v1 que haya), y el publicador. La web, al final (staging al fusionar; producción con la etiqueta).

**Sin recursos nuevos ni cambios de IAM, colas, reglas, rutas o notificaciones.** El borrado y los scripts son locales.

**Configuración de tests o lint:** no cambia (`Makefile`, `pyproject.toml`, `package.json`, `vite.config.*`). El implementador regenera `frontend/src/api/esquema.d.ts` con el script que ya existe.

### 18.10 Pasos del bucle
1. **arquitecto:** esta sección, contratos y ADR. **El usuario la aprueba.**
2. **tester:** 18.8, en rojo; los tests existentes que fijaban el comportamiento anterior (rechazo por elemento, montaje que falla con 5.001, `ResultadoDeParteImportada` sin `motivos`, `str(id)`) se cambian en esta misma ronda, diciendo cuáles.
3. **implementador**, en este orden, con `make lint test` en verde en cada parte: (a) dominio de portabilidad (`motivos.py`, `descartes.py`, `archivo.py`, `resumen.py`, `resultados_visibles.py`, `montaje.py`, `csv_transacciones.py`); (b) aplicación (`validar_importacion.py`, `pedir_transacciones_importadas.py`, `obtener_importacion.py`); (c) infraestructura y entrada de portabilidad (esquema v2, repositorio, `almacen_s3.py`, `respuestas.py`, `eventos.py`, `dependencias.py`); (d) plantillas, presupuestos y recurrentes (adaptador, dependencias, id); (e) borrado; (f) scripts; (g) frontend.
4. **Hilo principal:** los 15 redespliegues de 18.9 con confirmación y deriva 0.
5. **E2E:** la segunda pasada de `scripts/probar-portabilidad.sh` con lo nuevo (un archivo con elementos inválidos acaba `BORRADOR` con descartes y `COMPLETADA` con motivos; uno de 5.001 transacciones, `RECHAZADA`; en los logs, ningún `AccessDenied` sin su `warning`). Y la prueba real del usuario: exportar su propia cuenta.
6. **revisor** hasta `SIN BLOQUEANTES`; 7. **documentador**; 8. commits del usuario.

**Terminado cuando:** todo lo de 18.8 en verde, `make lint test contratos` en verde, los 15 redespliegues hechos con deriva 0, la segunda pasada E2E superada y el revisor sin bloqueantes.

### 18.11 Riesgos y fuera de alcance
- **Más de 5.000 transacciones:** se exporta pero no se importa (D8). Hoy nadie se acerca (meses de datos); la web lo avisa al descargar. Si alguien llegara, haría falta el escritor reanudable de la opción B de D8 (otra mejora).
- **Un permiso de S3 roto en un contexto** acaba en `parte-no-encontrada` sin reintento automático: visible para la persona (alerta) y en los logs (`warning`), y se arregla reimportando el mismo archivo. Se acepta antes que ampliar `s3:ListBucket`.
- **El borrado espera a la cola de todas las personas:** si otra persona importa a la vez, puede tardar hasta 20 minutos más o acabar en `BorradoIncompleto` (repetible).
- **Las transacciones que rechace transacciones después** (por sus propias reglas) siguen sin contarse: no informa de vuelta (limitación ya conocida).
- Fuera: la respuesta de `url-subida` guardada 24 h en idempotencia (decisión del usuario); una lista de importaciones anteriores en la web.
