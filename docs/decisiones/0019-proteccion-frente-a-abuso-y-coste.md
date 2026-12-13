# 0019: Protección frente al uso abusivo y a una factura disparada

- **Estado:** aceptada (números aprobados por el usuario el 07/12/2026)
- **Fecha:** 2026-12-07
- **Decidida por:** Claude, con delegación del usuario (decisiones D1 y D2 del plan de la etapa 6)

## Contexto
Objetivo prioritario de la etapa 6: que nadie pueda gastar la cuenta sin que nos demos cuenta, pensando en tres atacantes: alguien **sin token** (un script contra la URL pública), alguien **con un token robado** y un **bucle en nuestro propio frontend**. La cuenta tiene un presupuesto de 3 $ al mes.

### Lo que había (comprobado el 07/12/2026)
- API: `DefaultRouteSettings` del stage `$default` con 5 rps y ráfaga 10, sin `RouteSettings`. **Ojo:** en una HTTP API ese límite se aplica **a cada ruta por separado**, no a la API entera: con 12 rutas, hasta 60 rps en total.
- `finanzas-datos`: techos de 50 lecturas y 25 escrituras por segundo (`OnDemandThroughput`). `finanzas-idempotencia`: 25 y 25.
- Concurrencia de Lambda de la cuenta: 10, sin reservas. Ninguna alarma de CloudWatch. Budgets solo avisa.

### Lo verificado en la documentación de AWS
- Las HTTP API tienen throttling por cuenta y región (10.000 rps, ráfaga 5.000) y por ruta. **No tienen planes de uso ni API keys** (eso es de las REST API): un límite **por persona** hay que hacerlo nosotros.
- Las métricas de una HTTP API son `Count`, `4xx`, `5xx`, `Latency`, `IntegrationLatency` y `DataProcessed`. Las métricas por ruta ("detalladas") se cobran como métricas personalizadas.
- CloudWatch: 10 alarmas estándar y 5 GB de logs (ingesta, archivo y consultas, en conjunto) gratis al mes. Los ejemplos de AWS usan 0,50 $ por GB ingerido (el precio exacto en `eu-south-2` no está comprobado).
- Budgets: los dos primeros presupuestos **con acciones** son gratis. Sus datos se actualizan **hasta tres veces al día** (8 a 12 h entre actualizaciones): una acción de Budgets llega **tarde**. Acciones posibles: aplicar una política IAM, una SCP (exige Organizations, prohibido) o parar EC2/RDS (no tenemos).
- Cost Anomaly Detection: sin coste según los anuncios de AWS; analiza los datos hasta tres veces al día. Los avisos individuales van por SNS; el resumen diario por email no.
- S3 no cobra los 403 de peticiones que vienen de fuera de la cuenta (desde agosto de 2024).
- **No verificado en ninguna fuente oficial:** si API Gateway cobra los 401 del autorizador JWT y los 429. Hay respuestas de expertos de AWS en re:Post que dicen que no, pero no es documentación. Este ADR asume el peor caso: **sí se cobran** (unos 1 $ por millón).

### Lo verificado con un experimento (07/12/2026)
Se lanzaron 360 peticiones **sin token** a `GET /v1/informes/resumen` (hasta 100 a la vez), muy por encima de los 5 rps con ráfaga 10 de esa ruta:
- **Las 360 dieron 401 y ninguna 429.** El throttling por ruta **no frena** a quien no tiene token: el autorizador las rechaza antes. Contra un atacante anónimo, nuestro único techo es el de la cuenta (10.000 rps).
- Las 360 aparecen en los **logs de acceso** (unos 240 bytes por línea) y en las métricas `Count` y `4xx` (con varios minutos de retraso).
- Consecuencia: una alarma sobre `Count` **sí ve** un ataque anónimo, aunque el throttling no lo pare.

## Decisión

