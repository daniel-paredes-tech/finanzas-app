# Mejora 02: CI/CD y staging (plan)

- **Estado:** aprobado por el usuario el 14/12/2026, con las decisiones de la sección 2
- **Fecha:** 14/12/2026
- **Rama:** `mejoras/02-cicd`
- **ADRs:** [0032, CI/CD con GitHub Actions y OIDC](../decisiones/0032-ci-cd-con-github-actions-y-oidc.md) y [0033, staging de la web contra la API de producción](../decisiones/0033-staging-de-la-web-contra-produccion.md)
- **Modifica:** ADR 0014 (puntos 7 y 8) y ADR 0010 (bloqueo para Linux). Los dos llevan una línea "Modificada por".

## 1. Objetivo
1. **CI de todo:** `make lint test contratos` en cada push a una rama y en cada PR hacia `main`.
2. **CD solo de la web:**
   - al fusionar en `main`, se despliega **staging**;
   - con una etiqueta `vX.Y.Z`, se despliega **producción**;
   - la primera etiqueta es `v1.0.0`, la interfaz actual y el punto de vuelta atrás.
3. **Sin claves en GitHub:** OIDC y un rol por entorno, cada uno limitado a su bucket y su distribución.
4. **Staging** = bucket y CloudFront nuevos contra la misma API, el mismo Cognito y los mismos datos que producción.

Las Lambdas siguen desplegándose a mano. Etiqueta `Etapa=v2-02`.

## 2. Decisiones del usuario (14/12/2026)
- **D1-C: repositorio privado con GitHub Free.** No hay entornos de GitHub, ni reglas de despliegue, ni rulesets, ni protección de ramas. Consecuencias:
  - ningún job declara `environment`;
  - la confianza de los roles va **por ref**;
  - todas las variables son del repositorio.
  
  Descartadas: A (hacerlo público) y B (GitHub Pro). Qué cambiaría si algún día pasa a público o a Pro: sección 3.2.
- **D2-A:** un segundo bloqueo, `backend/pylock.linux.toml`, generado por el workflow `bloqueo-linux.yml`, y un test que vigila que fija las mismas versiones que `pylock.toml`.
- **E2E en dos partes:** la parte A antes de fusionar y la parte B después. La mejora se cierra tras la parte B.
- **D3:** sin distintivo de staging; queda para la mejora 03.

## 3. Diseño

### 3.1 Flujo
```
push a una rama ─────────────► ci.yml (backend | frontend)
PR hacia main ───────────────► ci.yml
fusión en main ──► cd-staging.yml:    ci (reutilizado) ─► construir (sin AWS) ─► desplegar (OIDC, rol de staging)
etiqueta vX.Y.Z ─► cd-produccion.yml: ci (reutilizado) ─► construir (sin AWS) ─► desplegar (OIDC, rol de producción)
                                                                                    └─ scripts/deploy-frontend.sh
cambio de dependencias ─► bloqueo-linux.yml ─► artefacto pylock.linux.toml (lo commitea el usuario)
```

### 3.2 Confianza OIDC (por ref)
| Rol | `aud` (`StringEquals`) | `sub` |
|---|---|---|
| `finanzas-github-staging` | `sts.amazonaws.com` | `StringEquals` `repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/heads/main` |
| `finanzas-github-produccion` | `sts.amazonaws.com` | `StringLike` `repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/tags/v*` |

**Por qué un comodín en producción.** Es el único de las dos políticas. El `sub` de un job lleva la ref exacta (`refs/tags/v1.0.0`), y cada versión nueva es otra etiqueta. Sin el comodín, habría que cambiar la confianza del rol en cada versión.
- El comodín solo cubre lo que va detrás de `refs/tags/v`.
- En IAM, `*` también admite `/` y cualquier texto, así que `refs/tags/v-loquesea` también encaja. Por eso el workflow exige además el formato `vN.N.N` (punto 4).

**Qué impide que una rama cualquiera asuma el rol de producción:**
1. **El `sub` lleva la ref del evento:**
   - un push a una rama da `ref:refs/heads/<rama>`;
   - un `workflow_dispatch` lanzado desde una rama, igual;
   - un PR da `pull_request`.

   Ninguno encaja con `ref:refs/tags/v*`, e IAM lo rechaza. Con staging pasa lo mismo: solo encaja `refs/heads/main`.
2. **Ningún job declara `environment`.** Si lo hiciera, el `sub` pasaría a ser `environment:<nombre>` y no encajaría con ninguno de los dos roles (lo vigila un test).
3. **Un PR desde un fork** no recibe nunca un token OIDC. Además, no se usa `pull_request_target`.
4. **`id-token: write` solo en los jobs `desplegar`.** Antes de `configure-aws-credentials`, esos jobs comprueban:
   - que `GITHUB_REF` es `refs/heads/main` (staging) o `refs/tags/vN.N.N` (producción);
   - en producción, que el commit está en `main` (`git merge-base --is-ancestor`).

   Esto evita errores, **no un ataque**: quien escribe el workflow puede quitarlo.

**Riesgo aceptado (D1-C):** con permiso de push, cualquiera puede crear una etiqueta `v*` sobre **cualquier** commit, incluido uno de una rama con un workflow cambiado, y así obtener el rol de producción. En GitHub Free no se pueden proteger las etiquetas. Además:
- hoy solo el usuario tiene permiso de escritura;
- se mitiga con **2FA en la cuenta de GitHub**;
- no se dan permisos de escritura a nadie más;
- se revisan las etiquetas (`git tag -l 'v*'` y su commit) antes de cada versión.

Con staging pasa lo mismo: sin protección de ramas, un push directo a `main` despliega staging.

**Si el repositorio pasa a público o a GitHub Pro** (opciones A y B, descartadas por ahora), se puede añadir la barrera de GitHub:
- entornos `staging` (solo `main`) y `produccion` (solo etiquetas `v*`), y un ruleset de etiquetas `v*` sin actualizar ni borrar;
- confianza con `StringEquals` `repo:...:environment:staging` y `...:environment:produccion`, **sin ningún comodín**;
- `environment:` en los jobs `desplegar`;
- variables `AWS_ROL_ARN`, `WEB_BUCKET` y `WEB_DISTRIBUCION` dentro de cada entorno, sin sufijo;
- en `test_ci_politicas_github.py` y `test_ci_workflows.py`, cambiar los casos de `sub` y de `environment`.

