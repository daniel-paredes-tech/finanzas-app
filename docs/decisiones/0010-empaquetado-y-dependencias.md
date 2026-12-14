# 0010: Empaquetado y dependencias de las Lambdas

- **Estado:** aceptada
- **Fecha:** 2026-12-03
- **Modificada por el ADR 0032** (14/12/2026): la consecuencia "un CI en Linux necesitaría su propio bloqueo" se resuelve con un segundo bloqueo, `backend/pylock.linux.toml`, generado por el workflow `bloqueo-linux.yml` y vigilado por un test que exige las mismas versiones que `pylock.toml`.

## Contexto
La etapa 2 despliega la primera Lambda (`finanzas-transacciones-api`). Hay que decidir:
- Cómo llegan a la Lambda sus dependencias (boto3 y Powertools) y qué va en el zip.
- En qué arquitectura de procesador se ejecuta.
- Cómo se fijan las dependencias del entorno de desarrollo, que se ejecuta con credenciales de administrador (`finanzas-admin`): un paquete alterado en PyPI tendría acceso a la cuenta. Lo señaló la revisión de seguridad de la etapa 1 (R4).

## Decisión
1. **Powertools, desde la capa gestionada por AWS**, en la versión 3.41.0:
   - Capa `arn:aws:lambda:eu-south-2:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44`.
   - Se toma del parámetro público de SSM `/aws/service/powertools/python/arm64/python3.13/3.41.0`.
   - La variante "with extra dependencies" incluye `aws-xray-sdk`.
2. **boto3, el del runtime** `python3.13`. No se empaqueta.
3. **El zip lleva solo nuestro código**: `compartido/` y el contexto (`scripts/empaquetar-lambda.sh`, `make empaquetar`). Pesa unos pocos KB y no lleva tests, migraciones ni otros contextos.
4. **El zip es reproducible**: archivos en orden fijo, la misma fecha en todos, permisos fijos y sin atributos extra. El mismo código da el mismo SHA-256, así que ni Lambda (`CodeSha256`) ni Terraform ven un cambio que no existe.
5. **Prueba de humo al empaquetar**: el script importa el handler desde el zip descomprimido, con las mismas versiones de bibliotecas que el runtime y la capa.
6. **arm64** (Graviton): ADR 0003 y `docs/arquitectura.md`.
7. **Desarrollo con versiones y hashes bloqueados**:
   - `backend/pylock.toml` (PEP 751), generado con `pip lock` (`make bloquear`) e instalado con `pip install -r pylock.toml` (`make instalar`).
   - pip comprueba el SHA-256 de cada paquete y rechaza uno alterado; se comprobó a propósito con un hash cambiado.
   - `pip` queda fijado **y con su hash** en `backend/requirements-pip.txt` (`--require-hashes`), contrastado con el que publica PyPI: era lo único que se instalaba sin comprobar (revisión de seguridad de la etapa 2).
   - **Powertools va fijado en desarrollo a la misma versión que la capa**: los tests prueban exactamente lo que se ejecutará.

## Alternativas descartadas
- **Empaquetar Powertools en el zip** (o en una capa propia): habría que construirlo para arm64 y mantener la capa. La capa gestionada es gratuita, la publica AWS para cada región y arquitectura, y su versión se fija por ARN.
- **Fijar boto3 en el zip**: el runtime ya lo trae y se actualiza con parches de seguridad. Fijarlo daría un zip de varios MB por algo que solo hace falta si se usa una API muy reciente.
- **x86_64**: más caro por ms y sin ninguna ventaja aquí, porque no hay dependencias nativas.
- **`pip-tools` (`pip-compile --generate-hashes`)**: maduro, pero no lee los grupos de dependencias de `pyproject.toml` (PEP 735). Habría que duplicar la lista en un `requirements-dev.in`.
- **`uv lock`**: muy rápido y lee los grupos, pero exige instalar otra herramienta en el sistema.
- **Sin archivo de bloqueo** (solo `==` en las dependencias directas): las transitivas pueden cambiar entre dos `make instalar`, y nada comprueba que el paquete descargado sea el esperado.

## Consecuencias
- **`pip lock` y la instalación desde `pylock.toml` son experimentales en pip.** Por eso pip va fijado; si una versión futura los cambia o los quita, la alternativa es `pip-tools` con un archivo `.in`.
- **El bloqueo vale para macOS arm64 y Python 3.13** (el equipo de desarrollo). Un CI en Linux necesitaría su propio bloqueo; las Lambdas no lo usan.
- **Al cambiar de versión de Powertools hay que tocar tres cosas a la vez**: el ARN de la capa en la función, el `==` de `pyproject.toml` y `make bloquear`.
- **La versión de boto3 del runtime no la controlamos.** La Lambda la registra en cada arranque en frío (log "Arranque en frío"). El 2026-12-03 era la 1.42.97, por detrás de la de desarrollo (1.44.16). Se alineó desarrollo con el runtime: si desarrollo va por delante, los tests podrían usar una API que la Lambda no tiene. Si AWS actualiza el runtime, se actualiza el `==` y se ejecuta `make bloquear`.
- **Cada contexto se empaqueta por separado** (`CONTEXTO=...`). Las Lambdas de un mismo contexto comparten zip y se distinguen por el handler.
