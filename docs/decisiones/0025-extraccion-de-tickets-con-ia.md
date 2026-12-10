# 0025: Extracción de tickets con IA

- **Estado:** aceptada e implementada (etapa 8)
- **Fecha:** 2026-12-10
- **Decidida por:** Claude, con la aprobación del usuario (decisiones D1 y D3 del plan de la etapa 8 y el cambio a "texto tal como está impreso" del 10/12/2026)

## Contexto
El procesador de tickets (ADR 0024) tiene que convertir una foto en fecha, importe, comercio, categoría y método de pago. CLAUDE.md pide que el dominio no sepa qué IA hay detrás, concurrencia reservada 2 en las Lambdas que llaman a Bedrock, y que a la IA le llegue lo mínimo. El ADR 0003 fijó la región (`eu-south-2`) y los perfiles de inferencia `eu.`, pero no el modelo.

Comprobado el 10/12/2026 (`docs/comandos/etapa-8.sh`, paso 1):
- El registro de invocaciones de Bedrock está **desactivado**.
- **Claude Haiku 5.5 tiene una cuota de 0 tokens/min** en esta cuenta (el valor por defecto de AWS es 10 M, `L-47520EB7`), también tras la verificación de la cuenta. Service Quotas no deja pedir por debajo del valor por defecto: subirla exige un caso de soporte.
- **Amazon Nova 2 Lite** (`eu.amazon.nova-2-lite-v1:0`): 8 M tokens/min y 200 peticiones/min. El perfil enruta a 6 regiones de la UE.
- La primera invocación dio `AccessDeniedException` "account is currently being verified": AWS verifica la cuenta en el primer uso de Bedrock (menos de 2 h).
- **Con una herramienta que pedía la fecha en ISO y el importe con punto, el modelo leyó 05/12/2026 como el 12 de mayo y devolvió el total con coma.**
- La cuenta tiene 10 de concurrencia de Lambda y debe dejar siempre 10 sin reservar: **no se puede reservar concurrencia**.

## Decisión

### 1. Modelo: Amazon Nova 2 Lite por el perfil `eu.` (D3)
`ID_MODELO=eu.amazon.nova-2-lite-v1:0`. Tiene visión, cuota suficiente y no necesita el formulario de primer uso ni Marketplace. Cambiar a Haiku (si algún día tiene cuota) es cambiar `ID_MODELO` y los ARNs de la política IAM: la API Converse es igual para los dos.

### 2. Puerto `ExtractorDeTickets` y adaptador Bedrock
- El dominio solo conoce `LecturaDeTicket` (los textos en bruto). El adaptador `ExtractorBedrock` usa la **API Converse con una herramienta forzada** (`toolChoice`) cuyo `inputSchema` es el contrato `contratos/ia/extraccion-ticket.v1.json`, con `temperature = 0` y 300 tokens como máximo.
- **La respuesta se vuelve a validar** contra el esquema: el modelo puede no respetarlo. Las Lambdas no empaquetan dependencias (ADR 0010), así que no se usa `jsonschema`: hay un validador mínimo que solo entiende las palabras clave del esquema (y falla con cualquier otra). El esquema va **copiado** en `infraestructura/esquema_de_extraccion.py`, porque el zip solo lleva `backend/`. Dos tests de contrato vigilan que la copia sea idéntica y que el validador decida lo mismo que `jsonschema`.

### 3. La IA extrae y el código interpreta
El esquema pide la **fecha y el total tal como están impresos** (`fechaImpresa: "05/12/2026"`, `totalImpreso: "15,79"`), y los convierte el dominio, de forma determinista y con tests:
- **Fecha:** siempre día/mes/año (`05/12/2026`, `5-12-26`, `05.12.2026`) o ISO, con hora detrás o sin ella. Se descarta si no existe, si es posterior a mañana o si tiene más de un año. "Hoy" es el de la España peninsular.
- **Total:** un separador seguido de exactamente dos cifras al final es el decimal; los demás separan miles en grupos de tres, y no pueden ser el mismo que el decimal. Sin decimales, solo el punto separa miles (`1.234` son 1.234 €; `15,799` no se acepta). Entre 0,01 y 1.000.000,00 €.
- **Lo dudoso se deja vacío**, sin tocar los demás campos, y la persona lo completa en la revisión. Una foto ilegible (o una respuesta que no cumple el esquema, o una imagen que Bedrock rechaza) deja el ticket `FALLIDO`. Un fallo pasajero (límite de peticiones, servicio caído, permisos) se propaga para que la cola lo reintente.

Con este esquema, la prueba real y la de extremo a extremo leyeron bien el ticket inventado: 5 de diciembre y 1.579 céntimos, en 1,3 a 6 s.

