# Producto

Aplicación web de finanzas personales para mí y algunas personas cercanas.

## Funciones
1. Registrar **gastos** e **ingresos**: importe, fecha, categoría, **método de pago** (efectivo, tarjeta, Bizum, transferencia), **fijo o variable**, **etiquetas libres** (`#viaje-lisboa`) y nota.
2. **Registro en 5 segundos**: plantillas de movimientos frecuentes que se registran con un toque, y valores por defecto inteligentes (fecha de hoy, último método de pago usado).
3. **Tasa de ahorro mensual**: `(ingresos − gastos) / ingresos`, con su evolución.
4. **Fijos frente a variables**: cuánto es gasto comprometido y cuánto dinero es realmente "libre".
5. **Proyección a fin de mes** y, derivado de ella, **cuánto puedo gastar hoy**.
6. **Comparativa** con el mes anterior y con la media de los últimos 3 meses, por categoría.
7. **Totales por etiqueta** y **por método de pago** (para no perder de vista el efectivo).
8. **Importación de CSV** (extractos del banco) para tener historia desde el primer día.
9. **Presupuestos** por categoría con aviso por email.
10. **Movimientos recurrentes** que se crean solos.
11. **Foto de ticket** procesada con IA, que yo confirmo antes de guardar.
12. **Resumen mensual por email generado con IA** el día 1 de cada mes.

## Interfaz (versión 2, ADR 0034)
- Navegación con una barra (Inicio, Resumen, Tickets y **Más**, que agrupa Presupuestos, Plantillas, Recurrentes, Importar y Mi cuenta).
- Registro con importe grande y chips de las categorías más usadas del mes; lo demás, en un desplegable.
- En la lista del mes, cada movimiento se puede **editar** (el mismo formulario, en su sitio, con `If-Match`) o borrar (mejora 06).
- El tema de color (verde, rosa o azul, en el dispositivo) tiñe toda la app, en claro y en oscuro; respeta el alto contraste y reducir movimiento.
- "Cuánto puedo gastar hoy" (función 5) sigue en la proyección de Resumen; no hay un bloque propio en Inicio (decisión D3 del plan, reversible).
- Staging se distingue de producción por un distintivo ámbar "Staging · datos reales" (usa los datos reales, ADR 0033).

## Contexto
Proyecto **temporal**: vive mientras dure mi cuenta de AWS del **plan gratuito**. Lo importante es aprender, mantener el coste bajo y que todo sea **replicable**. Estrategia: se monta con la **AWS CLI**, registrando cada recurso en `docs/registro-recursos.md` y cada comando en `docs/comandos/`. La codificación en Terraform se descartó (ADR 0028).

## Limitaciones conocidas
- **Duplicados entre lo manual y lo importado.** Un gasto apuntado a mano y luego importado desde el CSV del banco tiene IDs distintos (UUID frente a hash de fila), así que queda dos veces. La importación no lo bloquea: el informe de importación marca como **"posible duplicado"** las filas con la misma fecha e importe que un movimiento manual, para que yo decida.
- **Recurrentes con día 29, 30 o 31**: en los meses más cortos se crean el último día del mes (ver `docs/etapas.md`, etapa 7).

