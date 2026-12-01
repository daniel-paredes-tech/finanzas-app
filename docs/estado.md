# Estado del proyecto

- **Etapa actual:** 0 — Preparación y harness (**en curso**, desde 2026-12-01)
- **Última etapa cerrada:** ninguna
- **Rama:** `main` (excepción de la etapa 0; desde la etapa 1, `etapa/NN-nombre`)

## Plan de la etapa 0
- [x] 1. Herramientas: awscli 2.42, terraform 1.17, python 3.13, jq, git, node. `git init -b main`.
- [x] 2. Identidad: MFA en root, usuario IAM `finanzas-admin` con MFA + política `finanzas-denegar-pago` (Deny a organizations/controltower/sso), perfil `finanzas` con `aws login`.
- [x] 3. AWS Budgets `finanzas-presupuesto-mensual` ($3, sin créditos), alertas a $1 y $3 (reales) y $3 (previsto).
- [x] 4. Verificar el harness: el guardián bloquea 8 casos (sin perfil, en `$(...)`, `bash -c`, perfil parecido, `cat .env`, `git add`, escribir en hooks) y deja pasar el válido; el de calidad rechaza `boto3` en `dominio/` e imports entre contextos. `/hooks` y el ajuste del guardián: omitidos por decisión del usuario.
- [x] 5. Esqueleto del repositorio, `pyproject.toml`, `Makefile` (`make lint test` en verde sin tests).
- [x] 6. ADRs: 0001 (hexagonal + eventos), 0003 (**región `eu-south-2`**, Bedrock vía perfiles `eu.`), 0004 (acceso a la CLI con `aws login`). Perfil `finanzas` con `region = eu-south-2`.
- [ ] 7. Primer commit en `main` y repositorio en GitHub (lo hace el usuario).

## Notas
- El guardián da falsos positivos con las palabras `aws`/`git` sueltas en un comando (p. ej. `git --version`). También bloquea un `aws ... \` partido en varias líneas (revisa línea a línea y `--profile` queda en otra). Ajuste opcional pendiente de decidir por el usuario.
- Existe un presupuesto previo `My Monthly Cost Budget` ($5, creado al dar de alta la cuenta, sin excluir créditos). El usuario decidió **mantenerlo** (2026-12-01). No es del proyecto: no se registra ni se importará a Terraform.
