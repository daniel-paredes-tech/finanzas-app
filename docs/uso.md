# Guía de uso y operación

Cómo usar y mantener la app ya en marcha. La infraestructura está en Terraform (`infra/terraform/`, ADR 0038); el día a día se hace con los scripts, la AWS CLI y el perfil `finanzas`
(`aws login --profile finanzas` si la sesión ha caducado). Ningún comando de esta guía lleva
emails ni datos de nadie escritos: se pasan como argumento.

- **Web:** https://d2p2v3xreq3qqe.cloudfront.net (en el móvil, "Añadir a pantalla de inicio").
- **Región:** `eu-south-2` (España).

## La interfaz v2 (dirección B · Hucha, ADR 0034)

Qué cambia en el uso diario desde la `v2.0.0` (las rutas de la API y los datos no cambian):

- **Navegación:** una barra flotante abajo con Inicio, Resumen, Tickets y **Más**. "Más" abre una hoja con Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir. Se cierra con Escape, con el fondo oscurecido o al elegir un destino; el foco vuelve a "Más". En el móvil, la barra se esconde mientras escribes con el teclado.
- **Registrar un movimiento:** importe grande, interruptor Gasto/Ingreso y **chips** de categoría (las 4 más usadas del mes más "Otras…") y de método de pago. Fecha, fijo o variable, etiquetas y nota están en un desplegable (`<details>`) que se abre solo si vienes de un ticket, cambias la fecha o hay un error dentro; puedes cerrarlo. El día 1, sin movimientos del mes, los chips son las primeras categorías del catálogo.
- **Inicio:** las plantillas son baldosas y la lista del mes va agrupada por día ("Hoy, 17/12", "Ayer, 16/12", luego `dd/mm`). Tras registrar, el aviso con "Deshacer" aparece como una píldora. Cada movimiento tiene **Editar** (abre el formulario en su sitio; si cambias la fecha a otro mes, sale de la lista) y **Borrar**. Si se cambió en otro dispositivo mientras editabas, la app lo avisa y recarga la lista en vez de pisar el cambio. La lista se filtra por **categoría** (de gasto o de ingreso) y por método de pago; se aplica al elegir.
- **Resumen:** la tasa de ahorro se ve en un anillo con su cifra en texto (sin ingresos pone "Sin ingresos este mes"). Pulsa una categoría de gasto o de ingreso para ver sus movimientos del mes, con su fecha; púlsala otra vez para cerrarlos.
- **El tema tiñe toda la app:** el verde, rosa o azul que eliges en **Mi cuenta** cambia fondos, tarjetas, botones y gráficos, no solo el acento, en claro y en oscuro. Se guarda en el dispositivo, con la misma clave que en la v1: al volver atrás a `v1.0.0` se conserva lo elegido.
- **Accesibilidad:** respeta "Aumentar contraste" y el alto contraste de Windows, y "Reducir movimiento".

## Invitar a alguien

### Lo normal: el enlace y el código (ADR 0030)

Pásale **el enlace de la web y el código de invitación**, el mismo para todas las personas. Ella
pulsa "¿No tienes cuenta? Crear una con tu código de invitación", lee la nota de privacidad,
escribe su email, una contraseña y el código, y confirma su email con el código de 6 cifras que
le llega. Después le llega el email de AWS para confirmar los avisos ("Confirm subscription").

- **Tope:** como mucho **8 cuentas** en total (también las sin confirmar). Para cambiarlo, la
  variable `MAX_PERSONAS` de `finanzas-pre-registro` (ver `docs/comandos/mantenimiento-03.sh`,
  paso 11: `update-function-configuration` sustituye todas las variables).
- **Cambiar el código** (si se ha filtrado, o cuando quieras): `scripts/codigo-invitacion.sh`.
  Lo muestra una sola vez; el anterior deja de valer en un minuto como mucho.