Se haría como enmienda del ADR 0032. Si el repositorio fuera público, los minutos de Actions serían además gratis.

### 3.3 Roles y permisos exactos
Cuenta `211107604348`. Proveedor `arn:aws:iam::211107604348:oidc-provider/token.actions.githubusercontent.com`.

Cada rol tiene:
- `--max-session-duration 3600`;
- una sesión de 900 s (`role-duration-seconds: 900`, el mínimo);
- `role-session-name: github-<run_id>`, para encontrarla en CloudTrail;
- una política en línea `<rol>-despliegue`.

| Acción | Recurso (staging) | Recurso (producción) | Para qué |
|---|---|---|---|
| `s3:ListBucket` | `arn:aws:s3:::finanzas-web-staging-<sufijo>` | `arn:aws:s3:::finanzas-web-79d2d087` | `aws s3 sync` (y `--delete`) |
| `s3:PutObject`, `s3:DeleteObject` | `arn:aws:s3:::finanzas-web-staging-<sufijo>/*` | `arn:aws:s3:::finanzas-web-79d2d087/*` | subir y borrar los assets viejos |
| `cloudfront:CreateInvalidation`, `cloudfront:GetDistribution` | `arn:aws:cloudfront::211107604348:distribution/<ID_DISTRIBUCION_STAGING>` | `arn:aws:cloudfront::211107604348:distribution/E11JG4XWC1ZG0Q` | invalidar y mostrar el dominio |

- **Ningún `"*"`**, ni en acciones ni en recursos.
- Sin `s3:GetObject`, porque `sync` compara con el listado.
- Sin `s3:AbortMultipartUpload`, porque los archivos miden mucho menos de los 8 MB a partir de los que la CLI sube por partes.
- Sin `ListBuckets` ni `ListDistributions`, que no admiten permisos por recurso: el script recibe el destino (sección 3.5).
- Los roles **no** entran en el corte de Budgets (`finanzas-cortar-app`): no generan coste.

### 3.4 Workflows
Reglas comunes, que vigilan los tests:
- Acciones de terceros **fijadas por SHA de 40 caracteres**, con la versión en un comentario (`uses: actions/checkout@<sha> # vN.N.N`). Solo `actions/checkout`, `actions/setup-python`, `actions/setup-node`, `actions/upload-artifact`, `actions/download-artifact` y `aws-actions/configure-aws-credentials`.
  - **Acciones fijadas**, verificadas el 14/12/2026 en la API de GitHub. Las seis etiquetas son ligeras, así que el SHA es el del commit. Formato en el workflow: `uses: <acción>@<sha> # <etiqueta>`.

    | Acción | Etiqueta | SHA |
    |---|---|---|
    | `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
    | `actions/setup-python` | `v7.1.0` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
    | `actions/setup-node` | `v7.2.0` | `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` |
    | `actions/upload-artifact` | `v7.0.2` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
    | `actions/download-artifact` | `v8.0.2` | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |
    | `aws-actions/configure-aws-credentials` | `v6.3.2` | `dc15517bef6b1d2dbba9c6871a971c61ecfbc08e` |

  - **Para actualizarlas**, los SHA se obtienen con `git ls-remote --tags https://github.com/<owner>/<accion>` o con la API de GitHub. Con una etiqueta anotada, se usa la línea `^{}`, que es el commit. **Nunca se inventan.**
  - **El implementador debe comprobar en el README de cada versión** las entradas que usa este plan. Son versiones mayores más nuevas de lo habitual (checkout v7, download-artifact v8, configure-aws-credentials v6), y sus entradas pueden haber cambiado de nombre, de valor por defecto o haber desaparecido:
    - `actions/checkout` v7: que existe `persist-credentials` y que `false` sigue sin dejar el token en `.git/config`; también `fetch-depth`, para el `merge-base` de producción.
    - `actions/setup-python` v7: `python-version-file`, `cache: pip` y `cache-dependency-path`.
    - `actions/setup-node` v7: `node-version-file`, `cache: npm` y `cache-dependency-path`; y si la caché se activa sola por defecto (si es así, desactivarla en `construir` y en `desplegar`).
    - `actions/upload-artifact` v7: `name`, `path`, `retention-days` e `if-no-files-found: error`.
    - `actions/download-artifact` v8: `name` y `path`; si ahora descarga en una subcarpeta con el nombre del artefacto; y si sigue sin necesitar `actions: read` dentro de la misma ejecución.
    - `aws-actions/configure-aws-credentials` v6: `role-to-assume`, `aws-region`, `role-session-name` y `role-duration-seconds` (y su mínimo); que exporta `AWS_REGION` para la CLI; y que no necesita `audience` (por defecto `sts.amazonaws.com`).
  - Si una entrada no existe o ha cambiado, el implementador lo dice en su informe y el arquitecto ajusta el plan y los tests. No se cambia de versión sin decirlo.
- `permissions: {}` arriba, y cada job declara solo lo que usa:
  - `contents: read` en general;
  - `id-token: write` **solo** en los jobs `desplegar`.
- **Ningún `environment:`** (D1-C).
- Sin `pull_request_target` ni `workflow_run`. Ninguna expresión `${{ github.event.* }}`, `github.head_ref` ni `inputs.*` dentro de un `run:`: si hace falta, se pasa por `env:`.
- `actions/checkout` con `persist-credentials: false`.
- `runs-on: ubuntu-24.04` fijo y `timeout-minutes` en cada job: 20 en el CI y 10 en el despliegue y en el bloqueo.
- Ni un `secrets.` en ningún workflow: solo `vars.`.

**`ci.yml`**
- Disparadores: `pull_request` hacia `main`, `push` con `branches-ignore: [main]` (sin etiquetas) y `workflow_call`.
- Concurrencia: `ci-${{ github.ref }}`, con `cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}`.
- **Job `backend`:**
  - `setup-python` con `python-version-file: backend/.python-version` y caché de pip (`cache-dependency-path: backend/pylock.linux.toml`);
  - `make instalar-backend BLOQUEO=pylock.linux.toml`;
  - `make lint-backend`, `make test-backend` y `make contratos`.
