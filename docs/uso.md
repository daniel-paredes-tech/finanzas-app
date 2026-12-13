# Guía de uso y operación

Cómo usar y mantener la app ya en marcha. Todo se hace con la AWS CLI y el perfil `finanzas`
(`aws login --profile finanzas` si la sesión ha caducado). Ningún comando de esta guía lleva
emails ni datos de nadie escritos: se pasan como argumento.

- **Web:** https://d2p2v3xreq3qqe.cloudfront.net (en el móvil, "Añadir a pantalla de inicio").
- **Región:** `eu-south-2` (España).

## Invitar a alguien

```zsh
scripts/invitar-persona.sh
```

Pregunta el email (así no queda en el historial de la terminal) y pide confirmarlo: con una
errata, un desconocido recibiría una cuenta. Si se corta a medias, se vuelve a ejecutar: si la
cuenta ya existe, solo crea la suscripción.

1. Cognito le envía un email con una **contraseña temporal** (caduca en 7 días). Al entrar por
   primera vez elige la suya.
2. AWS le envía otro email para **confirmar los avisos** (presupuestos y resumen mensual). Si no
   lo confirma, la app funciona igual, pero no recibe emails.
3. El script imprime su `sub`. Guárdalo donde guardes tus notas privadas, **no en el
   repositorio**: es lo que piden `borrar-usuario.sh` y los registros.

Si la invitación caduca antes de que entre:

```zsh
aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username <email> --message-action RESEND --profile finanzas
```

Antes de invitar a alguien, cuéntale lo que dice `docs/producto.md`, "Privacidad": qué se guarda,
que el resumen mensual lo escribe una IA con cifras agregadas (nunca sus movimientos) y que puede
pedir que se borre todo.

## Borrar a alguien (o a ti)

```zsh
scripts/borrar-usuario.sh <sub>              # simula: lista lo que borraría
scripts/borrar-usuario.sh <sub> --confirmar  # pide escribir BORRAR
```

Borra sus datos, sus archivos, su suscripción a los avisos y su cuenta. Después repite la
simulación pasadas 1 h y 24 h (lo recuerda el propio script): algún evento en vuelo puede dejar un
resto. Detalle en el ADR 0027.

- Anota en tus notas privadas su `sub` y la fecha: **las copias continuas guardan sus datos 35
  días más** (ADR 0029), y de una restauración nunca se copian ítems de una persona borrada.
- **No lo ejecutes a la vez que `reconciliar-informes.sh --aplicar`:** la reconciliación podría
  reescribir informes de alguien que se está borrando. Si coinciden, repite la simulación del
  borrado al terminar.

## Qué pasa solo

| Cuándo | Qué |
|---|---|
| Cada día, 06:00 (Madrid) | Se crean los movimientos recurrentes del día. |
| Día 1, 08:00 | Cada persona recibe por email el resumen del mes anterior. |
| Al pasar un presupuesto | Email de aviso (uno por categoría y mes). |
| Siempre | Copias continuas de los datos (PITR, 35 días). |

## Si llega un email de alarma (`finanzas-alarmas`)

| Alarma | Qué significa | Qué hacer |
|---|---|---|
| `finanzas-api-trafico` | Muchas más peticiones de lo normal. | Si no es nadie de casa: `scripts/apagar-app.sh`, y mirar los logs de acceso de la API. |
| `finanzas-api-errores`, `finanzas-lambda-errores` | Errores 5xx o Lambdas que fallan. | Mirar los logs de la Lambda afectada (`aws logs tail /aws/lambda/<nombre> --since 1h --profile finanzas`). |
| `finanzas-datos-throttling` | DynamoDB frena por el techo de capacidad. | Suele ser una importación grande; si se repite, revisar el techo (ADR 0019). |
| `finanzas-publicador-fallidos` | Se ha perdido algún evento del outbox. | `scripts/reconciliar-informes.sh --aplicar` (siempre: los resúmenes no se comparan al simular) y repetir la simulación. Luego vaciar la cola. |
| `finanzas-proyector-*-fallidos` | Informes no ha podido aplicar un evento. | Igual: `scripts/reconciliar-informes.sh --aplicar`. |
| `finanzas-solicitudes-transacciones-fallidos` | No se pudo crear un movimiento pedido por recurrentes o importación. | Mirar el log de `finanzas-solicitudes-transacciones`. Lo repetido no duplica (ids deterministas). |
| `finanzas-importacion-fallidos` | Un CSV no se pudo procesar. | La persona lo ve como fallido en la web; puede volver a subirlo. |
| `finanzas-scheduler-errores` | Los recurrentes o el resumen no se han ejecutado. | Mirar el rol del Scheduler (ADR 0023: el `SourceArn` es el del grupo). |

## Coste

- Lo esperado con pocas personas: **0 $ o céntimos** al mes (capa gratuita; Bedrock cobra
  céntimos por resumen y por ticket leído).
- Presupuesto `finanzas-presupuesto-mensual` de 3 $, con avisos a 1 $, 3 $ y la previsión, y una
  acción que corta la app si se supera (ADR 0019). Además, Cost Anomaly Detection.
- **Corte de emergencia:** `scripts/apagar-app.sh` (lo deshace `scripts/encender-app.sh`).

## Recuperar datos

- **Un informe que no cuadra:** `scripts/reconciliar-informes.sh --aplicar` (muestra antes lo que cambiará y pide `[s/N]`).
- **Datos borrados por error:** restaurar `finanzas-datos` a un momento de los últimos 35 días.
  Se restaura en una **tabla nueva** (la original no se toca), y de ahí se copian los ítems que
  hagan falta:

  ```zsh
  aws dynamodb restore-table-to-point-in-time --source-table-name finanzas-datos --target-table-name finanzas-datos-restaurada --restore-date-time <instante ISO> --profile finanzas
  ```

  Reglas (ADR 0029): de ella **nunca** se copian ítems de una persona borrada (mira tus notas), y se
  borra ese mismo día (cuesta como una tabla más y no lleva las etiquetas del proyecto).

## Volver a desarrollar

```zsh
scripts/cors-desarrollo.sh activar     # permite http://localhost:5173 en la API y los buckets
cd frontend && npm run dev
scripts/cors-desarrollo.sh desactivar  # al terminar
```

Antes de desplegar: `make lint test contratos`. Despliegue: `scripts/empaquetar-lambda.sh <contexto>`
y `aws lambda update-function-code`, y `scripts/deploy-frontend.sh` para la web. Cada cambio en
AWS se anota en `docs/registro-recursos.md` y en `docs/comandos/` (ADR 0028).
