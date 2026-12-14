# 0032: CI/CD con GitHub Actions y OIDC

- **Estado:** aceptada (mejora 02)
- **Fecha:** 14/12/2026
- **Decidida por:** el usuario (CI de todo y CD solo de la web; staging al fusionar en `main` y producción con una etiqueta `vX.Y.Z`; OIDC sin claves; un rol por entorno; repositorio privado con GitHub Free y confianza por ref, D1-C; segundo bloqueo para Linux, D2-A), con el diseño propuesto por el `arquitecto`. Plan: `docs/v2/02-cicd.md`.
- **Modifica:**
  - ADR 0014, punto 7: el despliegue ya no lo hace solo la identidad humana, también un rol por entorno desde GitHub.
  - ADR 0010, consecuencia "un CI en Linux necesitaría su propio bloqueo": resuelta con `pylock.linux.toml`.
- **Corrección (14/12/2026, parte B de la prueba):** GitHub envía el `sub` con los ID inmutables de la cuenta y del repositorio (`repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:...`), no solo con los nombres. Con el formato sin ID, STS devolvía `AccessDenied` (visto en CloudTrail) y se cambió la confianza de los dos roles. Es más seguro: si el repositorio se borrara y alguien creara otro con el mismo nombre, sus ID no encajarían. Los ID no son secretos. Comprobado el 14/12/2026 en los dos roles: staging al fusionar el PR #17 y producción con `v1.0.0` (CloudTrail, `ref:refs/tags/v1.0.0`).

## Contexto
Hasta ahora, los tests se ejecutan solo en el equipo del usuario, y la web la despliega a mano `scripts/deploy-frontend.sh` con `finanzas-admin`. La versión 2 cambia la interfaz de una app con datos y personas reales, así que hace falta:
- que nada llegue a `main` sin pasar `make lint test contratos`;
- publicar sin cortar el uso;
- poder volver a la versión anterior en minutos.

Condiciones:
- plan gratuito de AWS, sin servicios prohibidos;
- todo con la AWS CLI (ADR 0028);
- **sin claves de acceso de larga duración**;
- mínimo privilegio con ARNs concretos.

El repositorio es **privado** y la cuenta es **GitHub Free**. En esa combinación no hay entornos de GitHub, ni reglas de despliegue, ni rulesets, ni protección de ramas. Además, `backend/pylock.toml` solo tiene ruedas de macOS arm64 y no se puede instalar en un runner Linux.

## Decisión
1. **GitHub Actions con cuatro workflows:**
   - `ci.yml`: en cada push a una rama que no es `main` y en cada PR hacia `main`; también se puede reutilizar (`workflow_call`).
   - `cd-staging.yml`: al fusionar en `main`.
   - `cd-produccion.yml`: con una etiqueta `v*`, o a mano sobre una etiqueta para volver atrás.
   - `bloqueo-linux.yml`: genera el bloqueo de Linux.

   Los dos CD reutilizan el CI antes de desplegar. Las Lambdas siguen desplegándose a mano.
2. **Credenciales por OIDC, con la confianza por ref** (sin entornos de GitHub):
   - Proveedor `token.actions.githubusercontent.com`, audiencia `sts.amazonaws.com`.
   - `finanzas-github-staging`: `aud` y `sub` con `StringEquals`. El `sub` es exactamente `repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/heads/main`.
   - `finanzas-github-produccion`: `aud` con `StringEquals` y `sub` con `StringLike` `repo:daniel-paredes-tech@257599433/finanzas-app@1478602538:ref:refs/tags/v*`.
   - **Ese es el único comodín, y está justificado:** el `sub` lleva la etiqueta exacta (`refs/tags/v1.0.0`) y cada versión es una etiqueta nueva. Sin comodín, habría que cambiar la confianza en cada versión. El `*` de IAM admite cualquier texto, así que el workflow exige además el formato `vN.N.N`.
   - **Ningún job declara `environment`:** con él, el `sub` pasaría a ser `environment:<nombre>` y no encajaría.
   - **Qué impide que una rama asuma un rol:**
     - el `sub` de un push o de un `workflow_dispatch` desde una rama es `ref:refs/heads/<rama>`;
     - el de un PR es `pull_request`;
     - los PR de forks no reciben token.
     
     IAM los rechaza todos.
