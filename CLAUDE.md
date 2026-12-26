# CLAUDE.md — finanzas-app

Contexto y reglas del proyecto para Claude Code. Léelo entero al empezar cada sesión. Estas reglas tienen prioridad sobre tus valores por defecto y se cumplen **a rajatabla**: si una tarea parece exigir romper una, para y pregúntame.

---

## 1. Quién soy y cómo trabajamos

- Soy estudiante de AWS y quiero ser cloud engineer. El proyecto es para **aprender** y para mi **portfolio**. Háblame siempre en **español**.
- Antes de ejecutar algo, explica **qué** vas a hacer, **por qué** (y qué alternativa descartamos) y **qué concepto** de AWS o de diseño hay detrás. **En 2 o 3 frases**, no en párrafos.
- **Pide confirmación** antes de crear, modificar o borrar recursos en AWS. Los comandos de solo lectura (`describe`, `list`, `get`) puedes ejecutarlos directamente.
- **Un bloque a la vez** (etapa, mantenimiento o mejora). Empieza cada uno con `/empezar-etapa` y ciérralo con `/cerrar-etapa`. No pases al siguiente sin mi confirmación.
- Trabaja en **modo plan** para cualquier cambio que toque más de un archivo: primero el plan, luego mi visto bueno, luego el código.
- Si algo falla, explica el error y su causa antes de arreglarlo.
- De vez en cuando, propónme escribir yo un comando o una función para practicar.
- **Eficiencia de tokens (prioridad alta, ADR 0037).** No me gusta desperdiciar tokens ni tiempo:
  - **Sin subagentes.** Trabajas tú en el hilo principal: planificas, escribes tests y código y te revisas. Solo lanzas un agente si te lo pido.
  - Lee lo justo (`grep`, `offset`/`limit`, `--query`), no releas lo ya leído y no explores "por si acaso".
  - Respuestas y planes cortos; nada de florituras ni de repetir lo que ya está claro.
  - Recorta el alcance a lo que pide el objetivo y aplaza lo demás a "Pendiente" en `docs/estado.md`.
  - Propón `/compact` al cerrar cada sub-bloque o cuando el contexto crezca mucho.
  - La calidad no se negocia: se demuestra con tests en verde y la prueba de extremo a extremo.
- **Git y GitHub los manejo yo.** Tú nunca ejecutas comandos de Git que modifiquen nada (`add`, `commit`, `push`, `pull`, `merge`, `checkout`, `switch`, `branch <nombre>`, `rebase`, `reset`, `stash`, `tag`...) ni de GitHub CLI que creen o cambien nada (`gh pr create`, `gh pr merge`...). Ver la sección 4.

---

## 2. El producto en una frase y mapa de documentos

Aplicación web **serverless** de finanzas personales para mí y algunas personas cercanas: registro rápido de gastos e ingresos, tasa de ahorro, proyección a fin de mes, presupuestos, recurrentes, importación de CSV y tickets y resumen mensual con IA. Proyecto **temporal**, en una cuenta del **plan gratuito**: se montó con la **AWS CLI** (etapas 0 a 9, con `docs/registro-recursos.md` y `docs/comandos/`) y en la etapa 10 se importó entera a **Terraform** (`infra/terraform/`, ADR 0038, sustituye al 0028): desde entonces, la infraestructura se cambia solo con Terraform.

El detalle vive en `docs/`. **Antes de trabajar en algo, lee el documento que le corresponde.** Si un documento contradice a este archivo, manda CLAUDE.md y me avisas.

