# PR: mejora 04, actualización v2.1

**Título:** feat(arquitectura): fitness functions en CI, auditoría de buenas prácticas y correcciones de la v2.1

## Qué cambia
Mejora 04 de la versión 2 (ADR 0035). La API sigue en `/v1` y no cambia de forma incompatible; no hay cambios de frontend.
- **Auditoría de buenas prácticas** (`docs/v2/04-auditoria.md`): 12 principios valorados con evidencia comprobable (marco Well-Architected y Serverless Lens), 25 hallazgos y 0 bloqueantes. Al cierre: 9 principios cumplen y 3 quedan en parcial aceptado (P4, P8 y P9).
- **Arreglado crear un presupuesto desde la web** (H-01): el CORS de la API no admitía `If-None-Match`.
- **20 fitness functions** en `backend/tests/arquitectura/`, dentro de `make test` y del CI; `test_reglas_de_capas.py` se ha movido ahí.
- **Logs sin mensajes de excepción** (H-09, H-10): `compartido/errores_en_logs.py` con `resumen_del_error` en los 7 sitios que usaban `logger.exception`, y `log_event=False` explícito en los 7 handlers de API.
- `dia_de_la_invocacion` pasa de `recurrentes/entrada/ejecutor.py` al dominio (`recurrentes/dominio/calendario.py`), con tests sin mocks (H-06).
- Métrica `CupoAgotado` (dimensión `tipo`, sin `sub`) en el 429 del cupo diario (H-17).
- Job `harness` en el CI, que ejecuta `scripts/probar-hooks-agentes.sh` (H-13).
- `scripts/comprobar-deriva.sh` (solo lectura): compara el SHA-256 de los zips reproducibles con el `CodeSha256` de las 22 Lambdas (H-04).
- `infra/apigateway/stage.json`: throttling por ruta y formato de los logs de acceso, vigilados por FF-25 (H-16).
- Comentarios desfasados corregidos (H-08).

## Cómo se ha probado
- `make lint test contratos` en verde (20/12/2026): **4.478 tests** (152 de arquitectura, 1.519 unitarios, 814 de integración, 1.033 del frontend y 960 de contratos), frente a 4.274 al empezar.
- Fitness functions: FF-18, FF-23, FF-25 y FF-26 nacieron en rojo y se pusieron en verde con las correcciones.
- `scripts/probar-hooks-agentes.sh`: 355/355 en local (0 omitidos) y 353/353 en el CI (2 omitidos: Vitest y ruff, sin el frontend ni ruff instalados) (H-14).
- Deriva: `comprobar-deriva.sh` da 22 de 22 tras el redespliegue; probado con mutación (zip alterado: 3 funciones con `DERIVA` y salida 1).
- E2E contra producción: **122/122** (transacciones 48, con la misma `Idempotency-Key`, 422, `If-Match` antiguo con 412 y aislamiento entre cuentas; presupuestos 32, con `If-None-Match`; recurrentes 28; cupo 14), con dos cuentas de prueba recreadas para la ocasión y borradas después con `scripts/borrar-usuario.sh`. El usuario creó un presupuesto desde la web de producción.
- Métrica `CupoAgotado` comprobada en CloudWatch, con la dimensión `tipo` y sin `sub`.
- CI: las 10 últimas ejecuciones de `ci.yml` en verde (14/12 a 17/12/2026).
- `revisor` final: segunda pasada con `Veredicto: SIN BLOQUEANTES`.

## Recursos de AWS
Todo gratis. Comandos en `docs/comandos/mejora-04.sh` y filas `v2-04` en `docs/registro-recursos.md`.
- CORS de la API con `if-none-match` en `AllowHeaders` (H-01).
- Block Public Access a nivel de cuenta, los 4 en `true` (H-23).
- Analizador de IAM Access Analyzer `finanzas-acceso-externo` (tipo `ACCOUNT`), con su rol vinculado `AWSServiceRoleForAccessAnalyzer` y la regla de archivo `github-oidc-esperado` (H-24).
- Código de las 22 Lambdas redesplegado (H-04).

## ADRs
- 0035, fitness functions de arquitectura en CI (nuevo, aceptado).
- Enmiendas al 0001 (los imports entre contextos ya los vigila un test), al 0005 (remite al 0023, H-08) y al 0017 (índice `TAG#` sin lector, H-02).

## Para el usuario tras fusionar
1. Ver el job `harness` en verde en el CI del PR.
2. Etiqueta `v2.1.0` sobre el commit de fusión: el CD publica la web. El build no cambia respecto a la `v2.0.0` (no hay cambios de frontend); comprobar con SHA-256 que el asset servido es el mismo.
3. `/cerrar-etapa`.

## Pendiente en bloques propios
- Retirar el índice `TAG#` (migración, proyector, regla, rol, cola y alarma), con copia previa.
- Carga de trabajo de Well-Architected Tool en eu-west-3 (no existe en eu-south-2).
- Aprobar C90 en ruff (FF-07): hoy marca 8 funciones con umbral 10.

## Para el usuario en el harness
- H-19: limpiar las herramientas que no existen en el frontmatter de los agentes.
- H-20: quitar `aws s3 ls:*` de `allow` en `.claude/settings.json`.
- H-25: decidir si se borra el bucket ajeno al proyecto.
- CLAUDE.md 3.4: excepción "contadores de uso con TTL" (H-11).
- Texto de `contexto-sesion.sh`.
- Ruta de ejecución del `implementador`.
- D3: coste del mes en la consola de Billing.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