## Privacidad
Son datos financieros de personas cercanas, no solo míos.
- **Logs**: nunca tokens, emails ni importes asociados a una persona.
- **Tickets (etapa 8, ADR 0024 y 0025)**: la foto de un ticket es en sí un **dato personal** (puede llevar el nombre, el NIF o los últimos dígitos de la tarjeta).
  - **Antes de subirla**, el navegador la comprime y la vuelve a codificar: se pierden los metadatos EXIF (ubicación GPS, modelo del móvil, hora). La web avisa junto al botón de que la foto pasa por un servicio de IA de Amazon en la UE, de que se borra a los 30 días y de que conviene tapar el nombre o la tarjeta.
  - **A Bedrock solo llegan la imagen y unas instrucciones fijas**: ni el usuario, ni la clave de S3, ni el id del ticket. Se usa el perfil de inferencia `eu.amazon.nova-2-lite-v1:0`: la foto se procesa en **alguna de las 6 regiones de la UE** del perfil (eu-north-1, eu-west-3, eu-south-1, eu-south-2, eu-west-1, eu-central-1), **no necesariamente en España**. La política IAM del procesador impide por IAM usar otro perfil (p. ej. `global.`) u otro modelo (ADR 0003).
  - El **registro de invocaciones de Bedrock está desactivado** (comprobado el 10/12/2026 con `get-model-invocation-logging-configuration`): AWS no guarda ni las imágenes ni las respuestas. No activarlo nunca.
  - **Dónde vive y cuánto**: la foto en el bucket privado `finanzas-tickets-340cec2e` (cifrado SSE-S3, sin acceso público), **solo hasta que la IA la ha leído**: se borra en cuanto el ticket queda `PENDIENTE` o `FALLIDO` (mantenimiento 01). Si ese borrado fallara, o la foto nunca llegara a procesarse, el ciclo de vida la quita a los **30 días**; y descartar el ticket también la borra. El ítem `RECEIPT#` con lo leído (fecha, importe, categoría, método y comercio) caduca también a los 30 días; el comercio pasa a la `nota` del movimiento si la persona lo confirma.
  - **Los logs** no guardan la foto, lo leído ni el `sub`: solo el id del ticket como `correlation_id`.
  - **Excepción conocida:** la cola `finanzas-tickets-fallidos` puede guardar hasta 4 días (SSE-SQS) la clave de una foto que no se pudo procesar (`<sub>/<idTicket>.jpg`, sin la foto) o un evento `TransaccionRegistrada` de un ticket. Caduca sola, como las demás.
  - **Borrado** (`borrar-usuario.sh`, ADR 0027): además de los ítems, los objetos con prefijo `<sub>/` del bucket de tickets.
- **Resumen con IA (etapa 9, ADR 0026)**: el día 1 de cada mes, un email con el resumen del mes anterior.
  - **A Bedrock solo llegan cifras agregadas**, ya formateadas en euros, y unas instrucciones fijas. Exactamente (lo fija un test): el mes; ingresos, gastos, gastos fijos, gastos variables, ahorro y tasa de ahorro; las 3 categorías con más gasto, con su importe y su porcentaje del gasto; y del mes anterior, su nombre, sus gastos, la diferencia y la variación del gasto y su tasa de ahorro. Nunca movimientos, notas, comercios, etiquetas, métodos de pago, el nombre, el email ni el `sub`: el puerto ni siquiera recibe el usuario. Mismo perfil `eu.amazon.nova-2-lite-v1:0` que los tickets (alguna de las 6 regiones de la UE) y registro de invocaciones desactivado.
  - **Las cifras del email las calcula la app**; la IA solo escribe un comentario de 2 o 3 frases, sin enlaces, dominios, direcciones, teléfonos ni HTML, y el email dice que es de una IA. Si la respuesta no vale, el email sale sin comentario.
  - **Dónde vive:** resumen-ia guarda su propia copia de los agregados de cada mes (`RESUMENIACOPIA#`, sin métodos de pago) y una marca por mes enviado (`RESUMENIA#`). Las dos caducan el día 1 del tercer mes siguiente.
  - **El email viaja por correo normal**, fuera de AWS, por la misma suscripción filtrada que los avisos de presupuestos: cifras agregadas del mes, ni movimientos ni notas.
  - **Excepción conocida:** `finanzas-copia-resumen-ia-fallidos` puede guardar hasta 4 días (SSE-SQS) el `ResumenMensualRecalculado` completo (con `usuarioId` e importes por categoría) si la copia falla de forma repetida. La cola del generador solo guarda `{}` o `{"mes": ...}`.
  - **Los logs** del generador solo llevan recuentos y el mes; nunca el `sub`, las cifras ni el texto de la IA (lo comprueba `scripts/probar-resumen-ia.sh`).
