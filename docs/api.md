# API

Todas las rutas con authorizer JWT. Prefijo `/v1` (**versionado de la API**). Contrato en `contratos/api/openapi.yaml`, que se escribe **antes** que el código.

| Método | Ruta | Notas |
|---|---|---|
| GET | `/v1/transacciones?mes=YYYY-MM&etiqueta=&metodoPago=` | |
| POST | `/v1/transacciones` | `Idempotency-Key`; el `id` lo genera el cliente |
| PUT / DELETE | `/v1/transacciones/{fecha}/{id}` | `If-Match` obligatorio. Si el `PUT` cambia la fecha, la transacción se mueve (ADR 0002) y la respuesta lleva `Location` con la ruta nueva y el `ETag` nuevo |
| GET / POST | `/v1/plantillas` | |
| PUT / DELETE | `/v1/plantillas/{id}` | `If-Match` |
| POST | `/v1/plantillas/{id}/registrar` | `Idempotency-Key`. El registro en 5 segundos |
| GET | `/v1/informes/resumen?mes=` | Tasa de ahorro, fijos/variables, por categoría y método |
| GET | `/v1/informes/evolucion?meses=6` | Tasa de ahorro mes a mes |
| GET | `/v1/informes/proyeccion` | Proyección a fin de mes y cuánto puedo gastar hoy |
| GET | `/v1/informes/comparativa?mes=` | Frente al mes anterior y a la media de 3 meses |
| GET | `/v1/informes/etiquetas/{etiqueta}` | |
| GET / PUT | `/v1/presupuestos` | |
| GET / POST | `/v1/recurrentes` · DELETE `/v1/recurrentes/{id}` | |
| POST | `/v1/tickets/url-subida` | Límite diario de fotos (ítem `RECEIPTQUOTA#`); al superarlo, 429 |
| GET | `/v1/tickets?estado=PENDIENTE` | |
| POST | `/v1/tickets/{id}/confirmar` | `Idempotency-Key` |
| POST | `/v1/importaciones/url-subida` · GET `/v1/importaciones/{id}` | El informe incluye `posiblesDuplicadas` |

Errores con formato único (RFC 9457, `application/problem+json`): 400 validación, 401, 404, 409 conflicto, 412 versión, 422 clave de idempotencia reutilizada, 429, 500.

CORS limitado al dominio de CloudFront (y `http://localhost:5173` en desarrollo).

## Cálculos del dominio (funciones puras en `informes/dominio/`)
- **Tasa de ahorro** = `(ingresos − gastos) / ingresos`; sin ingresos, `null` (nunca dividir entre cero).
- **Proyección a fin de mes** = gastos fijos del mes (registrados + recurrentes pendientes) + (gastos variables hasta hoy ÷ días transcurridos) × días del mes.
- **Cuánto puedo gastar hoy** = (ingresos del mes − fijos totales − gastos variables hasta hoy) ÷ días restantes, incluido hoy. Si es negativo, se muestra como aviso.
- **Media de 3 meses**: solo con los meses que tengan datos; la respuesta indica cuántos meses se usaron.