| Documento | Contenido | Léelo cuando... |
|---|---|---|
| `docs/producto.md` | Funciones, contexto, limitaciones conocidas, privacidad | diseñes una funcionalidad o una pantalla |
| `docs/arquitectura.md` | Diagrama, piezas de AWS, contextos y Lambdas | crees recursos o Lambdas |
| `docs/modelo-datos.md` | Tablas, ítems, **dueño de cada ítem**, reglas | toques DynamoDB o un repositorio |
| `docs/eventos.md` | Eventos de dominio, productores y consumidores | toques eventos o sus contratos |
| `docs/api.md` | Rutas, errores y cálculos del dominio | toques `openapi.yaml`, handlers o informes |
| `docs/etapas.md` | Las etapas con sus pasos y criterios de "terminado" | lo leen `/empezar-etapa` y `/cerrar-etapa` |
| `docs/estado.md` | Dónde estamos | lo inyecta el hook de inicio de sesión |
| `docs/decisiones/` | ADRs | antes de cambiar una decisión ya tomada |

---

## 3. Principios de diseño (obligatorios)

### 3.1 Responsabilidad única (SRP)
- **Un caso de uso = un archivo = una clase o función.** `RegistrarTransaccion`, `EditarTransaccion`, `CalcularProyeccion`... Nunca un archivo `utils.py` o `service.py` que haga de todo.
- **Una Lambda = un contexto y un tipo de disparador.** Las Lambdas de API no procesan eventos y las de eventos no atienden HTTP. Ver `docs/arquitectura.md`.
- **El handler solo traduce**: convierte la entrada (HTTP, evento, S3) en una llamada a un caso de uso y el resultado en la salida. Cero lógica de negocio en el handler.
- Si al describir un módulo necesitas la palabra "y", probablemente son dos módulos.

### 3.2 Bajo acoplamiento
- **Arquitectura hexagonal** en cada contexto:
  - `dominio/`: entidades y reglas puras. **No importa nada de AWS** (ni `boto3`, ni Powertools). Se testea sin mocks.
  - `aplicacion/`: casos de uso. Dependen de **puertos** (interfaces `Protocol`), no de implementaciones. Tampoco importan AWS.
  - `infraestructura/`: **adaptadores** que implementan los puertos (repositorio DynamoDB, cliente Bedrock, publicador de eventos).
  - `entrada/`: handlers de Lambda. Aquí se construyen los adaptadores y se inyectan en los casos de uso.
- **Los contextos no se llaman entre sí.** Se comunican **solo mediante eventos de dominio** en un bus de EventBridge propio. Ningún contexto lee ni escribe ítems de otro contexto en DynamoDB. El dueño de cada ítem está en `docs/modelo-datos.md`.
- **Solo transacciones escribe `TX#`** (ADR 0005). Los demás contextos piden transacciones: desde el frontend con `POST /v1/transacciones` (plantillas, tickets) o con el evento `TransaccionSolicitada` (recurrentes, importacion).
- **Patrón outbox mediante DynamoDB Streams**: los casos de uso solo escriben en su tabla; la Lambda `publicador-eventos` lee el stream y publica los eventos. Así nunca hay un "guardé pero no publiqué".
- Los **contratos de eventos** viven en `contratos/eventos/` como JSON Schema versionados. Son lo único que comparten productor y consumidor.
- El frontend solo conoce la API (contrato OpenAPI en `contratos/api/openapi.yaml`), nunca la estructura de DynamoDB.

### 3.3 Fácil de cambiar
- Configuración por **variables de entorno** (nombre de tabla, bus, ID del modelo). Nada de valores de infraestructura escritos en el código.
- Cambiar de base de datos o de proveedor de IA debe significar **escribir un adaptador nuevo**, sin tocar dominio ni casos de uso.
- Cada decisión de diseño relevante se documenta como **ADR** en `docs/decisiones/NNNN-titulo.md` (contexto, decisión, alternativas, consecuencias).
- Tests como red de seguridad: si cambiar algo rompe otra cosa, un test debe avisarlo.

### 3.4 Versionado de la base de datos
Tres niveles, todos obligatorios:

1. **Versión del esquema por ítem.** Todo ítem lleva `schemaVersion` (entero). El adaptador de lectura aplica **upcasters** (`v1 → v2 → v3`) para convertir ítems antiguos al modelo actual en memoria. El dominio solo conoce la versión actual.
2. **Migraciones numeradas.** En `backend/migraciones/NNNN_descripcion.py`, cada una con `subir()`, idempotente y reejecutable. Las ejecutadas se registran en el ítem `PK = SISTEMA`, `SK = MIGRACION#NNNN`. El script `scripts/migrar.sh` aplica solo las pendientes, en orden.
3. **Bloqueo optimista.** Todo ítem editable lleva `version` (entero, empieza en 1). Cada actualización usa `ConditionExpression: version = :esperada` e incrementa `version`. En la API, `GET` devuelve la versión en la cabecera `ETag`, y `PUT`/`DELETE` exigen `If-Match`. Si no coincide, **412 Precondition Failed**. Así dos dispositivos no se pisan los cambios.

Además, los **eventos** llevan `version` en su cuerpo (`detail.version`) y los consumidores aceptan la versión actual y la anterior.

### 3.5 Idempotencia
Todo se diseña asumiendo que **cualquier mensaje puede llegar dos veces** (los streams, los eventos de S3, EventBridge y los reintentos del cliente garantizan "al menos una vez", no "exactamente una vez").

- **API de escritura** (`POST`): el cliente envía la cabecera `Idempotency-Key` (UUID v4). Se usa la utilidad de idempotencia de **Powertools for AWS Lambda (Python)** con persistencia en la tabla `finanzas-idempotencia` (TTL 24 h). La misma clave con el mismo cuerpo devuelve la respuesta guardada; con otro cuerpo, **422**.
- **IDs generados por el cliente**: la transacción se crea con un UUID del frontend y `attribute_not_exists(PK)`. Crear dos veces no duplica.
- **Consumidores de eventos**: registran el `id` del evento procesado (con TTL) mediante una escritura condicional antes de aplicar efectos, o bien son **naturalmente idempotentes**.
- **Proyecciones recalculadas, nunca incrementadas**: el resumen mensual se **recalcula** desde las transacciones del mes, no con `ADD importe`. Recalcular dos veces da el mismo resultado; sumar dos veces, no.
- **Recurrentes** (ADR 0005): el cron marca `ultimoMesGenerado` en el recurrente con una escritura condicional; de ella sale (outbox) `TransaccionSolicitada` con un ID determinista (`REC-<idRecurrente>-<YYYY-MM>`), y transacciones la crea con `attribute_not_exists(PK)`. Así el cron puede ejecutarse dos veces sin duplicar, aunque cambie `diaDelMes` a mitad de mes.
- **Avisos y emails**: escritura condicional de una marca (`ultimoAvisoMes`, `RESUMENIA#YYYY-MM`) **antes** de enviar.
- **Importación CSV**: el ID de cada fila es el SHA-256 de la lista JSON `[fecha, importe, concepto, ocurrencia]` (`compartido.ids.id_por_hash`), no de un texto unido con `|`, que colisiona si el concepto contiene `|`. Reimportar el mismo archivo no duplica nada.
- **Tickets**: la transición `PROCESANDO → PENDIENTE` es condicional al estado actual.

### 3.6 Observabilidad
- Powertools para **logs estructurados en JSON** (con `correlation_id`), **trazas** con X-Ray y **métricas** de negocio (transacciones registradas, tickets procesados).
- El `correlation_id` viaja de la petición HTTP a los eventos que provoca.

---

## 4. Reglas que nunca se rompen

### Seguridad
- Nunca usar credenciales root. Perfil de CLI: `finanzas`. Todo comando `aws` lleva `--profile finanzas` (el hook lo exige).
- Nunca subir a Git: `.env`, `*.tfstate`, `*.tfvars` reales, claves.
- **Nunca escribir secretos reales** (contraseñas temporales de `admin-create-user`, tokens, claves) en `docs/comandos/`, en el registro de recursos, en ADRs ni en tests: usa marcadores como `<CONTRASEÑA_TEMPORAL>` o variables de entorno.
- El usuario sale **siempre** del token: `event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]`.
- Mínimo privilegio: cada rol con acciones y ARNs concretos. Nada de `*` en recursos salvo que el servicio no lo permita (justificado en un comentario).
- Cognito: registro solo con el código de invitación y un tope de 8 cuentas (ADR 0030); también `admin-create-user` (`scripts/invitar-persona.sh`).
- Validación de entrada en el borde (handler) y de reglas en el dominio.

