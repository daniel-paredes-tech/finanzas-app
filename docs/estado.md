# Estado del proyecto

- **Etapa actual:** 1 — Datos y versionado (**en curso**, rama `etapa/01-datos`, empezada el 2026-12-02)
- **Última etapa cerrada:** 0 — Preparación y harness (2026-12-01)
- **Región:** `eu-south-2` (ADR 0003) · **Perfil de CLI:** `finanzas` con `aws login` (ADR 0004)

## Etapa 0: qué quedó hecho
- Herramientas: awscli 2.42, terraform 1.17, Python 3.13, jq, git, node, gh.
- Identidad: root con MFA y sin claves; usuario `finanzas-admin` con MFA, `AdministratorAccess` y Deny explícito `finanzas-denegar-pago`; CLI con credenciales temporales. Se borraron restos anteriores al proyecto: el usuario `Admin` (con una clave de acceso activa sin usar), el grupo `Administrators` y el MFA huérfano `miIphone`.
- Coste: presupuesto `finanzas-presupuesto-mensual` ($3, gasto bruto sin créditos) con avisos a $1 y $3 (reales) y $3 (previsto).
- Harness verificado: el guardián bloqueó 8 intentos y dejó pasar el válido; el hook de calidad rechazó `boto3` en `dominio/` y los imports entre contextos.
- Repositorio: esqueleto con `make instalar | lint | test | test-unit | contratos`, en GitHub (privado).
- ADRs: 0001 (hexagonal + eventos), 0003 (región), 0004 (acceso a la CLI); 0005 abierto.
- Revisores: seguridad sin bloqueantes; arquitectura con un bloqueante (la contradicción de la propiedad de `TX#`), resuelto documentándolo y abriendo el ADR 0005.

## Lo aprendido
- Root solo para el arranque. Los humanos usan IAM con MFA y credenciales temporales (`aws login`). Un `Deny` explícito gana a cualquier `Allow`.
- Budgets avisa pero no limita. Con créditos hay que medir el gasto **bruto** (`IncludeCredit=false`) o la alerta no salta nunca.
- Región: servicios y modelos cambian por región. Los perfiles de inferencia `eu.` mantienen la inferencia en la UE, aunque no siempre en España.
- Un hook que falla cerrado bloquea de más (falsos positivos) antes que de menos.
- Git: área de preparación, commits pequeños por tema, Conventional Commits, remoto `origin` por SSH, `push -u`.
- (Etapa 1) La sesión de `aws login` caduca: `LoginRefreshRequired` en boto3 o `Your session has expired` en la CLI. Si al renovarla el navegador da un **400 "outdated link"**, es que se ha abierto un enlace o una sesión de un intento anterior: cada `aws login --profile finanzas` crea un enlace nuevo, de un solo uso, y hay que completar **ese** (el que abre la propia CLI), entrando como `finanzas-admin` (nunca root). Fue la causa real el 2026-12-02. Si aun así falla: `--remote` y la URL completa en una ventana privada.
- (Etapa 1) Un comando `aws` sin `--profile finanzas` usa el perfil `default`, que no tiene región ni credenciales: `NoRegion`. Los comandos lanzados con `!` no pasan por el guardián.
- (Etapa 1) La CLI muestra los números de DynamoDB como texto (`"N": "1"`) y boto3 los devuelve como `Decimal`: los upcasters aceptan `Decimal` entero.

## Pendiente (no bloquea la etapa 1)
- **ADR 0005** (transacciones creadas por otros contextos): decidir **antes de la etapa 4**.
- Recomendaciones diferidas de los revisores:
  - Las recomendaciones "al llegar el primer código" están en el paso 0 del plan de la etapa 1. Powertools se aplaza a la etapa 2, cuando se use por primera vez.
  - **Etapa 2, con la primera Lambda:** imprimir `boto3.__version__` y `botocore.__version__` en el runtime `python3.13` de `eu-south-2` (AWS no publica una versión fija: depende del runtime y la región) y alinear el `==` de `pyproject.toml` si difiere mucho de 1.44.16.
  - **Harness (lo edita el usuario):**
    - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
    - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
  - **Cost Anomaly Detection** (gratis): opcional, para tener un aviso además de Budgets.
  - **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.
- El guardián da falsos positivos con `aws`/`git` como palabras sueltas y con comandos `aws` partidos con `\` en varias líneas.

## Etapa 1 en curso: plan aprobado (2026-12-02)
Decisiones por defecto aprobadas: Powertools en la etapa 2, **sin PITR**, migración de prueba `0001` = ítem `SISTEMA`/`CONFIG`.

- [x] **0. Puesta a punto:** `banned-api` de ruff (boto3, botocore, Powertools) con `per-file-ignores` en `infraestructura/`, `entrada/`, `migraciones/`, `tests/`; TID252; pytest `--import-mode=importlib`; `PERMITIR_SIN_TESTS` por carpeta; `migraciones` en `CODIGO`; versiones fijadas con `==` (boto3 como el runtime 3.13); `boto3`, `boto3-stubs[dynamodb]`, `moto[dynamodb]`.
- [x] **1. Contrato:** `docs/modelo-datos.md` con las reglas de `schemaVersion`, el ítem `MIGRACION#` y el ítem `SISTEMA`/`CONFIG`.
- [x] **2 y 3. Tests y código, pieza a pieza (rojo → verde):** `Dinero`, IDs, upcasters, motor de migraciones, registro DynamoDB, migración 0001 y `main()` de principio a fin con moto.
- [x] **3. Código:** `compartido/{dinero,ids,upcasters}.py`; `migraciones/motor/` (descubrir, puerto de registro, adaptador DynamoDB, aplicar pendientes), `migraciones/__main__.py`, `migraciones/0001_crear_config_sistema.py`; `scripts/migrar.sh [--simular]`, que fuerza `AWS_PROFILE=finanzas`.
- [x] **4.** `make lint test`: 120 tests (107 unitarios, 13 de integración).
- [x] **5. Recursos AWS** (creados el 2026-12-02, registrados, comandos en `docs/comandos/etapa-1.sh`) (con confirmación y `/registrar-recurso`): `finanzas-datos` (PK/SK, GSI1 `ALL`, bajo demanda, stream `NEW_AND_OLD_IMAGES`, protección contra borrado, TTL `expiraEn`) y `finanzas-idempotencia` (`id`, bajo demanda, protección contra borrado, TTL `expiration`). Etiquetas `Etapa=1`, `Contexto=plataforma`. Sin roles IAM: el migrador corre en local.
- [x] **6. Extremo a extremo (2026-12-02):** boto3 lee `aws login` sin `export-credentials`; `migrar.sh` dos veces → `Aplicada 0001` y luego `Nada que aplicar`; en la tabla, exactamente `CONFIG` + `MIGRACION#0001` con una sola `aplicadaEn`. Stream, GSI1 y etiquetas comprobados con `describe-*`. Falta: el usuario comprueba el TTL con `describe-time-to-live` (práctica).
- [ ] **7. Commits** (los hace el usuario): herramientas · `compartido/` · migraciones · docs y ADRs.
- [x] **ADRs:** 0006 versionado de datos y 0007 diseño de las tablas (aceptados); 0001 actualizado con las reglas de ruff.
- [ ] **Práctica para el usuario:** test de `Dinero` para `"0,1"` → 10 céntimos y el comando `describe-time-to-live`.