3. **Cada rol, solo su bucket y su distribución:**
   - `s3:ListBucket` sobre el bucket;
   - `s3:PutObject` y `s3:DeleteObject` sobre `bucket/*`;
   - `cloudfront:CreateInvalidation` y `cloudfront:GetDistribution` sobre su distribución.

   Ningún `*`. Sesiones de 900 s con nombre `github-<run_id>`. Políticas en `infra/politicas/finanzas-github-*/`, validadas con Access Analyzer.
4. **`id-token: write` solo en los jobs `desplegar`.** Antes de `configure-aws-credentials`, esos jobs comprueban la ref:
   - `refs/heads/main` en staging;
   - `refs/tags/vN.N.N` en producción, y además que el commit está en `main` (`git merge-base --is-ancestor`).
5. **El build no convive con las credenciales:**
   - un job `construir`, sin `id-token`, compila la web y la pasa como artefacto (1 día);
   - `desplegar` no ejecuta `npm`.
6. **`scripts/deploy-frontend.sh` recibe el destino por variables** (`WEB_BUCKET`, `WEB_DISTRIBUCION`, `WEB_DIST`, `AWS_PERFIL`) y las valida antes de llamar a AWS. Así el rol no necesita `ListBuckets` ni `ListDistributions`.
   - En local, sin variables, se comporta como hoy y elige el bucket de producción con `^finanzas-web-[0-9a-f]{8}$`.
   - Los nombres de las variables quedan fijos desde `v1.0.0`.
7. **Todas las variables son del repositorio, ninguna es un secreto** (son IDs públicos):
   - `VITE_API_URL`, `VITE_COGNITO_USER_POOL_ID` y `VITE_COGNITO_CLIENTE_ID`;
   - `AWS_ROL_ARN_STAGING` y `AWS_ROL_ARN_PRODUCCION`;
   - `WEB_BUCKET_STAGING` y `WEB_BUCKET_PRODUCCION`;
   - `WEB_DISTRIBUCION_STAGING` y `WEB_DISTRIBUCION_PRODUCCION`.

   Cada workflow de CD solo nombra las de su entorno.
8. **Endurecimiento de los workflows:**
   - acciones de terceros fijadas por SHA de 40 caracteres, con una lista blanca corta;
   - `permissions: {}` arriba, y en cada job solo lo que usa;
   - `persist-credentials: false`;
   - sin `pull_request_target` ni `workflow_run`;
   - ninguna expresión del evento dentro de `run:`;
   - `runs-on: ubuntu-24.04` fijo y `timeout-minutes` en cada job;
   - concurrencia distinta y sin cancelar para cada despliegue.

   Los vigilan tests en `backend/tests/contratos/test_ci_*.py` (`make contratos`).
9. **Versiones sacadas del repositorio:** `backend/.python-version` (`3.13`) y `frontend/.nvmrc`, con tests que las comparan con `Makefile`, `pyproject.toml` y `engines`. El CI del backend no tiene credenciales (ADR 0031, punto 8).
10. **Segundo bloqueo, `backend/pylock.linux.toml`** (D2-A):
    - lo genera `bloqueo-linux.yml` (`workflow_dispatch` y `push` cuando cambian `pyproject.toml`, `requirements-pip.txt` o el propio workflow; solo `contents: read`) con `make bloquear BLOQUEO=pylock.linux.toml`, y lo deja como artefacto;
    - el usuario lo revisa y lo commitea;
    - un test exige que fije los mismos paquetes y versiones que `pylock.toml`, con hashes y sin ruedas de macOS;
    - el CI instala con `make instalar-backend BLOQUEO=pylock.linux.toml`.
11. **Volver atrás** es lanzar `cd-produccion` a mano sobre la etiqueta anterior.