- **Job `frontend`:**
  - `setup-node` con `node-version-file: frontend/.nvmrc` y caché de npm (`frontend/package-lock.json`);
  - `make instalar-frontend`, `make lint-frontend` y `make test-frontend`.
- **Sin credenciales:** el CI no tiene `id-token`, y `backend/tests/conftest.py` ya apunta la configuración de AWS a `/dev/null` (ADR 0031, punto 8). moto no necesita red ni cuenta.

**`cd-staging.yml`**
- Disparadores: `push` a `main` (con `paths-ignore: [docs/**, '**/*.md', .claude/**]`) y `workflow_dispatch` (solo sirve desde `main`: desde otra rama, IAM lo rechaza).
- Jobs:
  1. `ci`: `uses: ./.github/workflows/ci.yml`, con `permissions: contents: read`.
  2. `construir` (`needs: ci`, sin `id-token`): `npm ci` y `npm run build` con `VITE_*` desde `vars.`. Sube `frontend/dist` como artefacto `web-dist` con `retention-days: 1`.
  3. `desplegar` (`needs: construir`, `permissions: {contents: read, id-token: write}`, concurrencia `despliegue-web-staging` con `cancel-in-progress: false`):
     - comprobar que `GITHUB_REF == refs/heads/main`;
     - checkout (solo para el script) y descargar el artefacto;
     - `configure-aws-credentials` con `role-to-assume: ${{ vars.AWS_ROL_ARN_STAGING }}` y `aws-region: eu-south-2`;
     - `scripts/deploy-frontend.sh` con `WEB_BUCKET: ${{ vars.WEB_BUCKET_STAGING }}`, `WEB_DISTRIBUCION: ${{ vars.WEB_DISTRIBUCION_STAGING }}`, `WEB_DIST` (el artefacto) y `AWS_PERFIL: ""`.
     - **No ejecuta `npm`.**
     - Riesgo aceptado (14/12/2026): sin cancelar, si dos fusiones seguidas llegan a `desplegar` en distinto orden que sus `construir`, la más antigua puede publicarse encima de la más nueva; solo afecta a staging y se corrige relanzando el workflow (ADR 0033, Consecuencias).
- **Por qué `construir` y `desplegar` son jobs separados:** el build ejecuta código de terceros (Vite y sus plugins). En otro job, que es otra máquina, ese código nunca convive con las credenciales de AWS.
- Sin caché en `construir` ni en `desplegar`.

**`cd-produccion.yml`**
- Disparadores: `push` con `tags: ['v*']` y `workflow_dispatch` (para volver atrás, eligiendo la etiqueta en "Use workflow from").
- Los mismos tres jobs, con `vars.*_PRODUCCION` y concurrencia `despliegue-web-produccion`.
- `desplegar` empieza, **antes** de pedir credenciales, por:
  - un paso que exige que `GITHUB_REF` encaje con `^refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$`;
  - otro que exige que el commit esté en `origin/main` (`git fetch origin main` y `git merge-base --is-ancestor "$GITHUB_SHA" origin/main`).

**`bloqueo-linux.yml`** (D2-A)
- Disparadores:
  - `workflow_dispatch`;
  - `push` a cualquier rama con `paths: [backend/pyproject.toml, backend/requirements-pip.txt, .github/workflows/bloqueo-linux.yml]`.
  
  El `push` resuelve el arranque: `workflow_dispatch` solo se puede lanzar cuando el workflow ya está en `main`, y el primer push de esta rama ya lo dispara.
- Un job, `permissions: contents: read`, sin `id-token`:
  - `setup-python` desde `backend/.python-version`;
  - `make bloquear BLOQUEO=pylock.linux.toml`;
  - sube `backend/pylock.linux.toml` como artefacto `pylock-linux` (`retention-days: 7`).
- El usuario lo descarga, lo revisa y lo commitea. El test de paridad comprueba que fija las mismas versiones que `pylock.toml`.
- **Mientras no esté commiteado, el job `backend` del CI falla** (no encuentra el archivo). Es lo esperado en el primer push.

**Minutos (estimación, a medir en la parte A):**
- unos 6 minutos facturables por CI;
- cada push a una rama con PR abierto lanza dos CI;
- un despliegue: CI más unos 3 minutos.

Con 20 pushes y 5 despliegues al mes quedan unos **300 minutos de los 2.000 gratuitos** de un repositorio privado en Free. **Sin coste en AWS** apreciable.

### 3.5 `scripts/deploy-frontend.sh` con destino
Interfaz por variables de entorno:

| Variable | Si está | Si no está |
|---|---|---|
| `WEB_BUCKET` y `WEB_DISTRIBUCION` (**las dos o ninguna**) | Las usa. **No** llama a `list-buckets` ni a `list-distributions`. | Modo local de hoy: descubre el bucket de **producción**. |
| `WEB_DIST` (carpeta ya construida) | No construye: sube esa carpeta. Es lo que hace el CD. | Construye, como hoy. |
| `VITE_API_URL`, `VITE_COGNITO_USER_POOL_ID` y `VITE_COGNITO_CLIENTE_ID` (**las tres o ninguna**; solo cuentan si construye) | Construye con ellas, sin llamar a `config-frontend.sh`. | `eval "$(scripts/config-frontend.sh)"`, como hoy. |
| `AWS_PERFIL` | `""`: ningún `--profile` (CI, credenciales del entorno). | `finanzas`: `--profile finanzas` en cada llamada, como hoy. |

Reglas:
- Se valida **antes de cualquier llamada a AWS**:
  - bucket `^finanzas-web-[a-z0-9-]{3,40}$`;
  - distribución `^E[A-Z0-9]{8,20}$`;
  - URL `^https://[a-z0-9]+\.execute-api\.eu-south-2\.amazonaws\.com$`;
  - pool `^eu-south-2_[A-Za-z0-9]+$`;
  - cliente `^[a-z0-9]{20,32}$`.
  - Una variable a medias o con un valor raro sale con código 2.
