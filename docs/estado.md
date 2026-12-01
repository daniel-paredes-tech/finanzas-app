# Estado del proyecto

- **Etapa actual:** 1 — Datos y versionado (**sin empezar**)
- **Última etapa cerrada:** 0 — Preparación y harness (2026-12-01)
- **Región:** `eu-south-2` (ADR 0003) · **Perfil de CLI:** `finanzas` con `aws login` (ADR 0004)

## Etapa 0: qué quedó hecho
- Herramientas: awscli 2.42, terraform 1.17, Python 3.13, jq, git, node, gh.
- Identidad: root con MFA y sin claves; usuario `finanzas-admin` con MFA, `AdministratorAccess` y Deny explícito `finanzas-denegar-pago`; CLI con credenciales temporales. Se borró un usuario `Admin` anterior con una clave de acceso activa sin usar.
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

## Pendiente (no bloquea la etapa 1)
- **ADR 0005** (transacciones creadas por otros contextos): decidir **antes de la etapa 4**.
- Recomendaciones diferidas de los revisores:
  - **Etapa 1, al llegar el primer código:**
    - Reglas de capas en `make lint` con ruff (`banned-api` y TID252).
    - `--import-mode=importlib` en pytest.
    - Fijar versiones o usar un archivo de bloqueo.
    - Dependencias que espejan el runtime: boto3-stubs, moto y Powertools 44.
    - Que el truco "sin tests" del Makefile caduque por carpeta (`PERMITIR_SIN_TESTS`).
  - **Harness (lo edita el usuario):**
    - Añadir a `PROHIBIDOS` en el guardián: `delete-user-policy`, `put-user-policy`, `detach-user-policy`, `create-access-key`, el paso del plan gratuito a pago (verificar el nombre del comando) y `CreateProvisionedModelThroughput` de Bedrock.
    - Valorar que `aws logs filter-log-events` y `aws logs tail` pidan confirmación.
  - **Política `finanzas-denegar-pago`:** valorar ampliar el Deny a Provisioned Throughput de Bedrock, Shield Advanced, Savings Plans y compras de reservas. No incluir `aws-marketplace:Subscribe`, que hará falta en la etapa 8.
  - **Cost Anomaly Detection** (gratis): opcional, para tener un aviso además de Budgets.
  - **Antes de hacer público el repositorio:** sustituir el ID de cuenta en `docs/` por un marcador y decidir qué hacer con el historial.
- Restos ajenos al proyecto en IAM: grupo `Administrators` (vacío) y MFA virtual sin asignar `miIphone`.
- Presupuesto previo `My Monthly Cost Budget`: se mantiene por decisión del usuario. No es del proyecto: no se registra ni se importa.
- El guardián da falsos positivos con `aws`/`git` como palabras sueltas y con comandos `aws` partidos con `\` en varias líneas.

## Siguiente: etapa 1 — Datos y versionado
Tablas `finanzas-datos` (GSI1, TTL, Streams) y `finanzas-idempotencia`. En `compartido/`: `Dinero`, IDs y upcasters. Migraciones idempotentes. Empezar con `/empezar-etapa 1` en la rama `etapa/01-datos`.
