# API

Todas las rutas con authorizer JWT de Cognito (ver "Autenticación", abajo). Prefijo `/v1` (**versionado de la API**). Contrato en `contratos/api/openapi.yaml`, que se escribe **antes** que el código.

| Método | Ruta | Notas |
|---|---|---|
| GET | `/v1/transacciones?mes=YYYY-MM&etiqueta=&metodoPago=` | De la más reciente a la más antigua, sin paginación: como mucho 500, con `truncado: true` si hay más (ADR 0008). Cada elemento lleva su `version` |
| POST | `/v1/transacciones` | `Idempotency-Key`; el `id` lo genera el cliente. 201 con `ETag` y `Location`. `origen` opcional: `MANUAL` (por defecto), `PLANTILLA` o `TICKET` con su `origenId` (ADR 0005). Con `TICKET`, `id` = `origenId` (el id del ticket): confirmar dos veces da 409 y no duplica (ADR 0024) |
| GET | `/v1/transacciones/{fecha}/{id}` | Una transacción, con su versión en `ETag` |
| PUT / DELETE | `/v1/transacciones/{fecha}/{id}` | `If-Match` obligatorio. Si el `PUT` cambia la fecha, la transacción se mueve (ADR 0002) y la respuesta lleva `Location` con la ruta nueva y el `ETag` nuevo |
| GET / POST | `/v1/plantillas` | `POST` con `Idempotency-Key` |
| GET / PUT / DELETE | `/v1/plantillas/{id}` | `PUT` y `DELETE` con `If-Match`. El registro en 5 segundos lo compone el frontend: lee la plantilla y llama a `POST /v1/transacciones` con `origen = PLANTILLA` (ADR 0005) |
| GET | `/v1/informes/resumen?mes=` | Tasa de ahorro (`tasaAhorroPuntosBasicos`, entero: 10000 = 100 %), fijos/variables, por categoría y por método (solo gastos). Un mes sin datos: ceros y `recalculadoEn: null`. ADR 0017 |
| GET | `/v1/informes/evolucion?hasta=YYYY-MM&meses=6` | Ingresos, gastos y tasa de ahorro de los `meses` (1 a 24) que acaban en `hasta` (obligatorio: el mes local lo sabe el cliente), también los meses sin datos. ADR 0017 |
| GET | `/v1/informes/proyeccion?hoy=` | Proyección a fin de mes y cuánto puedo gastar hoy. `hoy` es la fecha local del dispositivo, a ±1 día de la UTC (ADR 0021) |
| GET | `/v1/informes/comparativa?mes=` | Frente al mes anterior y a la media de 3 meses (ADR 0021) |
| GET | `/v1/informes/etiquetas/{etiqueta}` | |
| GET | `/v1/presupuestos` | Los presupuestos del usuario, por categoría (ADR 0022) |
| GET / PUT / DELETE | `/v1/presupuestos/{categoria}` | Solo categorías de gasto. `PUT` crea con `If-None-Match: *` (412 si ya existe) o cambia con `If-Match`; sin ninguna, 428; con las dos, 400. `DELETE` con `If-Match` |
| GET / POST | `/v1/recurrentes` | `POST` con `Idempotency-Key`; el `id` lo genera el cliente. Como mucho 30 (409 `limite-alcanzado`). Listado por `diaDelMes` y nombre (ADR 0023) |
| GET / PUT / DELETE | `/v1/recurrentes/{id}` | `PUT` y `DELETE` con `If-Match`. La generación del mes sube la versión: una edición con el `ETag` de antes da 412 |
| POST | `/v1/tickets/url-subida` | `Idempotency-Key`; el `id` lo genera el cliente. Presigned POST (JPEG, 2 MB). 10 fotos al día por persona (ítem `RECEIPTQUOTA#`, día UTC); al superarlo, 429 `cupo-agotado` con `Retry-After` (ADR 0024) |
| GET | `/v1/tickets` | Los abiertos (`PROCESANDO`, `PENDIENTE`, `FALLIDO`), los más recientes primero; como mucho 100, con `truncado` |
| GET / DELETE | `/v1/tickets/{id}` | `GET` con `ETag`; `DELETE` con `If-Match` descarta el ticket y borra su foto. **No hay ruta para confirmar**: el cliente registra con `POST /v1/transacciones` (`origen = TICKET`) y el ticket pasa a `CONFIRMADO` con el evento `TransaccionRegistrada` (ADR 0005 y 0024) |
| POST | `/v1/importaciones/url-subida` · GET `/v1/importaciones/{id}` | El informe incluye `posiblesDuplicadas` |