- **Modo local:** se pide `Buckets[].Name` y se filtra en bash con `^finanzas-web-[0-9a-f]{8}$`. Así el de staging no encaja. Para desplegar staging a mano: `WEB_BUCKET=... WEB_DISTRIBUCION=... scripts/deploy-frontend.sh`.
- Las llamadas a `aws` se hacen con un array `perfil=(--profile finanzas)` o vacío. La región, en el CI, la pone `configure-aws-credentials`.
- Lo demás no cambia: assets inmutables primero, después `index.html` con `no-cache`, `sync --delete` e invalidación de `/` e `/index.html`.
- **Compatibilidad hacia atrás:** volver atrás ejecuta el script de la etiqueta antigua. Los nombres de estas variables quedan fijos desde `v1.0.0`.

### 3.6 Variables del repositorio (todas, D1-C)
Settings → Secrets and variables → Actions → **Variables**. Ninguna es un secreto.

| Variable | Valor |
|---|---|
| `VITE_API_URL`, `VITE_COGNITO_USER_POOL_ID` y `VITE_COGNITO_CLIENTE_ID` | los de `scripts/config-frontend.sh` (iguales para los dos entornos) |
| `AWS_ROL_ARN_STAGING` | `arn:aws:iam::211107604348:role/finanzas-github-staging` |
| `AWS_ROL_ARN_PRODUCCION` | `arn:aws:iam::211107604348:role/finanzas-github-produccion` |
| `WEB_BUCKET_STAGING` y `WEB_DISTRIBUCION_STAGING` | los de staging (paso 4) |
| `WEB_BUCKET_PRODUCCION` y `WEB_DISTRIBUCION_PRODUCCION` | `finanzas-web-79d2d087` y `E11JG4XWC1ZG0Q` |

Cualquier workflow de cualquier rama puede leerlas, y no importa: no dan acceso a nada. Lo que protege es la confianza del rol.

### 3.7 Staging contra producción (ADR 0033)
- **CORS de la API:** nuevo `infra/apigateway/cors.json` con la `CorsConfiguration` completa.
  - **Estado real, leído el 14/12/2026:**
    - `AllowOrigins` solo `["https://d2p2v3xreq3qqe.cloudfront.net"]`;
    - `AllowHeaders` `authorization`, `content-type`, `idempotency-key` e `if-match`;
    - `AllowMethods` `GET`, `POST`, `PUT` y `DELETE`;
    - `ExposeHeaders` `etag` y `location`;
    - `MaxAge` 300.
  - El JSON nuevo es exactamente eso, con el origen de staging como segundo elemento de `AllowOrigins`.
  - `update-api` **sustituye** toda la configuración. Por eso: `get-api` y comparar, `update-api` con la configuración completa, y `get-api` otra vez.
- **CORS de los buckets** `finanzas-importaciones-48109cfd` y `finanzas-tickets-340cec2e`:
  - **Estado real:** solo `https://d2p2v3xreq3qqe.cloudfront.net`. Coincide con `infra/s3/*/cors.json` (`POST`, `AllowedHeaders *` y `MaxAgeSeconds 3000`).
  - `put-bucket-cors` también sustituye todas las reglas. Mismo procedimiento: leer y comparar, enviar el archivo completo y volver a leer.
- **`scripts/cors-desarrollo.sh`:** pasa a leer los orígenes de `infra/apigateway/cors.json` y `infra/s3/*/cors.json`, en lugar de tener el de producción escrito a mano (`desactivar` borraría el de staging).
- **Cognito:** sin cambios. El cliente `finanzas-web` solo usa SRP, sin URLs de callback.
- **CSP:** la misma política de cabeceras `finanzas-cabeceras-seguridad`, sin cambios.
- **Distribución de staging:** como la de producción, con su propio OAC `finanzas-web-staging-oac`.

### 3.8 Versiones de Python y Node
- **Python:** `backend/.python-version` con `3.13`. Coincide con el `Makefile`, `requires-python`, ruff y mypy.
- **Node:** `frontend/.nvmrc` con la versión mayor que se usa al desarrollar (`node --version`; `engines` exige `>=24`).
- Los dos los crea el **hilo principal**.

## 4. Archivos afectados

| Archivo | Quién | Qué |
|---|---|---|
| `.github/workflows/ci.yml`, `cd-staging.yml`, `cd-produccion.yml` y `bloqueo-linux.yml` | implementador | sección 3.4 |
| `scripts/deploy-frontend.sh` | implementador | sección 3.5 |
| `scripts/cors-desarrollo.sh` | implementador | orígenes leídos de `infra/` |
| `infra/politicas/finanzas-github-staging/{confianza,permisos}.json` | implementador | secciones 3.2 y 3.3 |
| `infra/politicas/finanzas-github-produccion/{confianza,permisos}.json` | implementador | secciones 3.2 y 3.3 |
| `infra/politicas/finanzas-web-staging-bucket/politica.json` | implementador | `s3:GetObject` solo para la distribución de staging |
| `infra/cloudfront/oac-staging.json` y `infra/cloudfront/distribucion-staging.json` | implementador | sección 3.7, etiquetas `Etapa=v2-02` y `Contexto=web` |
| `infra/apigateway/cors.json`, `infra/s3/importaciones/cors.json` y `infra/s3/tickets/cors.json` | implementador | sección 3.7 |
| `backend/tests/contratos/test_ci_*.py` | tester | sección 6 |
| `Makefile` | **hilo principal** | `instalar-backend` e `instalar-frontend` (`instalar` sigue llamando a los dos) y `BLOQUEO ?= pylock.toml`, que usan `instalar-backend` y `bloquear` |
| `backend/.python-version`, `frontend/.nvmrc` | **hilo principal** | sección 3.8 |
| `backend/pylock.linux.toml` | **usuario** (artefacto de `bloqueo-linux.yml`) | D2-A |
| `docs/comandos/mejora-02.sh`, `docs/registro-recursos.md` | hilo principal | comandos y recursos |
| `docs/uso.md`, `docs/arquitectura.md`, `docs/estado.md`, `CHANGELOG.md` | documentador | publicar, volver atrás, diagrama con staging |

**Marcadores:** el sufijo del bucket lo genera el hilo principal antes del paso 2 (`openssl rand -hex 4`). Los IDs que solo existen tras crear los recursos se escriben como marcadores, y el hilo principal los sustituye en el paso 4:
- `<ID_OAC_STAGING>`;
- `<ID_DISTRIBUCION_STAGING>`;
- `<DOMINIO_STAGING>`.