### 1. Throttling por ruta, seguro por defecto
- `DefaultRouteSettings` pasa a lo **estricto** (escrituras): así una ruta nueva que se olvide configurar nace protegida.
- Las lecturas se suben con `RouteSettings` por ruta.

| Rutas | Rate (rps) | Ráfaga | Por qué |
|---|---|---|---|
| Por defecto (y todas las escrituras: `POST`, `PUT`, `DELETE`) | 1 | 5 | Una persona no registra más de un movimiento por segundo de forma sostenida; la ráfaga cubre un doble clic y los reintentos del frontend |
| Lecturas (`GET`) | 5 | 10 | Una pantalla hace 2 o 3 lecturas a la vez |

Cuentas con el techo de `finanzas-datos` (25 escrituras/s): un alta cuesta 1 escritura del `TX#`, 2 de informes (`INFTX#` y `SUMMARY#`) y 1 por etiqueta, o sea, de 3 a 13. Con las tres rutas de escritura de transacciones a 1 rps, el caso típico (2 etiquetas, 5 escrituras) da 15 escrituras/s, por debajo del techo. El peor caso (10 etiquetas en las tres rutas a la vez) lo supera durante segundos: los proyectores reintentan (ADR 0016) y no se pierde nada. Las plantillas no generan eventos (1 escritura).

### 2. Cupo diario por persona, en la Lambda
- Un ítem por persona y día en `finanzas-idempotencia` (la tabla técnica con TTL, que no es de ningún contexto): `id = cupo#<sub>#<AAAA-MM-DD>` (día UTC), con dos contadores, `escrituras` y `lecturas`, y `expiration` a 2 días.
- Cada petición hace un `UpdateItem` con `ADD <tipo> :uno` y la condición `attribute_not_exists(<tipo>) OR <tipo> < :limite`. Si la condición falla, **429** con `application/problem+json` (`cupo-agotado`) y `Retry-After` hasta el día siguiente, **sin** llamar al caso de uso ni a la idempotencia.
- Límites: **300 escrituras y 3.000 lecturas al día por persona**. Con uso normal (unos 20 movimientos al día) no se alcanzan nunca; un script con un token robado los agota en minutos y a partir de ahí solo recibe 429.
- Es un **límite de uso**, no una proyección: se incrementa, como el cupo de fotos (`docs/modelo-datos.md`).
- **Cupo de fotos (etapa 8, ADR 0024):** además del cupo general, 10 fotos de tickets por persona y día UTC (`RECEIPTQUOTA#`, en `finanzas-datos`, junto al ticket en la misma transacción). Da el mismo **429 `cupo-agotado`** con `Retry-After`. Con la concurrencia del procesador limitada a 2 (ADR 0025), acota lo que puede gastar Bedrock.
- Código:
  - la lógica pura (clave de la ventana, límite, segundos hasta el cambio de día) va en `compartido/cupo.py`, con un puerto `Protocol`;
  - el adaptador DynamoDB va en `plataforma/cupo/infraestructura/` (`compartido/` no puede importar AWS);
  - cada handler de API lo construye en `entrada/` y lo consulta antes de traducir la petición.
- IAM: cada rol de API recibe `dynamodb:UpdateItem` en `finanzas-idempotencia` con `LeadingKeys` `cupo#*`.
- Coste: una escritura más por petición (unos 1,25 $ por millón). Con 3.300 peticiones al día por persona, irrelevante.

### 3. Alarmas tempranas
Tema SNS `finanzas-alarmas` con una suscripción por email. Ocho alarmas, todas con `TreatMissingData = notBreaching`:

| Alarma | Métrica | Umbral | Qué detecta |
|---|---|---|---|
| `finanzas-api-trafico` | `Count` de la API (suma) | > 1.500 en 5 min (5 rps sostenidos) | Ataque anónimo (el throttling no lo para) o bucle |
| `finanzas-api-errores` | `5xx` de la API | ≥ 5 en 5 min | Fallos de las Lambdas o de la integración |
| `finanzas-datos-throttling` | `WriteMaxOnDemandThroughputThrottleEvents` de `finanzas-datos` (la métrica de esta causa concreta; la documentación no deja claro que `WriteThrottleEvents` la cuente) | ≥ 1 en 5 min | Se ha tocado el techo de escrituras |
| ~~`finanzas-lambda-throttles`~~ (borrada en el bloque D) | `Throttles` de Lambda (toda la cuenta) | ≥ 1 en 5 min | Se agota la concurrencia (10) |
| `finanzas-lambda-errores` | `Errors` de Lambda (toda la cuenta) | ≥ 10 en 5 min | Errores repetidos |
| `finanzas-publicador-fallidos` | `ApproximateNumberOfMessagesVisible` | ≥ 1 | Eventos perdidos: `scripts/reconciliar-informes.sh` (ADR 0017, punto 7) |
| `finanzas-proyector-resumen-fallidos` | ídem | ≥ 1 | Resúmenes desactualizados |
| `finanzas-proyector-etiquetas-fallidos` | ídem | ≥ 1 | Etiquetas desactualizadas |

Quedan 2 alarmas gratis para las colas de fallidos de la importación (bloque D).

**Cambio del 07/12/2026 (bloque D, decisión del usuario):** para no pasar de las 10 gratuitas, se borra `finanzas-lambda-throttles`, la más redundante: en la API, una Lambda frenada da 503 y lo ve `finanzas-api-errores` (medido); en los consumidores asíncronos, Lambda reintenta durante horas y, si no lo consigue, el evento llega a una cola de fallidos con su propia alarma. No se activan las métricas detalladas por ruta (se cobran).

### 4. Cost Anomaly Detection
Un monitor por servicio con un aviso por **email en resumen diario** (sin SNS), umbral 1 $ de impacto.

### 5. Cortar el gasto (D1)
- **`scripts/apagar-app.sh`** (corte manual, inmediato y gratis), con confirmación `[s/N]` y su inverso `scripts/encender-app.sh`:
  - desactiva el endpoint de la API (`update-api --disable-execute-api-endpoint`), que es lo único que para también a un atacante **sin token**;
  - desactiva los disparadores de S3 y los mapeos de eventos (cuando existan).

  Lo que se cobre con el endpoint desactivado se comprueba en la prueba de extremo a extremo: la métrica `Count` debe dejar de crecer.
- **Acción de Budgets** en `finanzas-presupuesto-mensual` (gratis, es el primer presupuesto con acciones):
  - al superar **10 $ reales**, aplica automáticamente la política `finanzas-cortar-app` (Deny de `dynamodb:*`, `events:PutEvents`, `s3:*`, `sqs:SendMessage` y `bedrock:*`) a los roles de las Lambdas;
  - es una red de seguridad de último recurso: llega con horas de retraso y no evita que se cobren las invocaciones, pero sí la mayor parte del coste por petición;
  - el rol que asume Budgets solo puede `iam:AttachRolePolicy` y `iam:DetachRolePolicy` con la condición `iam:PolicyARN` igual a `finanzas-cortar-app` (si pudiera adjuntar cualquier política, sería una escalada de privilegios);
  - **cada rol de Lambda nuevo se añade a la acción y a ese rol**: en la etapa 8, los 3 de tickets (18 en total). Sin ellos, el corte no pararía Bedrock.
- Las alarmas avisan en minutos; el corte lo decide una persona con el script. Budgets solo actúa si nadie ha reaccionado.

