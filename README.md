# finanzas-app

Aplicación web **serverless** de finanzas personales en AWS: registro rápido de gastos e ingresos, tasa de ahorro, proyección a fin de mes, presupuestos, recurrentes, importación de CSV y tickets, y resumen mensual con IA.

Proyecto de aprendizaje y portfolio: se montó paso a paso con la **AWS CLI**, registrando cada recurso ([`docs/registro-recursos.md`](docs/registro-recursos.md)) y cada comando ([`docs/comandos/`](docs/comandos/)), y después se **importó entera a Terraform** ([`infra/terraform/`](infra/terraform/), ADR 0038): 342 recursos adoptados sin recrear nada, con un `terraform plan` sin cambios como prueba.

## Arquitectura en una línea

React (CloudFront + S3) → API Gateway HTTP API (JWT de Cognito) → Lambdas en Python por contexto (arquitectura hexagonal) → DynamoDB → Streams → EventBridge → proyecciones. Detalle en [`docs/arquitectura.md`](docs/arquitectura.md) y decisiones en [`docs/decisiones/`](docs/decisiones/).

## Uso

La app está en uso. Cómo invitar a alguien, borrar sus datos, qué hacer si salta una alarma y cómo recuperar datos: [`docs/uso.md`](docs/uso.md).

## Requisitos

- macOS con Homebrew: `brew install awscli python@3.13 jq node`.
- Una cuenta de AWS con un usuario IAM (no root) y el perfil de CLI `finanzas`: `aws login --profile finanzas`.

## Desarrollo

```bash
make instalar    # crea backend/.venv (Python 3.13) con ruff, mypy y pytest
make lint        # ruff + mypy --strict
make test        # tests unitarios y de integración
make contratos   # eventos y API contra sus esquemas
make             # lista todas las tareas
```

## Estructura

| Carpeta | Contenido |
|---|---|
| `backend/` | Lambdas en Python: `compartido/`, `contextos/<contexto>/{dominio,aplicacion,infraestructura,entrada}`, `migraciones/`, `tests/` |
| `contratos/` | `api/openapi.yaml` y JSON Schema de los eventos |
| `frontend/` | React + Vite + TypeScript |
| `infra/` | JSON de políticas IAM, alarmas, reglas, programaciones y configuración que usan los comandos de la CLI |
| `scripts/` | Empaquetado, migraciones, despliegue del frontend, borrado de un usuario |
| `docs/` | Producto, arquitectura, modelo de datos, eventos, API, etapas, ADRs y registro de recursos |

## Estado

Se construyó en 10 etapas ([`docs/etapas.md`](docs/etapas.md); la 10, Terraform por importación, se retomó al final) y varios bloques de mantenimiento y mejora. El estado final está en [`docs/estado.md`](docs/estado.md).