## 5. Pasos (bucle del ADR 0031)
0. **Hilo principal:**
   - genera el sufijo;
   - SHA de las acciones: ya verificados (tabla de la sección 3.4);
   - crea `.python-version` y `.nvmrc`;
   - cambia el `Makefile`.
   
   El CORS actual ya está leído (sección 3.7).
1. **arquitecto:** plan y ADRs 0032 y 0033 (hecho y aprobado).
2. **tester:** los tests de la sección 6, en rojo por el motivo correcto.
3. **implementador:** los archivos de la sección 4 hasta verde. `test_sin_marcadores` y el test de paridad del bloqueo siguen en rojo hasta tener los recursos y `pylock.linux.toml`, y es lo esperado.
4. **Hilo principal, con confirmación:** los recursos de la sección 7, en orden.
   - Sustituir los marcadores.
   - `/registrar-recurso` y `docs/comandos/mejora-02.sh`.
   - **Usuario:** las variables de GitHub (sección 8). Tras el primer push de la rama, descarga el artefacto `pylock-linux`, lo revisa y lo commitea.
   - Después, `make contratos` en verde.
5. **E2E, parte A (antes de fusionar)**, sección 9.
6. **revisor** hasta `Veredicto: SIN BLOQUEANTES`. Debe mirar sobre todo la confianza OIDC, los permisos de los workflows y la inyección en `run:`.
7. **documentador.**
8. **Usuario:** commits, PR y fusión.
9. **E2E, parte B (después de fusionar)**: staging desde GitHub, etiqueta `v1.0.0`, producción, barreras y vuelta atrás. La mejora se cierra tras esta parte, y el documentador cierra el estado.

## 6. Tests para el tester (paso 2)
Viven en `backend/tests/contratos/` y corren con `make contratos` (también en el CI). Usan PyYAML (ya instalado, con `types-PyYAML`). **Ojo:** PyYAML lee la clave `on:` como `True`.

**`test_ci_workflows.py`** (los cuatro workflows)
1. Existen `ci.yml`, `cd-staging.yml`, `cd-produccion.yml` y `bloqueo-linux.yml`, y se pueden leer.
2. Ninguno usa `pull_request_target` ni `workflow_run`.
3. **Ningún workflow ni ningún job usa `environment:`** (con él, el `sub` cambiaría y la confianza por ref fallaría).
4. `permissions` arriba es `{}`. Ningún job tiene `write-all`, `read-all` ni un permiso `write` distinto de `id-token`.
5. `id-token: write` aparece **solo** en los dos jobs `desplegar` (de `cd-staging.yml` y `cd-produccion.yml`), que tienen exactamente `{contents: read, id-token: write}`. `ci.yml`, `bloqueo-linux.yml` y los jobs `construir` no lo tienen.
6. Cada `uses:` que no empieza por `./` está en la lista blanca y usa **exactamente** el par SHA y etiqueta de la tabla de la sección 3.4: `uses: <acción>@<sha> # <etiqueta>` (se lee el texto). Límites: un SHA de 39 caracteres, `@v7`, `@main`, otro SHA o una etiqueta del comentario que no corresponde fallan. La tabla vive en el test como diccionario. Al actualizar una acción, cambian a la vez el test y el workflow, y el revisor lo ve en el diff.
7. Todo `actions/checkout` lleva `persist-credentials: false`.
8. Todo job tiene `runs-on: ubuntu-24.04` y `timeout-minutes` de 20 o menos.
9. Ningún `run:` contiene `${{` con `github.event`, `github.head_ref` o `inputs.`.
10. Ningún workflow contiene `secrets.`, `aws-access-key-id` ni `aws-secret-access-key`.
11. `ci.yml`:
    - `pull_request` hacia `main`, `push` con `branches-ignore: [main]` (sin `tags`) y `workflow_call`;
    - entre sus pasos están `make lint-backend`, `make test-backend`, `make contratos`, `make lint-frontend` y `make test-frontend`;
    - instala con `BLOQUEO=pylock.linux.toml`.
12. `cd-staging.yml`:
    - `push` solo a `main` y `workflow_dispatch`;
    - `ci` usa `./.github/workflows/ci.yml`, `construir` necesita `ci` y `desplegar` necesita `construir`;
    - `desplegar` comprueba `refs/heads/main` **antes** de `configure-aws-credentials`;
    - `role-to-assume` es `${{ vars.AWS_ROL_ARN_STAGING }}`;
    - el script recibe `vars.WEB_BUCKET_STAGING` y `vars.WEB_DISTRIBUCION_STAGING`;
    - ninguna variable `_PRODUCCION` en el archivo;
    - concurrencia `despliegue-web-staging` sin cancelar.
13. `cd-produccion.yml`:
    - `push` solo con `tags: ['v*']` (sin `branches`) y `workflow_dispatch`;
    - los pasos de la regex `v[0-9]+\.[0-9]+\.[0-9]+` y de `merge-base --is-ancestor` van **antes** de `configure-aws-credentials`;
    - `role-to-assume` es `${{ vars.AWS_ROL_ARN_PRODUCCION }}`;
    - ninguna variable `_STAGING`;
    - concurrencia sin cancelar y distinta de la de staging.
14. Los jobs `desplegar` no ejecutan `npm` ni `make`. El build solo ocurre en jobs sin `id-token`.
15. `configure-aws-credentials` lleva `aws-region: eu-south-2` y `role-duration-seconds: 900`. El paso del script lleva `AWS_PERFIL: ""` y `WEB_DIST`.
16. `setup-python` usa `python-version-file: backend/.python-version` y `setup-node` usa `node-version-file: frontend/.nvmrc`. Ningún `python-version:` ni `node-version:` escrito a mano. Caché solo en `ci.yml`.
17. `bloqueo-linux.yml`:
    - `workflow_dispatch` y `push` con exactamente las tres rutas de la sección 3.4;
    - `permissions: contents: read`;
    - ejecuta `make bloquear BLOQUEO=pylock.linux.toml`;
    - sube `backend/pylock.linux.toml` como artefacto.