### Lo medido tras aplicarlo (07/12/2026)
- **Peticiones seguidas** (sin paralelismo), con un token válido: de 20 `PUT` en unos 2 s pasaron 8 y 12 recibieron el 429 de API Gateway (`{"message":"Too Many Requests"}`); 30 `GET` en unos 3 s pasaron todos. El throttling es "de mejor esfuerzo", como dice AWS: un objetivo aproximado, no un techo exacto.
- **Peticiones simultáneas** (15 a la vez): actúa antes la **concurrencia de Lambda de la cuenta (10)**. Lambda rechaza las que sobran y API Gateway responde **503** `Service Unavailable` (en el log de acceso: `integrationStatus` 429, "The Lambda function is being throttled"). Esas invocaciones no se cobran, pero el límite es de toda la cuenta: una ráfaga contra una ruta deja sin servicio a las demás. Lo vigila `finanzas-lambda-throttles`. El frontend no reintenta los 503 automáticamente.
- **`apagar-app.sh` probado** (el usuario lo ejecutó a las 12:22 UTC): con el endpoint desactivado, 50 peticiones sin token dieron **404** y no dejaron **ninguna línea en los logs de acceso ni ningún dato en `Count`** entre las 12:05 y las 12:35 UTC. Las peticiones de después de encender sí aparecen (grupo de control). Conclusión: apagar el endpoint **para de verdad** también a un atacante anónimo, porque sus peticiones ya no llegan a la API. Que no se facturan no está documentado por AWS, pero `Count` es la métrica de las llamadas que se cobran.
- Los scripts E2E reintentan el 429 de API Gateway (hasta 5 veces, con 1,1 s de espera, `scripts/lib/pruebas-e2e.sh`): una petición frenada no llega a la Lambda, así que repetirla no duplica nada. El 429 `cupo-agotado` no se reintenta.

## Alternativas descartadas
- **AWS WAF** con reglas por IP: es lo correcto contra un ataque anónimo, pero cuesta al menos unos 6 $ al mes (prohibido sin preguntar por CLAUDE.md).
- **REST API con planes de uso y API keys:** cambiar de tipo de API, más cara por petición, y las API keys no son un mecanismo de autenticación.
- **Concurrencia reservada:** la cuenta no lo permite (10 de concurrencia y AWS exige dejar 10 sin reservar).
- **Cupo por minuto en vez de por día:** más escrituras de contador y no añade protección, porque el throttling por ruta ya limita la velocidad.
- **Cupo en `finanzas-datos` bajo `USER#<sub>`:** sería un ítem sin contexto dueño y gastaría el techo de escrituras de la tabla de negocio.
- **Solo la acción de Budgets:** llega tarde (8 a 12 h).

## Consecuencias
- Un atacante **anónimo** no tiene techo propio en nuestra API (solo el de la cuenta). Lo detecta `finanzas-api-trafico` en unos 5 a 10 minutos y lo corta una persona con `apagar-app.sh`. En el peor caso, si los 401 se cobran, 100 rps durante una hora son unos 0,36 $ más unos 0,09 GB de logs.
- Un **token robado** o un **bucle** queda limitado por el cupo: como máximo 3.300 peticiones al día por persona.
- Quien agota el cupo puede seguir ocupando el throttling de una ruta (compartido por todos) hasta el día siguiente. Con pocas personas de confianza es aceptable; se documenta.
- La importación (bloque D) **no pasa** por la API para crear transacciones: tiene sus propios límites (tamaño, filas, importaciones por día y concurrencia de la cola), que fija el ADR 0020.
- La acción de Budgets **no se deshace sola** al empezar el mes siguiente: tras actuar, se revierte a mano (`execute-budget-action --execution-type REVERSE_BUDGET_ACTION`, en `docs/comandos/etapa-6.sh`). Cada rol de Lambda nuevo se añade a la acción y a la política de `finanzas-budgets-accion`; si no, esa Lambda quedaría fuera del corte.
- Cost Anomaly Detection reutiliza el monitor `Default-Services-Monitor` que AWS crea solo, con una suscripción diaria por email.
- Pendiente de verificar en la factura (al día siguiente de la prueba de extremo a extremo): si la cantidad de peticiones de HTTP API facturadas incluye los 401 (comparando con `Count`).
- Se actualizan `docs/api.md` (429 de cupo), `docs/arquitectura.md` y `docs/modelo-datos.md` (ítem de cupo).
