# Etapas

Cada etapa empieza con `/empezar-etapa` y termina con `/cerrar-etapa`.

### Etapa 0 — Preparación y harness
1. Homebrew: `awscli`, `node`, `python@3.13`, `jq`, `git`.
2. MFA en root. Usuario IAM de trabajo con MFA y perfil `aws login --profile finanzas` (credenciales temporales, sin claves de acceso; ADR 0004). Comprobar con `aws sts get-caller-identity --profile finanzas`.
3. **AWS Budgets** con alertas por email a $1 y $3.
4. Comprobar que los hooks tienen permiso de ejecución (`ls -l .claude/hooks`). Si no, los das tú con `! chmod +x .claude/hooks/*.sh`: el guardián no deja a Claude tocar `.claude/`. Después, comprobar que aparecen con `/hooks`.
5. Esqueleto del repositorio (CLAUDE.md, sección 5), `pyproject.toml`, `Makefile`, `.gitignore`, `docs/estado.md`. ADR 0001: arquitectura hexagonal + eventos.
6. **Cerrar el ADR 0003 (región)** antes de crear el primer recurso de la etapa 1, comprobando qué modelos de Bedrock con visión hay en cada región candidata.
7. Guíame para que yo cree el repositorio en GitHub, haga el primer commit en `main` y lo suba. A partir de la etapa 1, una rama por etapa.

**Terminado cuando:** el hook bloquea un comando `aws` sin `--profile finanzas` (también dentro de `$(...)`) y un `cat .env`, `make lint test` funciona (aunque no haya tests aún), existe el presupuesto y la región está decidida.

### Etapa 1 — Datos y versionado
1. Tablas `finanzas-datos` (con GSI1, TTL y Streams) y `finanzas-idempotencia` (con TTL).
2. `compartido/`: tipo `Dinero` (céntimos), generación de IDs, mecanismo de **upcasters** por `tipoEntidad` y `schemaVersion`.
3. Sistema de migraciones (`backend/migraciones/` + `scripts/migrar.sh`) con una migración 0001 de prueba. Ejecutarla **dos veces** para demostrar que es idempotente.
4. ADR sobre el versionado.

**Terminado cuando:** la migración se registra una sola vez aunque se ejecute dos, y hay tests de los upcasters.

### Etapa 2 — Transacciones (API, sin login aún)
1. `openapi.yaml` de transacciones.
2. Dominio `Transaccion` con validaciones (tipo, importe > 0, categoría y método de pago de su lista, etiquetas normalizadas en minúsculas sin espacios).
3. Casos de uso: `RegistrarTransaccion`, `EditarTransaccion`, `EliminarTransaccion`, `ListarTransaccionesDelMes`. Repositorio DynamoDB con **bloqueo optimista**. Si la edición cambia la fecha, el repositorio **mueve** el ítem con `TransactWriteItems` (ADR 0002, `docs/modelo-datos.md`).
4. Handler con Powertools: idempotencia, logs, trazas. Usuario temporal desde la cabecera `x-usuario-prueba` (se elimina en la etapa 3).
5. Recursos: rol IAM, función, grupo de logs, HTTP API con stage `$default` y throttling, integración, rutas y permiso de invocación.

**Terminado cuando:** el CRUD funciona con `curl`, repetir un `POST` con la misma clave no duplica, un `PUT` con `If-Match` viejo devuelve 412 y cambiar la fecha de un movimiento lo mueve sin duplicarlo (el viejo desaparece del listado de su mes).

### Etapa 3 — Cognito
1. User Pool (login con email, sin auto-registro) y App Client público con SRP.
2. Authorizer JWT en todas las rutas. Eliminar la cabecera temporal.
3. Crear dos usuarios de prueba, obtener sus tokens desde la CLI y probar: sin token, 401; con token, solo los datos propios (la usuaria B no alcanza los de A). Ninguna contraseña va a `docs/comandos/` (usa `<CONTRASEÑA_TEMPORAL>`). *El usuario del propietario pasa a la etapa 4 (decisión del 2026-12-03).*

**Terminado cuando:** las 5 rutas tienen el authorizer (`get-routes`) y, sin token, responde API Gateway con 401 en todas; con el ID token, 401 de la Lambda; `x-usuario-prueba` no da identidad ni pasa CORS; la usuaria B no alcanza los datos de A (404 al leer, editar y borrar, y fuera de su listado); y todo lo de la etapa 2 sigue funcionando con token.