**`test_ci_politicas_github.py`**
1. Cada confianza:
   - una sola sentencia `Allow`;
   - `Principal.Federated` exacto al proveedor de la cuenta `211107604348`;
   - `Action` exactamente `sts:AssumeRoleWithWebIdentity`;
   - `StringEquals` con `aud` = `sts.amazonaws.com`.
   - Límites: sin `aud`, `aud` con comodín o `ForAnyValue` fallan.
2. **Staging:** `sub` en `StringEquals`, exactamente `repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/heads/main`, y ningún `StringLike`. Límites: `refs/heads/*`, otro repositorio, mayúsculas distintas, el formato sin ID, otro ID de repositorio u otro ID de cuenta, `environment` y `pull_request`.
3. **Producción:** `sub` en `StringLike`, exactamente `repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/tags/v*`.
   - Es el **único** comodín de las dos confianzas: un `*` o un `?` en cualquier otro sitio falla.
   - El `sub` no está además en `StringEquals`.
   - Límites: `refs/tags/*`, `refs/*`, `repo:daniel-paredes-tech@257599433/*`, el formato sin ID, otro ID de repositorio u otro ID de cuenta y `...:environment:produccion` fallan.
4. Ninguna confianza nombra `environment:`.
5. Permisos:
   - ni `*` ni `?` en `Action` ni en `Resource`;
   - acciones dentro de `{s3:ListBucket, s3:PutObject, s3:DeleteObject, cloudfront:CreateInvalidation, cloudfront:GetDistribution}`;
   - `ListBucket` sobre el ARN del bucket, `Put` y `Delete` sobre `bucket/*`, y CloudFront sobre un único ARN de distribución.
6. **Aislamiento:**
   - producción solo nombra `finanzas-web-79d2d087` y `E11JG4XWC1ZG0Q`, y coincide con `infra/politicas/finanzas-web-bucket/politica.json` y `infra/cloudfront/distribucion.json`;
   - staging solo nombra su bucket (`finanzas-web-staging-[0-9a-f]{8}`) y su distribución;
   - ninguno nombra los recursos del otro.
7. Política del bucket de staging: solo `s3:GetObject` sobre `bucket/*`, para `cloudfront.amazonaws.com`, con `AWS:SourceArn` igual a la distribución de los permisos de staging.
8. `distribucion-staging.json`:
   - el origen es `<bucket de staging>.s3.eu-south-2.amazonaws.com`;
   - `ResponseHeadersPolicyId` y `CachePolicyId` son iguales a los de producción;
   - `PriceClass_100`, `redirect-to-https`, solo `GET`/`HEAD`, logs desactivados;
   - `CallerReference` y `OriginAccessControlId` distintos de los de producción;
   - etiquetas `Proyecto=finanzas-app`, `Etapa=v2-02`, `Contexto=web` y `GestionadoPor=cli`.
9. `test_sin_marcadores`: ningún archivo de `infra/` contiene `<ID_OAC_STAGING>`, `<ID_DISTRIBUCION_STAGING>` ni `<DOMINIO_STAGING>`. **En rojo hasta el paso 4.**
10. Todos los JSON de `infra/` se pueden leer.

**`test_ci_cors.py`**
1. `infra/s3/importaciones/cors.json` y `tickets/cors.json`:
   - `AllowedOrigins` exactamente `[producción, staging]`;
   - sin `localhost` ni `*`;
   - `AllowedMethods == ["POST"]`, `AllowedHeaders == ["*"]` y `MaxAgeSeconds == 3000`.
2. `infra/apigateway/cors.json`, igual al estado real del 14/12/2026 salvo el origen nuevo:
   - los mismos orígenes;
   - `AllowHeaders` exactamente `authorization`, `content-type`, `idempotency-key` e `if-match`;
   - `AllowMethods` exactamente `GET`, `POST`, `PUT` y `DELETE`;
   - `ExposeHeaders` exactamente `etag` y `location`;
   - `MaxAge` 300;
   - sin `*` en orígenes.
3. El origen de staging es `https://<dominio>.cloudfront.net`, sin barra final.
4. `cors-desarrollo.sh` con un `aws` falso en el `PATH` (guarda sus argumentos y los archivos `file://` que recibe):
   - `desactivar` envía a la API y a los dos buckets exactamente los orígenes del repositorio (**staging incluido**);
   - `activar` añade `http://localhost:5173` sin perder ninguno;
   - un argumento inválido da código 2 y ninguna llamada.

**`test_ci_deploy_frontend.py`** (se ejecuta `bash scripts/deploy-frontend.sh` con `subprocess`, un `PATH` con `aws` y `npm` falsos en `tmp_path` y un entorno limpio)
1. Con `WEB_BUCKET`, `WEB_DISTRIBUCION`, `WEB_DIST` (un `tmp_path` con `index.html` y `assets/x.js`) y `AWS_PERFIL=""`:
   - ninguna llamada a `list-buckets`, `list-distributions`, `apigatewayv2` ni `cognito-idp`;
   - ningún `--profile`;
   - `npm` no se ejecuta;
   - orden exacto: `s3 sync` de assets con `immutable`, `s3 cp` de `index.html` con `no-cache`, `s3 sync --delete` y `create-invalidation` con `/` e `/index.html` sobre la distribución dada.
2. Solo una de `WEB_BUCKET` o `WEB_DISTRIBUCION`: código distinto de 0 y ninguna llamada.
3. Valores inválidos, con código distinto de 0 antes de cualquier llamada:
   - `otro-bucket`;
   - `finanzas-web-79d2d087/x`;
   - `finanzas-web-79d2d087;ls`;
   - un bucket con espacio o con salto de línea;
   - una distribución en minúsculas;
   - `E11JG4XWC1ZG0Q ` (con espacio).
4. `WEB_DIST` sin `index.html`, sin `assets/` o que no existe: error y ninguna subida.
5. Modo local: `list-buckets` devuelve `finanzas-web-79d2d087 finanzas-web-staging-1a2b3c4d`. El script elige `finanzas-web-79d2d087` y todas las llamadas llevan `--profile finanzas`.
6. Modo local con dos buckets de producción (`finanzas-web-79d2d087 finanzas-web-0badc0de`): error "hay 2".
7. `VITE_*` a medias sin `WEB_DIST`: error antes de construir. Con las tres, el `npm` falso registra que las recibió y no se llama a `config-frontend.sh`. Aquí no se comprueba el código de salida.

