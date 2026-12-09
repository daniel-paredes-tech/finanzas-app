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

## Contexto
Proyecto **temporal**: vive mientras dure mi cuenta de AWS del **plan gratuito**. Lo importante es aprender, mantener el coste bajo y que todo sea **replicable**. Estrategia: se monta con la **AWS CLI**, registrando cada recurso, y al final se **codifica en Terraform** con bloques `import`.

## Limitaciones conocidas
- **Duplicados entre lo manual y lo importado.** Un gasto apuntado a mano y luego importado desde el CSV del banco tiene IDs distintos (UUID frente a hash de fila), así que queda dos veces. La importación no lo bloquea: el informe de importación marca como **"posible duplicado"** las filas con la misma fecha e importe que un movimiento manual, para que yo decida.
- **Recurrentes con día 29, 30 o 31**: en los meses más cortos se crean el último día del mes (ver `docs/etapas.md`, etapa 7).

## Privacidad
Son datos financieros de personas cercanas, no solo míos.
- **Logs**: nunca tokens, emails ni importes asociados a una persona.
- **Tickets (etapa 8)**: a Bedrock solo se le envía la imagen del ticket, sin identificador ni datos del usuario. La imagen se borra a los 30 días (ciclo de vida del bucket).
- **Resumen con IA (etapa 9)**: el prompt recibe solo números agregados de los `SUMMARY`, nunca transacciones individuales ni el nombre o el email.
- **Derecho a borrar**: `scripts/borrar-usuario.sh <sub>` elimina todos los ítems `PK = USER#<sub>`, los objetos del usuario en los buckets y el usuario de Cognito (etapa 9).
  - **Excepción conocida:** `finanzas-idempotencia` guarda durante 24 h la respuesta de cada alta (con su importe y su nota) para poder repetirla. Su clave es un hash del usuario y la `Idempotency-Key`, así que no se puede buscar por usuario: esos registros **no se borran con el resto, caducan solos** (24 h más el retraso del borrado por TTL de DynamoDB, que puede ser de unos días). Se explica a cada persona junto con lo demás.
  - **Importación (ADR 0020):** el CSV se borra en cuanto se procesa (y, si algo falla, por el ciclo de vida del bucket: S3 cuenta 1 día y lo redondea a la medianoche UTC siguiente, así que como mucho unos 2 días). El concepto de cada fila se guarda como la `nota` del movimiento. **Excepción conocida:** la cola `finanzas-solicitudes-transacciones-fallidos` puede guardar conceptos hasta 4 días (cifrada con SSE-SQS) si la creación de una transacción falla de forma repetida; como las de abajo, `borrar-usuario.sh` no la encuentra y caduca sola.
  - **Excepción conocida (etapa 5, ADR 0016):** las colas `finanzas-proyector-resumen-fallidos` y `finanzas-proyector-etiquetas-fallidos` guardan el evento completo (con `usuarioId`, importes, categorías y etiquetas, **sin** la nota) cuando un proyector falla de forma repetida. No tienen `PK = USER#<sub>`, así que `borrar-usuario.sh` no las encuentra: **caducan solas a los 4 días**, cifradas con SSE-SQS. Normalmente están vacías (lo comprueba la prueba de extremo a extremo).
- **Presupuestos y recurrentes (etapa 7, ADR 0022 y 0023):**
  - **Email de los avisos:** la dirección de cada persona se guarda en su suscripción al tema SNS `finanzas-avisos` (no en DynamoDB). `borrar-usuario.sh` (etapa 9) debe **darla de baja**.
  - **El aviso viaja por email normal**, fuera de AWS: lleva la categoría, el mes, el límite y lo gastado (ni movimientos ni notas).
  - **Excepción conocida:** `finanzas-alertas-presupuesto-fallidos` puede guardar hasta 4 días (cifrada con SSE-SQS) el `ResumenMensualRecalculado` completo, con `usuarioId` e importes por categoría, si los avisos fallan de forma repetida. Caduca sola, como las demás.
  - **Excepción conocida:** las colas de fallidos del publicador y de las solicitudes de transacciones pueden guardar ahora también el **nombre de un recurrente** (viaja como `nota`), con las mismas condiciones.
- Cada persona sabe, antes de darle acceso, qué datos se guardan y que las fotos pasan por un servicio de IA de AWS.
- **Acceso** (ADR 0011): las cuentas las crea el propietario; no hay registro abierto. Se entra con el email y una contraseña de al menos 8 caracteres con mayúscula, minúscula y número. El MFA con una app de autenticación (TOTP) es **opcional**: cada persona decide si lo activa en su cuenta. Sin él, la cuenta depende solo de la contraseña: conviene explicárselo a cada persona.