- **Cuentas que nunca se confirmaron** (ocupan plaza y no caducan solas; mira de vez en cuando): búscalas y bórralas con
  `borrar-usuario.sh` (su `sub`):

  ```zsh
  aws cognito-idp list-users --user-pool-id eu-south-2_EVKzVxutg --filter 'cognito:user_status = "UNCONFIRMED"' --profile finanzas --query 'Users[].Attributes[?Name==`sub`].Value' --output text
  ```

- Si a alguien no le llegan los avisos, mira si su suscripción sigue pendiente; si la Lambda no
  pudo crearla (salta `finanzas-lambda-errores`), `scripts/invitar-persona.sh` con su email la
  crea sin tocar su cuenta.

### Alternativa: invitarla tú

```zsh
scripts/invitar-persona.sh
```

Pregunta el email (así no queda en el historial de la terminal) y pide confirmarlo: con una
errata, un desconocido recibiría una cuenta. Si se corta a medias, se vuelve a ejecutar: si la
cuenta ya existe, solo crea la suscripción.

1. Cognito le envía un email con una **contraseña temporal** (caduca en 3 días). Al entrar por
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

## Exportar e importar tus datos (ADR 0036)

**Aviso a las personas usuarias:** antes de 03/2027 cada persona debe descargar su archivo, porque la app se moverá a otra cuenta de AWS y los datos no se trasladan solos.

- **Exportar:** "Mi cuenta" > "Tus datos" > exportar. Cuando esté listo, descarga `mis-datos-finanzas.zip` (con `datos.json` y `transacciones.csv`). El enlace dura 15 minutos (puedes pedir otro) y el archivo se borra a las 24 horas. Cupo: 3 exportaciones al día. La exportación siempre sale completa.
- **Importar:** en el mismo sitio, elige el archivo y revisa el resumen. Al confirmar se cargan los datos. Si ya hay datos, se fusionan y gana lo que ya existía. Cupo: 3 importaciones al día.
- **Avisos de elementos no importados:** la importación carga lo válido y avisa del resto con su motivo: no cumplen las reglas de la app, estaban repetidos en el archivo (se queda el primero), tenían meses posteriores a la exportación (marcas de recurrentes o presupuestos, o movimientos de recurrentes de un mes que aún no había llegado), o superan el máximo que admite la app. Si un tipo de datos no se pudo leer, sale una alerta: vuelve a importar el mismo archivo, no se duplica nada. Solo se rechaza el archivo entero si está roto o tiene más de 5.000 movimientos.
- **Límite:** 5.000 movimientos por archivo. La web avisa al exportar si se supera; un archivo con más se rechaza al importar.

**Operación:**
- No borres a nadie (`borrar-usuario.sh`) mientras esté importando: el script no espera a que se vacíe la cola de solicitudes.
- `scripts/apagar-app.sh` no desactiva las notificaciones del bucket de portabilidad: es un paso manual (y volver a activarlas al encender).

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

## Comprobar que lo desplegado es lo del repositorio (deriva)

Las Lambdas se despliegan a mano, así que conviene comprobar que lo que hay en AWS es lo que hay en `main`.

```zsh
scripts/comprobar-deriva.sh
```

Es de solo lectura: empaqueta los 9 zips, calcula su SHA-256 en base64 y lo compara con el `CodeSha256` de las 22 Lambdas. Dice "22 de 22" y sale con 0 si coinciden; si una difiere, escribe `DERIVA` con su nombre y sale con 1. Si da deriva, redespliega esa Lambda (`scripts/empaquetar-lambda.sh <contexto>` y `aws lambda update-function-code`, ver "Volver a desarrollar") y vuelve a lanzarlo. Conviene ejecutarlo antes y después de cada despliegue y al cerrar un bloque. Solo mira el **código**. La deriva de la configuración (IAM, colas, reglas, API, CloudFront...) la da Terraform:

```zsh
terraform -chdir=infra/terraform plan -detailed-exitcode   # 0: todo coincide; 2: hay deriva (el plan dice qué)
```

## Si Access Analyzer muestra un hallazgo

El analizador `finanzas-acceso-externo` (ADR 0035; gratis) avisa de recursos compartidos con algo fuera de la cuenta. Tiene una regla de archivo, `github-oidc-esperado`, que archiva los hallazgos **esperados** de los dos roles de GitHub (OIDC, ADR 0032). Por eso **cualquier hallazgo `ACTIVE` es nuevo**:

```zsh
aws accessanalyzer list-analyzers --profile finanzas --query "analyzers[].arn" --output text
aws accessanalyzer list-findings-v2 --analyzer-arn "<ARN_DEL_ANALIZADOR>" --filter '{"status":{"eq":["ACTIVE"]}}' --profile finanzas --query "findings[].[resourceType,resource]" --output text
```

- Si no sale nada, no hay nada abierto.
- Si sale algo, mira qué recurso es y quién tiene acceso. Si no lo esperabas, **quita el acceso** (política del bucket, confianza del rol...) y repite la consulta. Si es un acceso que sí querías, documéntalo (ADR) y archívalo a mano.
- La regla filtra solo por tipo y nombre de rol (`role/finanzas-github-`): si algún día se ampliara la confianza de esos dos roles, el hallazgo también quedaría archivado. Por eso la deriva de IAM sigue comprobándose a mano (ver "Pendiente" en `docs/estado.md`).

## Pruebas de extremo a extremo (E2E) contra la API real

Los scripts `scripts/probar-api-transacciones.sh`, `probar-presupuestos.sh`, `probar-recurrentes.sh` y `probar-cupo.sh` necesitan **dos cuentas de prueba**. Desde el mantenimiento 02 no existen (se borraron), así que hay que recrearlas para la ocasión y borrarlas al terminar:

1. Crear las dos cuentas sin email (`aws cognito-idp admin-create-user ... --message-action SUPPRESS`, con direcciones `@example.com`; el ejemplo está en `docs/comandos/mejora-04.sh`, paso 6). La contraseña la pone cada script, aleatoria y en una variable: no la apuntes en ningún archivo.
2. Exportar `AWS_PROFILE`, `API_URL`, `COGNITO_USER_POOL_ID` y `COGNITO_CLIENTE_PRUEBAS_ID` y lanzar los scripts. Contra otro entorno (otra región o una cuenta nueva), también `AWS_REGION` y `WEB_ORIGEN=https://<dominio de su web>`: sin él, la prueba de CORS espera el dominio de la web de producción.
3. **Borrar las cuentas**, y sus datos, con `scripts/borrar-usuario.sh <sub>` (simula) y `scripts/borrar-usuario.sh <sub> --confirmar` (**pide escribir BORRAR**; lo ejecutas tú). Repite la simulación pasado un rato (ver "Borrar a alguien").

Los scripts limpian lo que crean, pero los eventos llegan después: por eso se borra la cuenta entera.

## CI y staging (ADR 0032 y 0033)

- **El CI** (`ci.yml`) corre en cada push a una rama y en cada PR hacia `main`: `make lint test contratos` y las pruebas del frontend. Un test roto da el CI en rojo y no se fusiona.
- **Staging:** cada fusión en `main` despliega la web en https://ds81h50kdlr13.cloudfront.net (`cd-staging.yml`).
  - Usa **la API, Cognito y los datos de producción**: no guardes nada de prueba ahí.
  - **Cómo distinguirlo de producción (ADR 0033, enmienda):** arriba lleva el distintivo ámbar **"Staging · datos reales"** y la pestaña del navegador se titula **"[staging] finanzas-app"**. Producción no tiene ninguno de los dos. Si ves el distintivo, estás en staging.
  - El distintivo sale de `VITE_ENTORNO=staging`: lo pone `cd-staging.yml` (valor fijo en el workflow, no una variable de GitHub) y lo marca solo en `index.html` (`data-entorno="staging"`). El resto de la web es idéntica en los dos entornos (mismo JS y CSS).
