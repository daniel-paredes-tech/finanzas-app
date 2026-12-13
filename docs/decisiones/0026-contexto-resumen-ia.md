# 0026: Contexto resumen-ia

- **Estado:** aceptada e implementada (etapa 9)
- **Fecha:** 2026-12-13
- **Decidida por:** Claude, con la aprobación del usuario (decisiones D1 a D5 del plan de la etapa 9; los detalles de la sección 6, al escribir el código)

## Contexto
El día 1 de cada mes, cada persona debe recibir por email un resumen del mes anterior redactado con IA (`docs/etapas.md`, etapa 9). Las restricciones:
- **Privacidad** (`docs/producto.md`): al modelo solo le llegan números agregados de los `SUMMARY`, nunca movimientos, notas, comercios, el nombre, el email ni el `sub`.
- **Propiedad de ítems** (CLAUDE.md 3.2): los `SUMMARY#` son de informes. Ningún otro contexto los lee, y los contextos no se llaman entre sí.
- **Idempotencia** (CLAUDE.md 3.5): ejecutar el generador dos veces el mismo mes envía un solo email, con la marca `RESUMENIA#<YYYY-MM>` escrita **antes** de enviar.
- **Coste**: Bedrock por el perfil `eu.` (ADR 0003 y 0025). La cuenta no permite reservar concurrencia (ADR 0025, D1).

## Decisión

### 1. Copia propia de los resúmenes (D1)
`finanzas-copia-resumen-ia` consume `ResumenMensualRecalculado` (su propia regla, destino con DLQ y cola de fallidos, ADR 0016) y guarda `RESUMENIACOPIA#<YYYY-MM>` en la partición de la persona: ingresos, gastos, fijos, variables, gasto por categoría (**solo de gasto**), tasa de ahorro y número de movimientos. **Sin métodos de pago**: no hacen falta (minimización).
- Se escribe con `UpdateItem` y la condición `attribute_not_exists(PK) OR versionResumen < :v`: un evento repetido o atrasado no cambia nada. Es naturalmente idempotente: no necesita ítems `EVENTO#`.
- `creadoEn` se conserva con `if_not_exists`. No es editable desde la API (sin `version`), y su `tipoEntidad` no está en el filtro del stream: no produce eventos.
- Las categorías de gasto son una copia a propósito de la lista de transacciones (ADR 0012), vigilada por `test_listas_del_dominio.py`.

### 2. A quién escribir: el GSI1 de las copias (D2)
La copia lleva `GSI1PK = RESUMENIAMES#<YYYY-MM>` y `GSI1SK = USER#<sub>`. El generador consulta el GSI1 del mes y obtiene exactamente las personas con resumen ese mes, paginando. La política IAM solo le deja consultar el índice con claves `RESUMENIAMES#*`.

### 3. Orden por persona y garantía "como mucho una vez" (D3)
1. Sin movimientos (`numTransacciones = 0`, p. ej. tras borrar todo el mes): nada.
2. **¿Ya enviado?** Lectura consistente de la marca: si existe, no se llama ni a la IA (no se paga por un email que no sale).
3. Se compone el resumen y **la IA redacta** el comentario.
4. **Marca** `RESUMENIA#<YYYY-MM>` con `attribute_not_exists(PK)`. Si otra ejecución marcó antes, no se envía.
5. **Envío** por SNS. Si falla, se **quita la marca** (compensación, como el ADR 0022) y la persona cuenta como fallida. Si **no se sabe** si salió (SNS no respondió a tiempo o la conexión se cortó tras enviar: `EnvioIncierto`), la marca **se queda**: quitarla podría mandar dos emails. Por lo mismo, el cliente de SNS va **sin reintentos de botocore**, que reintentaría un timeout de lectura (revisión de arquitectura, R1).

Un fallo con una persona no para a las demás. Al final, si hubo fallos, la invocación falla (`FallosAlEnviar`): Lambda la reintenta (2 veces, invocación asíncrona) y las marcas impiden repetir los emails ya enviados. El hueco que queda es pequeño: si la Lambda muere entre marcar y enviar, ese email se pierde; es preferible a mandar dos.