Errores con formato único (RFC 9457, `application/problem+json`): 400 validación, 401, 404, 409 (`conflicto`: el id ya existe; `peticion-en-curso`: otra petición con la misma `Idempotency-Key` aún no ha terminado, se reintenta con la misma clave; `limite-alcanzado`: 30 plantillas, ADR 0012), 412 versión, 422 clave de idempotencia reutilizada, 428 falta `If-Match`, 429 (`cupo-agotado`, ver abajo), 500.
- `type` es una URN (`urn:finanzas:problema:<codigo>`): identifica el problema sin inventar un dominio. El 400 añade `errores` (`campo` y `mensaje` por cada fallo).
- Los **429** (throttling), los **401 del authorizer** y los fallos de integración los genera **API Gateway** con su propio formato (`{"message": "..."}`), antes de llegar a la Lambda.
- **Protección frente a abuso** (ADR 0019), en dos capas:
  - **Throttling por ruta** en API Gateway (`RouteSettings`): escrituras 1 rps con ráfaga 5 (también el valor por defecto de cualquier ruta nueva), lecturas 5 rps con ráfaga 10. Es un límite **compartido por todas las personas** y **no frena** las peticiones sin token (las rechaza antes el authorizer, comprobado el 07/12/2026). Su 429 tiene el formato de API Gateway; se puede reintentar al cabo de unos segundos.
  - **Cupo diario por persona** en la Lambda (middleware `plataforma/cupo/`): 300 escrituras (`POST`, `PUT`, `DELETE`) y 3.000 lecturas (`GET`) por día UTC, configurables con `CUPO_ESCRITURAS_DIA` y `CUPO_LECTURAS_DIA`. Al agotarse, **429** `problem+json` `cupo-agotado` con `Retry-After` (segundos hasta el cambio de día), **sin** ejecutar el caso de uso ni la idempotencia. El frontend no reintenta ningún 429 automáticamente.

**Importes** en céntimos enteros (`importeCentimos`), también en la API: nunca decimales en JSON.

**Bloqueo optimista** (CLAUDE.md 3.4, ADR 0009): `ETag` fuerte con la versión entre comillas (`"3"`). En `If-Match`:
- Sin la cabecera → **428**. Versión que no es la actual → **412**. La transacción no existe → **404**.
- `*`, ETags débiles (`W/"3"`) o listas → **400**: `*` se saltaría el bloqueo.

**Autenticación** (ADR 0011): el cliente envía el **access token** de Cognito en `Authorization: Bearer <token>` (esquema `bearerAuth` del contrato). El 401 llega de dos sitios:
- **API Gateway** (`{"message": "Unauthorized"}`), sin invocar la Lambda: sin token, o con un token con la firma mal, de otro emisor o cliente, o caducado.
- **La Lambda** (`problem+json`, `urn:finanzas:problema:no-autenticado`): el token es válido pero no es un access token (`token_use`; el ID token no sirve) o su `sub` no tiene forma de UUID.

El usuario es siempre el claim `sub` (`requestContext.authorizer.jwt.claims.sub`); ninguna cabecera ni campo del cuerpo puede cambiarlo. La cabecera temporal `x-usuario-prueba` de la etapa 2 ya no existe.

CORS limitado al dominio de CloudFront (y `http://localhost:5173` en desarrollo).

## Cálculos del dominio (funciones puras en `informes/dominio/`)
- **Tasa de ahorro** = `(ingresos − gastos) / ingresos`, en **puntos básicos enteros** redondeados (los .5 lejos del cero); sin ingresos, `null` (nunca dividir entre cero). ADR 0017.
- **Proyección a fin de mes** (ADR 0021, desde las copias `INFTX#` del mes) = fijos del mes + recurrentes pendientes (0 hasta la etapa 7) + redondear(variables hasta hoy × días del mes ÷ día de hoy) + variables con fecha futura. "Hasta hoy" incluye hoy; los futuros no se extrapolan.
- **Cuánto puedo gastar hoy** = suelo((ingresos del mes − fijos − recurrentes pendientes − variables hasta hoy − variables futuros) ÷ días restantes, incluido hoy). Negativo: se muestra como aviso. **Sin ingresos en el mes: `null`** (`SIN_INGRESOS`), para no avisar en falso a principio de mes.
- **Media de 3 meses** (comparativa): solo con los meses que tengan datos (`numTransacciones > 0`); la respuesta indica cuántos se usaron. Redondeos: al céntimo, con los ,5 lejos del cero; "puedo gastar", siempre hacia abajo.