### 4. Protección de coste sin concurrencia reservada (D1)
- La notificación de S3 va a la cola `finanzas-tickets-subidos` y el mapeo de la cola al procesador tiene **`MaximumConcurrency = 2`**: nunca hay más de dos llamadas a Bedrock a la vez, sin reservar nada. Lotes de 1 y `ReportBatchItemFailures`: una foto que falla se reintenta sola, y tras 3 intentos va a `finanzas-tickets-fallidos`.
- Junto al cupo de 10 fotos por persona y día (ADR 0024) y la acción de Budgets, que adjunta un `Deny bedrock:*` al procesador al llegar a 10 $ reales (ADR 0019).
- Es la protección que sustituye a la "concurrencia reservada 2" de CLAUDE.md (sección 4, "Coste"), que la cuenta no permite. **El usuario actualiza esa frase** (CLAUDE.md lo edita él).

### 5. Privacidad y permisos
- A Bedrock solo le llegan **la imagen y unas instrucciones fijas**: ni el `sub`, ni la clave de S3, ni el id del ticket. Nada de la respuesta se registra en los logs (comprobado en la prueba de extremo a extremo).
- La política del procesador solo permite `bedrock:InvokeModel` sobre el perfil `eu.amazon.nova-2-lite-v1:0` y sobre el modelo en sus 6 regiones de destino **con la condición `bedrock:InferenceProfileArn` = el perfil `eu.`**. El simulador de IAM lo confirma: el perfil `global.`, otro modelo o el modelo sin el perfil dan `implicitDeny`. La regla del ADR 0003 queda garantizada por IAM, no solo por configuración.
- El registro de invocaciones debe seguir **desactivado** (`docs/producto.md`, "Privacidad").
- El procesador tiene `s3:ListBucket` sobre el bucket: sin él, leer una foto que ya no existe da 403 en lugar de 404 y se reintentaría hasta la cola de fallidos. A cambio puede listar las claves, que llevan el `sub` de cada persona; IAM no permite acotarlo más sin perder el 404 (revisión de seguridad de la etapa 8, R5).
- Los errores se registran con su tipo y su código, nunca con su mensaje: el de un error de S3 puede llevar la clave de la foto (`entrada/errores_en_logs.py`, revisión de seguridad R1).

## Alternativas descartadas
- **Claude Haiku 5.5**: cuota 0 en la cuenta y Marketplace. Probablemente lee mejor los tickets difíciles; se puede cambiar sin tocar el código.
- **Pedir al modelo la fecha en ISO y el importe en céntimos**: la prueba demostró que convierte mal los formatos españoles. Lo que debe dar siempre el mismo resultado no debe depender de un modelo.
- **Amazon Textract (AnalyzeExpense)**: otro servicio y otra API, sin sugerir la categoría, y con disponibilidad por región que habría que comprobar. Bedrock ya estaba previsto para la etapa 9.
- **Pedir el aumento de la concurrencia de Lambda**: Service Quotas no acepta menos de 1.000, y el usuario decidió no pedirlo (etapa 7).
- **`jsonschema` en la Lambda**: obligaría a empaquetar dependencias (ADR 0010) para validar un objeto de seis campos.

## Consecuencias
- Coste: menos de una décima de céntimo por foto (unos 1.600 tokens), con 2 a la vez como máximo y 10 por persona y día. **Coste residual aceptado** (revisiones del cierre, seguridad R7 y arquitectura R7): dos entregas del mismo mensaje, o varias subidas a la misma URL en sus 5 minutos, pueden llamar dos veces a Bedrock a la vez (solo una escritura gana); y un `read_timeout` seguido de reintento puede cobrar dos veces una lectura. Como mucho unas 2 lecturas por foto.
- Si cambia el modelo, se cambian `ID_MODELO`, los ARNs de la política del procesador (leídos de nuevo con `get-inference-profile`) y, si hace falta, las instrucciones. El dominio y los tests no cambian.
- Si el esquema de la IA cambia de forma incompatible, se crea `extraccion-ticket.v2.json` y su copia.
- Si las regiones de destino del perfil `eu.` cambian, la política se queda corta (el procesador daría `AccessDenied` y los mensajes acabarían en fallidos): se vuelve a leer `get-inference-profile` antes de cada cambio.
- Etapa 9 (resumen con IA): reutiliza el patrón (perfil `eu.`, condición `InferenceProfileArn`, registro de invocaciones desactivado) con otro puerto.
- Etapa 10 (réplica en otra región): `ID_MODELO` y los ARNs serán variables de Terraform (ADR 0003).