### Etapa 4 — Frontend y registro en 5 segundos
0. **ADR 0005 decidido** (2026-12-06): solo transacciones escribe `TX#`. El toque en una plantilla lo compone el frontend con `POST /v1/transacciones` y `origen = PLANTILLA`.
1. React + Vite + TypeScript. Cliente de API generado o tipado a partir de `openapi.yaml`. El cliente genera `Idempotency-Key` y los IDs, y gestiona `ETag`/`If-Match`.
2. Contexto **plantillas** completo (dominio, API y Lambda), sin ruta de registro.
3. Pantalla principal: botones de plantillas (un toque = movimiento registrado), formulario rápido con valores por defecto, lista del mes con filtros por etiqueta y método de pago.
4. S3 privado + CloudFront con OAC, `scripts/deploy-frontend.sh`, CORS. *(Sin "errores 403/404 → `/index.html`": la web no tiene rutas, ADR 0014, decisión 6.)*
5. ESLint configurado en `frontend/` (el hook de calidad lo usa en cuanto existe).
6. **Mi usuario** (movido desde la etapa 3): `aws cognito-idp admin-create-user --user-pool-id eu-south-2_EVKzVxutg --username <EMAIL> --user-attributes Name=email,Value=<EMAIL> Name=email_verified,Value=true --desired-delivery-mediums EMAIL --profile finanzas` (invitación en español con la contraseña temporal; el email no se escribe en `docs/`) y la contraseña definitiva elegida en el propio login de la web (reto `NEW_PASSWORD_REQUIRED`, que Amplify atiende). Login con el cliente `finanzas-web` (SRP), reto TOTP para quien active el MFA y pantalla para activarlo (`setUpTOTP`). ADR 0011.

**Terminado cuando:** entro con mi usuario desde la web, registro un gasto desde una plantilla en un toque y un doble toque rápido no lo duplica.

### Etapa 5 — Eventos y resumen mensual
1. Contratos de los eventos y tests de contrato.
2. Bus `finanzas-eventos` y Lambda `publicador-eventos` (mapeo de eventos de Streams, con reintentos limitados, `bisect` en errores y cola de mensajes fallidos en SQS).
3. **Criterios de filtro** en el mapeo de Streams: solo pasan los registros cuyo `tipoEntidad` (en `NewImage` **o** en `OldImage`, porque en un `REMOVE` no hay `NewImage`) sea de transacción o de resumen. Son dos filtros en la lista, que AWS combina con OR.
4. `proyector-resumen`: ante cualquier evento de transacción, **recalcula** el `SUMMARY` del mes afectado. Un cambio de fecha llega como `TransaccionEliminada` + `TransaccionRegistrada` (ADR 0002), así que se recalculan los dos meses. Deduplicación por `idEvento`.
5. `proyector-etiquetas`.
6. Contexto **informes**: `/resumen` (tasa de ahorro, fijos/variables, por categoría y método de pago) y `/evolucion`. Pantallas en la web.

**Terminado cuando:** registrar, editar y borrar un movimiento actualiza el resumen; mover un movimiento a otro mes actualiza los dos resúmenes; reenviar a mano el mismo evento no cambia el resultado, y escribir un ítem `TAG#` no invoca al publicador (se ve en sus métricas).

### Etapa 6 — Proyección, comparativa e importación
1. Funciones puras de proyección, "cuánto puedo gastar hoy" y comparativa, con tests de casos límite (primer día del mes, último día, mes sin ingresos, sin historia).
2. Rutas `/proyeccion` y `/comparativa`, y sus pantallas.
3. Contexto **importacion**: bucket con ciclo de vida de 7 días, presigned URL, `procesador-importacion` con ID por hash de fila (las transacciones se piden con `TransaccionSolicitada`, ADR 0005, y aquí nace la Lambda `finanzas-solicitudes-transacciones` si llega antes que recurrentes), informe de filas importadas, duplicadas y **posibles duplicadas** con movimientos manuales (misma fecha e importe; se avisa, no se bloquea).

**Terminado cuando:** importar el mismo CSV dos veces da 0 filas nuevas la segunda vez, y una fila que coincide con un gasto manual aparece como posible duplicada.

### Etapa 7 — Presupuestos y recurrentes
1. Contexto **presupuestos**: API y `alertas-presupuesto` (consume `ResumenMensualRecalculado`, un aviso por categoría y mes).
2. Contexto **recurrentes**: API y `ejecutor-recurrentes` con EventBridge Scheduler diario. ID determinista por mes: marca condicional `ultimoMesGenerado` en `REC#`, de la que sale `TransaccionSolicitada` (ADR 0005, `docs/modelo-datos.md`). Ampliar el filtro del mapeo de Streams a `REC#`.
3. **Meses cortos**: el último día del mes, el ejecutor procesa también los recurrentes con `diaDelMes` mayor que ese día (consulta `REC#DIA#<dd>` para cada `dd` de hoy a 31). Tests de dominio para febrero (28 y 29) y meses de 30 días.
4. SNS `finanzas-avisos` con suscripción por email.