- **Alta** (ADR 0030): solo con el código de invitación, el mismo para todas las personas, y con un tope de 8 cuentas. Antes de crear la cuenta, la web muestra una nota de privacidad (dónde están los datos, el resumen con IA solo con cifras agregadas, los emails de avisos y el derecho a borrar, con los 35 días de las copias) y pide marcar que se ha leído. El código no se guarda en ningún sitio (solo su hash), y los logs del alta no llevan el email, el `sub` ni el código.
- **Derecho a borrar** (ADR 0027): `scripts/borrar-usuario.sh <sub>` simula por defecto; con `--confirmar` (y escribiendo `BORRAR`) desactiva la cuenta y cierra sus sesiones, da de baja su suscripción de email, borra sus objetos `<sub>/` en los dos buckets, borra todos sus ítems `PK = USER#<sub>` por rondas (hasta ver la partición vacía dos veces), espera 5 minutos y vuelve a comprobarlo todo (los reintentos llegan tarde), y borra su cuenta de Cognito. Después hay que **repetir la simulación** a la hora que indica (1 h y 24 h después). Comprobado con `scripts/probar-borrado.sh`.
  - **Excepción conocida (copias continuas, ADR 0029):** los datos siguen en las copias PITR de la tabla hasta 35 días después del borrado; no se pueden borrar de forma selectiva. De una restauración nunca se recuperan los datos de una persona borrada.
  - **Limitación conocida:** el access token que ya tuviera sigue valiendo hasta que caduca (60 minutos): conviene borrar cuando la persona no está usando la app.
  - **Avisa** (sin tocarlas) de las suscripciones compartidas, sin filtro, con filtro no estándar o pendientes de confirmar, y de las colas del proyecto con mensajes (de trabajo y de fallidos).
  - **Excepción conocida:** `finanzas-idempotencia` guarda durante 24 h la respuesta de cada alta (con su importe y su nota) para poder repetirla. Su clave es un hash del usuario y la `Idempotency-Key`, así que no se puede buscar por usuario: esos registros **no se borran con el resto, caducan solos** (24 h más el retraso del borrado por TTL de DynamoDB, que puede ser de unos días). Se explica a cada persona junto con lo demás.
  - **Importación (ADR 0020):** el CSV se borra en cuanto se procesa (y, si algo falla, por el ciclo de vida del bucket: S3 cuenta 1 día y lo redondea a la medianoche UTC siguiente, así que como mucho unos 2 días). El concepto de cada fila se guarda como la `nota` del movimiento. **Excepción conocida:** la cola `finanzas-solicitudes-transacciones-fallidos` puede guardar conceptos hasta 4 días (cifrada con SSE-SQS) si la creación de una transacción falla de forma repetida; como las de abajo, `borrar-usuario.sh` no la encuentra y caduca sola.
  - **Excepción conocida (etapa 5, ADR 0016):** las colas `finanzas-proyector-resumen-fallidos` y `finanzas-proyector-etiquetas-fallidos` guardan el evento completo (con `usuarioId`, importes, categorías y etiquetas, **sin** la nota) cuando un proyector falla de forma repetida. No tienen `PK = USER#<sub>`, así que `borrar-usuario.sh` no las encuentra: **caducan solas a los 4 días**, cifradas con SSE-SQS. Normalmente están vacías (lo comprueba la prueba de extremo a extremo).
- **Presupuestos y recurrentes (etapa 7, ADR 0022 y 0023):**
  - **Email de los avisos y del resumen:** la dirección de cada persona se guarda en su suscripción al tema SNS `finanzas-avisos` (no en DynamoDB). `borrar-usuario.sh` **la da de baja** (solo la de filtro exacto con su `sub`, ADR 0027).
  - **El aviso viaja por email normal**, fuera de AWS: lleva la categoría, el mes, el límite y lo gastado (ni movimientos ni notas).
  - **Excepción conocida:** `finanzas-alertas-presupuesto-fallidos` puede guardar hasta 4 días (cifrada con SSE-SQS) el `ResumenMensualRecalculado` completo, con `usuarioId` e importes por categoría, si los avisos fallan de forma repetida. Caduca sola, como las demás.
  - **Excepción conocida:** las colas de fallidos del publicador y de las solicitudes de transacciones pueden guardar ahora también el **nombre de un recurrente** (viaja como `nota`), con las mismas condiciones.
- Cada persona sabe, antes de tener acceso (al registrarse con el código, en la nota de privacidad de la web; si la invita el propietario, se lo cuenta él), qué datos se guardan, que las fotos de tickets pasan por un servicio de IA de AWS en la UE (Amazon Nova 2 Lite en Bedrock), con lo explicado arriba en "Tickets", que el comentario de su resumen mensual lo escribe esa misma IA a partir solo de cifras agregadas ("Resumen con IA") y que puede pedir que se borre todo lo suyo ("Derecho a borrar").
- **Acceso** (ADR 0011 y 0030): cada persona crea su cuenta con el código de invitación (o la crea el propietario con `invitar-persona.sh`); como mucho 8 cuentas. Se entra con el email y una contraseña de al menos 8 caracteres con mayúscula, minúscula y número. El MFA con una app de autenticación (TOTP) es **opcional**: cada persona decide si lo activa en su cuenta. Sin él, la cuenta depende solo de la contraseña: conviene explicárselo a cada persona.