**`test_ci_versiones.py`**
1. `backend/.python-version` es `3.13`, y coincide con `PYTHON ?= python3.13`, `requires-python >=3.13`, ruff `py313` y mypy `3.13`.
2. `frontend/.nvmrc` es un entero (la versión mayor) que cumple `engines.node` (`>=24`).
3. **Paridad de los bloqueos:** existe `backend/pylock.linux.toml` y fija los mismos nombres y versiones que `pylock.toml`.
   - Si una dependencia es solo de una plataforma, va en una lista de excepciones **explícita** dentro del test (empieza vacía).
   - Cada paquete del bloqueo de Linux tiene una rueda `py3-none-any` o `manylinux...x86_64` con `sha256`, y ninguna `macosx`.
   - **En rojo hasta que el usuario commitee el artefacto (paso 4).**

## 7. Recursos de AWS (paso 4, hilo principal con confirmación)
Todos con `--profile finanzas`. Etiquetas: `Proyecto=finanzas-app`, `Etapa=v2-02`, `Contexto=web` y `GestionadoPor=cli`. Región `eu-south-2` (CloudFront e IAM son globales).

| # | Recurso | Comando (resumen) | JSON |
|---|---|---|---|
| 1 | Proveedor OIDC `token.actions.githubusercontent.com` | `aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com --tags ...` (la huella ya no es obligatoria). Comprobado el 14/12/2026: **no existe ninguno**, así que se crea. | no |
| 2 | Bucket `finanzas-web-staging-<sufijo>` | `s3api create-bucket` (`LocationConstraint=eu-south-2`, `--object-ownership BucketOwnerEnforced`), `put-public-access-block` (las 4 a `true`), `put-bucket-tagging` y `get-bucket-encryption` (SSE-S3) | no |
| 3 | OAC `finanzas-web-staging-oac` (los OAC no admiten etiquetas) | `cloudfront create-origin-access-control --origin-access-control-config file://infra/cloudfront/oac-staging.json` → sustituir `<ID_OAC_STAGING>` | `infra/cloudfront/oac-staging.json` |
| 4 | Distribución de staging | `cloudfront create-distribution-with-tags --distribution-config-with-tags file://infra/cloudfront/distribucion-staging.json` → sustituir `<ID_DISTRIBUCION_STAGING>` y `<DOMINIO_STAGING>`; esperar a `Deployed` | `infra/cloudfront/distribucion-staging.json` |
| 5 | Política del bucket de staging | `accessanalyzer validate-policy --policy-type RESOURCE_POLICY --validate-policy-resource-type AWS::S3::Bucket`, `s3api put-bucket-policy` y `get-bucket-policy-status` (`IsPublic: false`) | `infra/politicas/finanzas-web-staging-bucket/politica.json` |
| 6 | Rol `finanzas-github-staging` y `finanzas-github-staging-despliegue` | `accessanalyzer validate-policy` (confianza con `AWS::IAM::AssumeRolePolicyDocument`; permisos con `IDENTITY_POLICY`), `iam create-role --max-session-duration 3600 --tags ...` y `iam put-role-policy` | `infra/politicas/finanzas-github-staging/` |
| 7 | Rol `finanzas-github-produccion` y `finanzas-github-produccion-despliegue` | igual. Access Analyzer puede avisar del `StringLike`; está justificado en el ADR 0032 | `infra/politicas/finanzas-github-produccion/` |
| 8 | CORS de la API (añadir staging sin perder el resto) | `apigatewayv2 get-api --query CorsConfiguration` (comparar), `update-api --api-id z95mnpns7e --cors-configuration file://infra/apigateway/cors.json` (configuración **completa**) y `get-api` | `infra/apigateway/cors.json` |
| 9 | CORS de los buckets (añadir staging sin perder el resto) | para cada bucket (`finanzas-importaciones-48109cfd` y `finanzas-tickets-340cec2e`): `s3api get-bucket-cors` (comparar), `put-bucket-cors --cors-configuration file://infra/s3/<carpeta>/cors.json` (reglas **completas**) y `get-bucket-cors` | `infra/s3/*/cors.json` |

Comprobaciones de solo lectura:
- `iam simulate-principal-policy` de cada rol: puede invalidar su distribución y no la otra, y puede escribir en su bucket y no en el otro.
- `curl -I` a la web de staging: cabeceras y 403 en un archivo que no existe.

## 8. Lo que hace el usuario en GitHub (paso 4)
1. **Variables del repositorio** de la sección 3.6. Ningún secreto.
2. **Settings → Actions → General:**
   - token con permisos de solo lectura;
   - sin "Allow GitHub Actions to create and approve pull requests";
   - acciones permitidas: solo `actions/*`, `aws-actions/configure-aws-credentials` y, desde el mantenimiento 07, `hashicorp/setup-terraform`. Una acción fuera de esta lista impide arrancar el workflow entero (`Startup failure`).
3. **2FA** activado en la cuenta de GitHub. Ningún colaborador con escritura.
4. Tras el primer push de la rama: descargar el artefacto `pylock-linux` de `bloqueo-linux.yml`, revisarlo y commitearlo como `backend/pylock.linux.toml`.
5. Tras la fusión (paso 9), en Git: etiqueta `v1.0.0` sobre el commit de fusión en `main` y push de la etiqueta. Tiene que ser **después** de la fusión, porque una etiqueta sobre un commit sin `cd-produccion.yml` no dispara nada.
6. Antes de cada versión, comprobar que no hay etiquetas `v*` inesperadas (`git ls-remote --tags origin`).

## 9. Prueba de extremo a extremo y vuelta atrás
**Parte A (paso 5, antes de fusionar):**
1. `bloqueo-linux.yml` en verde y su artefacto commiteado. Después, el PR de `mejoras/02-cicd` tiene `ci / backend` y `ci / frontend` en verde. Anotar los minutos reales.
2. En una rama temporal del usuario, un test roto da el CI en rojo y no se fusiona. Después se borra la rama.
3. Despliegue local a staging con `finanzas-admin`: `WEB_BUCKET=... WEB_DISTRIBUCION=... scripts/deploy-frontend.sh`.
   - `curl -I` muestra las mismas cabeceras que producción.
   - Entrar en staging con la cuenta del propietario y ver Inicio y Resumen (solo lectura).