**Terminado cuando:** invocar el ejecutor dos veces el mismo día crea el recurrente una sola vez; cambiar `diaDelMes` después de generado el mes no lo duplica; un recurrente con día 31 se crea el 30 de noviembre, y superar un presupuesto envía un único email.

### Etapa 8 — Tickets con IA
1. Comprobar que el modelo está disponible en la región y que el plan gratuito permite usarlo (`aws bedrock list-foundation-models` y una invocación de prueba). Puerto `ExtractorDeTickets` y adaptador Bedrock: el dominio no sabe qué IA hay detrás.
2. Bucket con ciclo de vida de 30 días y CORS. Compresión de imagen en el navegador.
3. `tickets-api` (cupo diario con el ítem `RECEIPTQUOTA#`) y `procesador-tickets` (salida JSON validada contra un esquema, transición condicional de estado, concurrencia 2). A Bedrock solo llega la imagen (`docs/producto.md`, "Privacidad").
4. Pantalla de revisión y confirmación.
5. **Privacidad** (ADR 0003): actualizar "Privacidad" en `docs/producto.md` y el texto de consentimiento. La foto de un ticket es un dato personal (puede llevar nombre, NIF o dígitos de tarjeta) y se procesa en alguna región de la UE del perfil `eu.`, no necesariamente en España. Comprobar que el registro de invocaciones de Bedrock está **desactivado** (`aws bedrock get-model-invocation-logging-configuration --profile finanzas`).

### Etapa 9 — Resumen mensual con IA y borrado de datos
1. Puerto `RedactorDeResumen` y adaptador Bedrock. El prompt recibe **solo números agregados** de los `SUMMARY`, nunca transacciones individuales.
2. `generador-resumen-ia` programado el día 1. Marca `RESUMENIA#YYYY-MM` condicional **antes** de enviar.
3. Envío por SNS.
4. `scripts/borrar-usuario.sh <sub>`: con `--simular` por defecto, lista lo que borraría (ítems `PK = USER#<sub>`, objetos del usuario en los buckets de tickets e importaciones y el usuario de Cognito). Solo borra con `--confirmar`.

**Terminado cuando:** ejecutar el generador dos veces el mismo mes envía un solo email, y `borrar-usuario.sh` sobre un usuario de prueba no deja nada suyo.

### Etapa 10: Terraform por importación (ADR 0038)
Retomada el 23/12/2026 (la había descartado el ADR 0028). Se importa lo que ya existe, sin recrear nada: la cuenta tiene datos reales.

- **10.0 Base:** ADR 0038; bucket del estado `finanzas-terraform-estado-<sufijo>` (CLI); `versions.tf`, `providers.tf`, `backend.tf` con `use_lockfile`; `make terraform` (`fmt -check` y `validate`).
- **10.1 Datos:** DynamoDB, S3, SQS y SNS, con `prevent_destroy` donde hay datos.
- **10.2 Lambdas e IAM:** módulo `lambda` (función, rol, política, logs, alarma), permisos, invocación asíncrona y mapeos.
- **10.3 Entrada:** API Gateway (rutas, integraciones, autorizador, stage) y Cognito.
- **10.4 Eventos:** bus, reglas, destinos, Scheduler y notificaciones de S3.
- **10.5 Web y coste:** CloudFront, Budgets y el rol OIDC de GitHub.
- **10.6 Etiquetas:** `GestionadoPor=terraform` en un único `apply` de solo etiquetas; CLAUDE.md, README y arquitectura.
- **10.7 Réplica:** `apply` en otra región, prueba de extremo a extremo y `destroy`.

Flujo de cada sub-bloque de importación: bloques `import` → `terraform plan -generate-config-out=generado.tf` → refactorizar → plan con "N to import, 0 to add, 0 to change, 0 to destroy" → `apply` (solo escribe el estado).

**Terminado cuando:** `terraform plan -detailed-exitcode` da 0 en toda la cuenta, las etiquetas dicen `GestionadoPor=terraform` sin más cambios, la app sigue funcionando y la réplica supera la prueba de extremo a extremo y se destruye sin dejar restos.