### 4. La IA comenta y el código pone las cifras (D4)
- El dominio compone `ResumenDelMes`: ingresos, gastos, ahorro, tasa, fijos y variables, las **3 categorías principales** con su peso (a igual gasto, por el código) y la comparación con el mes anterior (diferencia y variación del gasto; sin variación si el anterior no tuvo gastos; sin comparación si no tuvo movimientos). Las proporciones son enteros en puntos básicos, con los medios redondeados alejándose de cero, sin `float`.
- **La tabla del email la escribe el código**; la IA solo aporta 2 o 3 frases. Una cifra inventada por el modelo nunca llega a la persona, y el email dice que el comentario es de una IA.
- Puerto `RedactorDeResumen` y adaptador Bedrock: Nova 2 Lite por el perfil `eu.` (la misma política IAM que el procesador de tickets, ADR 0025), Converse con instrucciones fijas en `system`, un único mensaje con el JSON de `datos_para_la_ia` (importes ya en euros con formato español) y la herramienta forzada `redactar_resumen` (esquema en `contratos/ia/redaccion-resumen.v1.json`, copia vigilada por un test). `temperature` 0,3.
- **El puerto no recibe el usuario**: por su forma, no hay manera de que el `sub` llegue al modelo. Un test fija la lista exacta de campos que recibe.
- La respuesta se revalida con `Comentario`: hasta 1.200 caracteres, texto plano, sin caracteres de control ni de cambio de dirección, **sin enlaces (también un dominio suelto como `ejemplo.es`), direcciones de email, HTML ni teléfonos** (9 o más cifras seguidas). Un email con un enlace o un teléfono escritos por una IA se parecería a un *phishing* (revisión de seguridad, R5).
- Lo que recibe el modelo, exactamente (fijado por un test): el mes; ingresos, gastos, fijos, variables, ahorro y tasa de ahorro; las 3 categorías principales con su importe y su porcentaje; y del mes anterior, el mes, sus gastos, la diferencia y la variación del gasto y su tasa de ahorro. Sin el número de movimientos, que no usaba (revisión de seguridad, R4).

### 5. Disparo y coste (D5)
- EventBridge Scheduler `finanzas-app/finanzas-generador-resumen-ia`: `cron(0 8 1 * ? *)` en Europe/Madrid, con `Input` `{"programadoPara": "<aws.scheduler.scheduled-time>"}`: el mes es el anterior al de la hora **programada** (fecha peninsular), así que un reintento o un mensaje reinyectado desde la cola de fallidos otro día resume el mismo mes (revisión de arquitectura, R2; como recurrentes). Para pruebas o para recuperar un mes, `{"mes": "YYYY-MM"}`; `{}` usa la fecha de hoy.
- Los reintentos de una invocación fallida (`FallosAlEnviar`) los hace **Lambda** (invocación asíncrona: 2, en 6 h); los 185 intentos del Scheduler solo cubren los fallos de entrega.
- Una invocación al mes que recorre a las personas en serie: timeout de 300 s y sin concurrencia reservada (la cuenta no lo permite y no hace falta). Su rol y el de la copia están en el corte de Budgets (20 roles).
- Coste: una llamada a Nova 2 Lite por persona y mes, unos 700 tokens.
- El rol del Scheduler solo puede invocar el generador y escribir en su cola. Su confianza exige `aws:SourceAccount` y, como `aws:SourceArn`, el ARN del **grupo** `schedule-group/finanzas-app`. Primero se intentó con el ARN de la programación: AWS lo rechaza (*"Do not scope the aws:SourceArn statement to a specific schedule"*), y el mismo error tenía el rol de recurrentes desde el 09/12 (ver ADR 0023).