4. Preflight de CORS con `curl -X OPTIONS -H "Origin: https://<dominio staging>"`:
   - contra la API: `access-control-allow-origin` es staging;
   - contra los dos buckets: `POST` permitido;
   - con un origen inventado: sin cabecera.
5. `scripts/cors-desarrollo.sh activar` y `desactivar`: staging sigue en los tres sitios.

**Parte B (paso 9, después de fusionar; la mejora se cierra al terminarla):**
1. La fusión dispara `cd-staging.yml`: CI, construir y desplegar en verde. Staging sirve un `index.html` nuevo.
2. **Barreras de OIDC.** Rama temporal `prueba/oidc` con un workflow de un solo uso, que escribe el implementador y no se fusiona nunca: un job con `id-token: write`, sin comprobaciones de la ref, que intenta asumir los dos roles.
   - Resultado esperado: `AccessDenied` de STS en los dos, porque el `sub` es `ref:refs/heads/prueba/oidc`.
   - Se comprueba en CloudTrail (`lookup-events` de `AssumeRoleWithWebIdentity`, solo lectura) y se borra la rama.
3. `cd-produccion.yml` lanzado a mano desde `main`: falla en el paso de la ref, antes de pedir credenciales. Aunque llegara a pedirlas, el `sub` `ref:refs/heads/main` no encaja con el rol de producción.
4. Etiqueta `v1.0.0`: `cd-produccion.yml` en verde. Producción sirve **el mismo nombre de asset** que staging, porque el build es determinista y la configuración es la misma.
5. Repetir el despliegue de `v1.0.0` (idempotente): mismo resultado, una invalidación más.
6. **Vuelta atrás:** Actions → `cd-produccion` → *Run workflow* → *Use workflow from* → etiqueta anterior.
   - Reconstruye y sube esa versión con su script y su workflow.
   - Se ensaya ahora con `v1.0.0` y de verdad en la mejora 03 (`v2.0.0` → `v1.0.0`).
   - **Plan B sin GitHub:** el usuario cambia a la etiqueta en su copia y el hilo principal ejecuta `WEB_BUCKET=finanzas-web-79d2d087 WEB_DISTRIBUCION=E11JG4XWC1ZG0Q scripts/deploy-frontend.sh` con `finanzas-admin`.
   - Volver atrás la web es seguro mientras la API `/v1` siga siendo compatible con lo anterior.

## 10. Terminado cuando
- `make lint test contratos` en verde en local y en el CI, `test_sin_marcadores` y la paridad de los bloqueos incluidos.
- Partes A y B de la sección 9 superadas, con la evidencia en `docs/estado.md`.
- Recursos en `docs/registro-recursos.md` y comandos en `docs/comandos/mejora-02.sh`, sin secretos.
- `revisor` con `Veredicto: SIN BLOQUEANTES`.
- `docs/uso.md` con "Publicar una versión" y "Volver atrás".
- `v1.0.0` desplegada en producción desde GitHub.

## 11. Riesgos y fuera de alcance
- **Riesgos** (detalle en los ADRs 0032 y 0033):
  - con permiso de push se puede crear una etiqueta `v*` en cualquier commit y obtener el rol de producción (sin rulesets en Free; se mitiga con 2FA y un solo colaborador);
  - una cuenta de GitHub comprometida puede publicar JavaScript en producción;
  - staging escribe datos reales;
  - `pip lock` es experimental y hay dos bloqueos que mantener;
  - los SHA de las acciones se actualizan a mano.
- **Fuera de alcance:**
  - CD de las Lambdas;
  - Dependabot o Renovate;
  - `shellcheck` y `scripts/probar-hooks-agentes.sh` en el CI;
  - entornos de vista previa por PR;
  - distintivo de staging (mejora 03);
  - borrar staging al terminar el proyecto (procedimiento en el ADR 0033).

## 12. Mejoras tras la revisión (14/12/2026)
Se aplican en esta ronda:
1. `AWS_PERFIL` solo puede ser `finanzas` o vacío, y vacío solo con `GITHUB_ACTIONS=true`.
2. Validación de los `VITE_*` en `construir`, antes del build.
3. Ningún `${{` dentro de `run:`.
4. `package-manager-cache: false` en `construir`, y `download-artifact` solo con `name` y `path`.
5. `scripts/cors-desarrollo.sh` lee el estado real y aborta si algo distinto de los orígenes difiere de `infra/`.
6. Los valores vacíos cuentan como inválidos.
7. Paridad de hashes de las ruedas comunes entre `pylock.toml` y `pylock.linux.toml`.
8. Subir los archivos sueltos de `dist/` (por ejemplo, `ejemplo-importacion.csv`, que hoy da error también en producción) con `no-cache`, antes de `index.html`.
9. Riesgo de orden de publicación en staging: documentado, sin cambio de código (ADR 0033, Consecuencias; sección 3.4).

## 13. Correcciones de la parte B (14/12/2026)
1. **Formato del `sub`.** GitHub incluye los ID inmutables de la cuenta y del repositorio: `repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:...`. La confianza de los dos roles, sus JSON de `infra/` y los tests pasan a ese formato, y un test rechaza el formato sin ID (ADR 0032, "Corrección").
2. **Variables con salto de línea.** `WEB_BUCKET_STAGING` se guardó en GitHub con un salto de línea final y `deploy-frontend.sh` la rechazó antes de llamar a AWS. Al crear o editar una variable, escribir el valor sin pulsar Enter.
3. **Pasos de la parte B no ejecutados, aceptados por el usuario (14/12/2026).** Lanzar workflows a mano es del usuario y prefirió no hacerlo:
   - Paso 3 (`cd-produccion` desde `main`): lo cubren el paso que exige `refs/tags/vN.N.N` y la confianza `StringLike ...:ref:refs/tags/v*`, que excluye cualquier rama por construcción (`prueba/oidc` recibió `AccessDenied` en los dos roles).
   - Pasos 5 y 6 (repetir `v1.0.0` y ensayar la vuelta atrás con *Run workflow*): la idempotencia se vio en staging, desplegado tres veces con el mismo build. La vuelta atrás desde una etiqueta **no se ha ejecutado todavía**: queda como primera prueba de la mejora 03 (`v2.0.0` → `v1.0.0`).