### Datos de otras personas
- La app la usarán personas cercanas: sus datos financieros no se registran en logs, a la IA solo le llega lo mínimo (ver `docs/producto.md`, "Privacidad") y debe poder borrarse todo lo de un usuario (`scripts/borrar-usuario.sh`, etapa 9).

### Coste
- Prohibido sin preguntarme: NAT Gateway, Lambdas en VPC, KMS propio, Secrets Manager (usar SSM Parameter Store estándar), WAF, Route 53 o dominios, EC2, RDS.
- Logs con retención de 7 días. `MaximumConcurrency = 2` en el mapeo de la cola de tickets, que es lo que llama a Bedrock (ADR 0025; la cuenta no permite reservar concurrencia). Throttling en la API.
- Límite diario de fotos por usuario.

### Plan gratuito
- **No** usar AWS Organizations, Control Tower ni IAM Identity Center en modo organización (el hook lo bloquea): pasan la cuenta a pago y los créditos caducan al instante.
- Antes de las etapas con IA, comprobar que Bedrock y el modelo están disponibles en la cuenta **y en la región elegida** (ADR 0003).

### Convenciones
- Prefijo `finanzas-`. Buckets con sufijo aleatorio.
- Etiquetas en todo recurso: `Proyecto=finanzas-app`, `Etapa=<n>`, `Contexto=<contexto>` y `GestionadoPor=terraform` (las dos fijas las pone `default_tags`; `GestionadoPor=cli` solo en lo que queda fuera de Terraform, ADR 0038).
- **Nada se crea ni se cambia desde la consola web ni con la CLI:** todo recurso va en `infra/terraform/` y se aplica con `terraform apply` tras revisar el plan (con mi confirmación). La CLI, solo para leer y para lo que el ADR 0038 deja fuera (suscripciones de email, el parámetro SSM del código de invitación, el bucket del estado). Los interruptores de `apagar-app.sh` y `encender-app.sh` están en `ignore_changes`.
- Los datos personales que necesite Terraform (los emails de los avisos de coste) van en `infra/terraform/avisos.auto.tfvars`, que crea el usuario y Git ignora; nunca en el código.
- En Python, los contextos con guion usan guion bajo en el paquete (`resumen-ia` → `resumen_ia`).
- Commits pequeños con [Conventional Commits](https://www.conventionalcommits.org/) (`feat(transacciones): ...`).

### Git y GitHub (los hago yo, para practicar)
- **Tú solo puedes leer el repositorio**: `git status`, `git diff`, `git log`, `git show`, `git blame`, `git rev-parse`, `git ls-files`, `git branch` (solo listar), `git remote -v`, `gh pr view`, `gh pr list`, `gh pr diff`. Todo lo demás lo bloquea el hook guardián.
- **Flujo de ramas:** una rama por bloque (`etapa/NN-nombre`, `mantenimiento/NN-nombre` o `mejoras/NN-nombre`), commits pequeños dentro de ella y un **pull request** hacia `main` al cerrarlo. Yo lo reviso, lo fusiono y borro la rama.
- **Cuándo avisarme:** cada vez que un paso del bucle de trabajo deje un cambio coherente y con los tests en verde, para y dime: "buen momento para un commit". Entonces:
  1. Enséñame qué ha cambiado (`git status` y un resumen de `git diff`).
  2. Dime **qué archivos** añadir y **por qué** van juntos en ese commit (y si algo debería ir en un commit aparte).
  3. Propón el mensaje en Conventional Commits y explícame cada parte (tipo, ámbito, descripción).
  4. Dame los comandos sugeridos, pero **no los ejecutes**: espera a que te diga que ya lo he hecho y compruébalo con `git log`.
- **Al cerrar una etapa:** propón el título y la descripción del pull request (qué cambia, cómo se ha probado, recursos AWS creados, ADRs) para que yo lo cree.
- Si me equivoco con Git (un commit en la rama equivocada, un conflicto, un archivo que no debía subir), **explícame cómo arreglarlo yo**, paso a paso. Es parte del aprendizaje.
- Aprovecha para enseñarme Git cuando venga al caso: qué hace el área de preparación (*staging*), cuándo usar `git add -p`, cómo escribir un buen mensaje, cómo resolver un conflicto.

---

## 5. Estructura del repositorio

```
finanzas-app/
├── CLAUDE.md
├── README.md
├── Makefile                    # make lint | test | test-unit | contratos | empaquetar
├── .claude/                    # harness agéntico (sección 6)
├── contratos/
│   ├── api/openapi.yaml
│   └── eventos/*.json          # JSON Schema versionados
├── backend/
│   ├── pyproject.toml          # ruff, mypy (strict), pytest
│   ├── compartido/             # solo piezas técnicas transversales: errores, respuestas
│   │                           # HTTP, dinero, ids, idempotencia, upcasters. Sin negocio.
│   ├── contextos/
│   │   └── <contexto>/
│   │       ├── dominio/
│   │       ├── aplicacion/     # un archivo por caso de uso
│   │       ├── infraestructura/
│   │       └── entrada/        # un handler por Lambda
│   ├── migraciones/
│   └── tests/
│       ├── unit/               # dominio y casos de uso con puertos falsos
│       ├── integracion/        # adaptadores con moto
│       └── contratos/          # eventos y API contra sus esquemas
├── frontend/
├── infra/
│   ├── terraform/              # la infraestructura como código (ADR 0038): un .tf por área,
│   │                           # modules/lambda y politicas/lambda/*.json.tftpl
│   └── ...                     # JSON de la época de la CLI: historia (algunos los usan los scripts)
├── scripts/                    # empaquetar-lambda.sh, migrar.sh, deploy-frontend.sh, borrar-usuario.sh
└── docs/
    ├── producto.md · arquitectura.md · modelo-datos.md · eventos.md · api.md · etapas.md
    ├── estado.md               # dónde estamos (lo lee el hook de inicio de sesión)
    ├── registro-recursos.md    # inventario de la época de la CLI (congelado desde la etapa 10)
    ├── decisiones/             # ADRs
    └── comandos/               # etapa-N.sh, mantenimiento-NN.sh o mejora-NN.sh con los comandos ejecutados (sin secretos)
```

---

## 6. Harness agéntico

El harness es lo que convierte a Claude Code en un colaborador fiable: reglas (este archivo), barreras automáticas (hooks y permisos), procedimientos repetibles (skills) y un bucle de verificación (tests y CI). Sin subagentes (ADR 0037, sustituye al 0031): una segunda opinión puntual, solo si la pido, con `/code-review` o `/security-review`.

| Pieza | Archivo | Qué garantiza |
|---|---|---|
| Permisos | `.claude/settings.json` | Bloquea leer secretos y editar el harness; permite sin preguntar las lecturas de AWS más comunes y los comandos exactos de lint y tests (sin `:*`, para que no se les puedan añadir opciones) |
| Hook guardián | `.claude/hooks/guardia-comandos.sh` | Antes de cada comando: exige `--profile finanzas` en **cada** `aws`, bloquea servicios prohibidos, Git/GitHub que no sea de lectura, acceso a `.env`/`tfstate`/`tfvars` y escrituras en `.claude/`. Si no puede analizar el comando, lo bloquea |
| Hook de calidad | `.claude/hooks/calidad-tras-editar.sh` | Tras editar: en Python, que `dominio/` y `aplicacion/` no importen AWS, que un contexto no importe otro y `ruff`; en el frontend, `eslint`. Los errores vuelven a Claude para que los corrija |
| Hook de contexto | `.claude/hooks/contexto-sesion.sh` | Al empezar, reanudar o compactar: inyecta `docs/estado.md` |
| Skill | `/empezar-etapa` | Lee el estado, propone el plan de la etapa y espera aprobación (solo la lanzo yo) |
| Skill | `/cerrar-etapa` | Ejecuta la *Definition of Done* completa (solo la lanzo yo) |
| Terraform | `infra/terraform/` | `make terraform` (`fmt -check`, `validate` y las barreras de `tests/` con `terraform test`, ADR 0040); `terraform plan -detailed-exitcode` da 0 si AWS coincide con el código (deriva de configuración) y `scripts/comprobar-deriva.sh`, si el código de las Lambdas coincide con el repositorio (deriva de código) |

### Bucle de trabajo por tarea (ADR 0037)
Lo haces todo en el hilo principal, sin subagentes.
1. **Plan breve** (en modo plan si toca más de un archivo): contrato primero (`openapi.yaml` o el esquema del evento) y ADR si hay decisión. **Apruebo el plan.**
2. **Tests** que fallan por el motivo correcto.
3. **Implementación** mínima hasta que pasen (`make lint test` en la parte tocada). Nunca "arreglar" un test para ponerlo en verde sin decírmelo.
4. Crear o actualizar los recursos de AWS en `infra/terraform/`: `terraform plan` (lo lees tú y me resumes qué cambia; nunca `apply` con un `destroy` o `replace` sin mi visto bueno explícito) y `terraform apply` con mi confirmación.
5. Prueba de extremo a extremo con `curl` o desde la web (staging antes que producción).
6. **Autorrevisión del diff** (`git diff --merge-base main`) con tres listas cortas: arquitectura (capas, contextos, idempotencia, versionado), seguridad (usuario del token, mínimo privilegio, sin secretos ni datos personales en logs) e interfaz (accesibilidad, errores). Si hay bloqueantes, se corrigen y se repite.
7. Docs: `docs/estado.md`, `CHANGELOG.md` y las guías que cambien.
8. Avisarme de que es buen momento para un commit (sección 4). **Lo hago yo.**

### Definition of Done (la comprueba `/cerrar-etapa`)
- [ ] `make lint test contratos` en verde.
- [ ] Prueba de extremo a extremo superada, incluido **repetir la misma petición con la misma `Idempotency-Key`** y **editar con un `If-Match` antiguo** (debe dar 412) cuando aplique.
- [ ] Todos los recursos en Terraform: `terraform plan -detailed-exitcode` da 0 al cerrar, y los comandos ejecutados en el archivo del bloque en `docs/comandos/`, **sin secretos**.
- [ ] ADR escrito para cada decisión nueva.
- [ ] Autorrevisión del diff sin bloqueantes, con las tres listas resumidas en el cierre.
- [ ] `docs/estado.md` actualizado.
- [ ] Todo commiteado por mí y pull request de la etapa propuesto (título y descripción). Lo creo y lo fusiono yo.

---

## 7. Inventario de la infraestructura

Desde la etapa 10 el inventario es el **código de Terraform** (`infra/terraform/`) y `terraform state list` (ADR 0038). Cada recurso, incluidos los "invisibles" (roles, políticas, permisos de invocación, grupos de logs, destinos de EventBridge, mapeos, notificaciones de S3, rutas e integraciones), es un bloque `resource` con sus etiquetas.

`docs/registro-recursos.md` queda congelado como historia de la época de la CLI (etapas 0 a 9, mantenimientos y mejoras): no se añaden filas.

---

## 8. Al empezar cada sesión

El hook ya te inyecta `docs/estado.md`. Resúmeme en dos o tres frases dónde lo dejamos y qué toca, y espera mi confirmación.