## Alternativas descartadas
- **Claves de acceso de un usuario IAM en los secretos de GitHub:** no caducan, hay que rotarlas, y si se filtran sirven desde cualquier sitio.
- **Un solo rol para los dos entornos:** un error en una condición daría a staging acceso a producción.
- **A, hacer público el repositorio, o B, pasar a GitHub Pro**, para tener entornos con reglas de despliegue (`staging` solo desde `main` y `produccion` solo con etiquetas `v*`), rulesets de etiquetas y una confianza por entorno con `StringEquals` y sin comodín. Habría dos barreras (GitHub e IAM) en lugar de una. El usuario prefiere mantenerlo privado y en Free por ahora.
  - **Qué cambiaría si algún día pasa a público o a Pro**, con una enmienda de este ADR:
    - crear los entornos y sus reglas, y un ruleset de etiquetas `v*`;
    - cambiar el `sub` de las dos confianzas a `environment:staging` y `environment:produccion`;
    - añadir `environment:` a los jobs `desplegar`;
    - mover las variables de cada entorno dentro de él;
    - ajustar los tests de `sub` y de `environment`.
  - Si fuera público, los minutos de Actions también serían gratis.
- **Personalizar la plantilla del `sub`** (API de GitHub): una configuración invisible del repositorio, y en Free no aporta lo que aportan los entornos.
- **El CI del backend en un runner macOS con el bloqueo actual:** en un repositorio privado, cada minuto de macOS cuenta por 10.
- **Pasar a `uv` con un bloqueo universal:** cambia la herramienta de todo el backend y el ADR 0010. Es un bloque de trabajo propio.
- **CodePipeline y CodeBuild:** coste fuera de la capa gratuita, y el código y las revisiones ya viven en GitHub.
- **Amplify Hosting:** excluido por `docs/arquitectura.md` y el ADR 0014.
- **CD también de las Lambdas:** el usuario lo dejó fuera.
- **Construir y desplegar en el mismo job:** el código de terceros del build compartiría máquina con las credenciales.
- **Encadenar con `workflow_run`:** tiene trampas de seguridad conocidas. `workflow_call` es más simple y explícito.
- **`actionlint`:** no está instalado y sería otra dependencia. Los tests en Python comprueban justo las reglas de este proyecto.

## Consecuencias
- **Riesgo aceptado (D1-C): sin rulesets, quien tenga permiso de push puede crear una etiqueta `v*` sobre cualquier commit**, incluido uno de una rama con un workflow cambiado, y obtener el rol de producción. La comprobación de la ref y de `main` no lo impide, porque está en el mismo workflow que se puede cambiar.
  - Hoy solo el usuario tiene escritura.
  - Mitigaciones: **2FA** en GitHub, ningún colaborador con escritura, y revisar las etiquetas remotas antes de cada versión.
  - Lo mismo vale para staging con un push directo a `main` (no hay protección de ramas).
- **Riesgo aceptado:** quien controle la cuenta de GitHub del usuario puede publicar JavaScript en producción, y con él leer los tokens de quien entre. Antes, eso exigía la sesión de `aws login`. Mismas mitigaciones, más las acciones fijadas por SHA.
- **Una etiqueta sobre un commit sin `cd-produccion.yml` no despliega nada.** `v1.0.0` va sobre la fusión de esta mejora en `main`, con la interfaz de hoy. Antes de `v1.0.0`, el plan B es el despliegue local.
- **Volver atrás ejecuta el workflow y el script de la etiqueta antigua.** Sus variables tienen que seguir siendo compatibles, y la web antigua debe funcionar con la API nueva (contrato `/v1` compatible, CLAUDE.md 3.4).
- **Hay dos bloqueos que mantener:** cambiar una dependencia es `make bloquear` en local más el artefacto de `bloqueo-linux.yml`. El test de paridad lo recuerda. `pip lock` sigue siendo experimental (ADR 0010).
- Los SHA de las acciones se actualizan a mano (sin Dependabot por ahora). Cada actualización pasa por un PR y el `revisor`.
- **Minutos de Actions:** unos 300 al mes estimados, de los 2.000 gratuitos de Free. Se miden en la prueba. En AWS no hay coste apreciable.
- La parte de la prueba de extremo a extremo que necesita los workflows en `main` se hace después de fusionar, como excepción aprobada al bucle del ADR 0031. La mejora se cierra al terminarla.
- Nuevos recursos en el registro: el proveedor OIDC, los dos roles y sus políticas en línea.