### 6. Decidido al escribir el código
- **Caducidad (TTL):** la copia y la marca de un mes caducan el día 1 del **tercer** mes siguiente. La copia de noviembre sirve para su email (01/12) y para comparar en el de diciembre (01/01); la marca, para que los reintentos no repitan el email.
- **Si la IA responde algo que no cumple** (no llama a la herramienta, o el comentario no es válido), el email sale **sin comentario**, con las cifras. Si Bedrock falla (límite de peticiones, permisos, una petición rechazada), la persona cuenta como fallida y se reintenta.
- Los logs y la respuesta del generador solo llevan recuentos y el mes; las métricas, `ResumenesIAEnviados` y `ResumenesIAFallidos`.

## Alternativas descartadas
- **Leer los `SUMMARY#` de informes**: rompe la propiedad de ítems (CLAUDE.md 3.2).
- **Pedírselos a informes por su API**: los contextos no se llaman entre sí, y haría falta una identidad de servicio en una API pensada para personas.
- **`ListUsers` de Cognito para saber a quién escribir**: acopla con la identidad, pide otro permiso y escribiría también a quien no tiene movimientos.
- **Que la IA escriba el email entero**: cualquier cifra mal leída o inventada llegaría a la persona.
- **Marcar después de enviar**: dos ejecuciones simultáneas enviarían dos emails.
- **Rellenar las copias de meses pasados con una migración**: no hace falta. Las copias empiezan el 13/12/2026, y el primer email real es el del 01/01/2027.

## Consecuencias
- Cada persona nueva necesita su suscripción de email con su filtro (ADR 0022). Sin ella, el resumen se publica en SNS pero no llega a nadie.
- El email viaja por correo normal, fuera de AWS: lleva cifras agregadas del mes, sin movimientos ni notas (`docs/producto.md`, "Privacidad").
- Un resumen recalculado **después** del día 1 (un gasto atrasado) no genera un segundo email: el de ese mes ya salió con las cifras de ese momento.
- La cola `finanzas-copia-resumen-ia-fallidos` puede guardar hasta 4 días el evento completo (con `usuarioId` e importes), como las demás. La del generador solo guarda `{}` o `{"mes": ...}`.
- `apagar-app.sh` pausa también la programación mensual; un mes perdido se envía invocando el generador con `{"mes": "YYYY-MM"}`.
- **El primer email real (01/01/2027) irá sin comparación** para casi todas las personas: solo tendrá copia de noviembre quien cambie algo de noviembre desde el 13/12/2026. No es un error de datos, y la app se empezará a usar de verdad al terminar el proyecto (revisión de arquitectura, R6).

### Riesgos aceptados en la revisión (13/12/2026)
- **Permisos por atributo (revisión de seguridad, R2).** `LeadingKeys USER#*` no limita la SK: un fallo de código del generador podría leer, sustituir o borrar otro ítem de la persona. Se reduce en el código (la copia se lee con una `ProjectionExpression` de sus atributos; `desmarcar` solo borra si `tipoEntidad` es una marca). Las condiciones IAM `dynamodb:Attributes` afectarían por igual a los 18 roles anteriores, que tienen el mismo patrón: se valoran para todo el proyecto en la etapa 10 (`docs/estado.md`, "Pendiente").
- **Meses caducados (revisión de seguridad, R6).** El TTL de DynamoDB borra con días de retraso y sin orden: si la marca de un mes viejo desaparece antes que su copia, una invocación **manual** de ese mes reenviaría un resumen antiguo. No se filtra por `expiraEn` porque la prueba E2E usa meses antiguos (2020) para estar aislada. Solo pasa con una invocación a mano de un mes viejo.

## Implementación (etapa 9, 13/12/2026)
- Código: `backend/contextos/resumen_ia/` (dos handlers: `entrada/copias.py` y `entrada/generador.py`). Recursos: `docs/registro-recursos.md`; comandos: `docs/comandos/etapa-9.sh` (B1 y B2).
- Prueba E2E `scripts/probar-resumen-ia.sh`: 0 fallos. Dos ejecuciones con `{"mes": "2020-02"}` enviaron un solo resumen (`enviados` 1, luego `yaEnviados` 1, una marca), con comentario de la IA y el `sub` fuera de los logs. El email llegó a la suscripción de prueba (`+prueba`, filtrada a `prueba-a`) con las cifras correctas.
