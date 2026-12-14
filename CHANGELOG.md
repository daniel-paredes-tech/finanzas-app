# Cambios

Todos los cambios notables de finanzas-app. Formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones [SemVer](https://semver.org/lang/es/). Fechas en formato europeo.

## [Sin publicar]

### Añadido
- (14/12/2026, mejora 01, ADR 0031) Cinco agentes de trabajo (`arquitecto`, `tester`, `implementador`, `revisor` y `documentador`), cada uno con sus propios hooks: solo escribe en sus carpetas, solo ejecuta los comandos de su lista blanca, el implementador no puede entregar con lint o tests en rojo, el revisor no puede entregar sin veredicto y nadie puede escribir secretos.
- `scripts/probar-hooks-agentes.sh`: prueba el harness sin Claude (hooks de los agentes y guardián de comandos). 260/260 en verde al cerrar la mejora (14/12/2026); el total crece con cada ADR y documento.

### Cambiado
- `make lint` y `make test` se dividen en `lint-backend`, `lint-frontend`, `test-backend` y `test-frontend`, para que cada agente ejecute solo la parte que toca.
- El `revisor` sustituye a `revisor-arquitectura` y `revisor-seguridad`. `/cerrar-etapa` usa `revisor` y `documentador`.
- El guardián de comandos y `.claude/settings.json` son más estrictos: Git de lectura con lista blanca de opciones por subcomando, reglas exactas de `make`, el harness (`.claude/`) no se puede editar con Edit o Write (`deny`) ni desde ningún agente; desde Bash, el guardián frena los errores habituales (ver los riesgos del ADR 0031). El tester tampoco toca la configuración de las herramientas.

### Seguridad
- Los tests del backend y `scripts/empaquetar-lambda.sh` ya no pueden usar credenciales reales de AWS (`backend/tests/conftest.py` y la prueba de humo de `scripts/empaquetar-lambda.sh`).
- `Read` no puede abrir `~/.aws` ni `~/.ssh`.