- Las Lambdas se siguen desplegando a mano.

## Qué hace `deploy-frontend.sh` con `VITE_ENTORNO`

El script decide solo, según el destino, y no hay que pasarle nada:

- Con un bucket `finanzas-web-staging-*` construye con `VITE_ENTORNO=staging`. Con cualquier otro destino (producción, también si no pasas `WEB_BUCKET`) **quita la variable**, aunque la tengas puesta en la terminal.
- **Guarda:** nunca sube a producción un `index.html` marcado con `data-entorno="staging"` (con o sin comillas, en mayúsculas o minúsculas). Sale con código 2 y un mensaje. Lo comprueba antes de llamar a AWS si usas `WEB_DIST`, y tras construir y antes de subir si construye. **Falla cerrada:** si no puede leer `index.html`, tampoco sube.
- Si ves ese error al desplegar en producción, no lo esquives: revisa que el destino sea el de producción y vuelve a construir.

## Publicar una versión

La web de producción se despliega con una etiqueta `vX.Y.Z` sobre `main` (`cd-produccion.yml`). La primera es `v1.0.0`; después, `v2.0.0` (interfaz nueva), y la última, `v2.3.1` (27/12/2026). Comprueba después que producción sirve los mismos assets que staging y que su `index.html` no lleva `data-entorno`.

1. Comprueba que no hay etiquetas `v*` inesperadas: `git ls-remote --tags origin`.
2. Asegúrate de que el commit está en `main` y el CI en verde.
3. Crea y sube la etiqueta (lo haces tú).
4. En GitHub → Actions → `cd-produccion`, comprueba que termina en verde.

El workflow solo acepta etiquetas con formato `vN.N.N` sobre un commit de `main`. Una etiqueta sobre un commit sin `cd-produccion.yml` no dispara nada.

## Volver atrás

1. GitHub → Actions → `cd-produccion` → **Run workflow** → **Use workflow from** → la etiqueta anterior. Reconstruye y sube esa versión con su propio script y workflow.
2. **Plan B sin GitHub:** cambia a la etiqueta en tu copia y pide que se ejecute, con `finanzas-admin`:

   ```zsh
   WEB_BUCKET=finanzas-web-79d2d087 WEB_DISTRIBUCION=E11JG4XWC1ZG0Q scripts/deploy-frontend.sh
   ```

Volver atrás la web es seguro mientras la API `/v1` siga siendo compatible con la versión anterior. La `v2.0.0` solo cambia la interfaz, así que `v1.0.0` sigue valiendo. El build es determinista: tras volver a `v1.0.0`, producción debe servir otra vez `index-TmK6WfrG.js`. Ensayado el 17/12/2026 (`v2.0.0` → `v1.0.0` → `v2.0.0`, con *Run workflow* de `cd-produccion`; ver `docs/estado.md`): producción volvió a servir `index-TmK6WfrG.js` y después `index-D0brO-o9.js`. Nota: el asset de la otra versión puede seguir respondiendo un tiempo por la caché `immutable` de CloudFront. No importa, porque el `index.html` servido (`no-cache`) ya no lo pide.

## Volver a desarrollar

```zsh
scripts/cors-desarrollo.sh activar     # permite http://localhost:5173 en la API y los buckets
cd frontend && npm run dev
scripts/cors-desarrollo.sh desactivar  # al terminar
```

Antes de desplegar: `make lint test contratos`. Despliegue: `scripts/empaquetar-lambda.sh <contexto>`
y `aws lambda update-function-code`, y `scripts/deploy-frontend.sh` para la web. Cada cambio de
infraestructura se hace en `infra/terraform/` (plan revisado y `apply`, ADR 0038) y sus comandos se anotan en `docs/comandos/`.
