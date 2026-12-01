# finanzas-app

Aplicación web **serverless** de finanzas personales en AWS: registro rápido de gastos e ingresos, tasa de ahorro, proyección a fin de mes, presupuestos, recurrentes, importación de CSV y tickets, y resumen mensual con IA.

Proyecto de aprendizaje y portfolio: se monta paso a paso con la **AWS CLI**, registrando cada recurso, y al final se codifica en **Terraform** con bloques `import`.

## Arquitectura en una línea

React (CloudFront + S3) → API Gateway HTTP API (JWT de Cognito) → Lambdas en Python por contexto (arquitectura hexagonal) → DynamoDB → Streams → EventBridge → proyecciones. Detalle en [`docs/arquitectura.md`](docs/arquitectura.md) y decisiones en [`docs/decisiones/`](docs/decisiones/).

## Requisitos

- macOS con Homebrew: `brew install awscli python@3.13 jq` y `brew tap hashicorp/tap && brew install hashicorp/tap/terraform`.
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
| `infra/` | Terraform (última etapa) |
| `scripts/` | Empaquetado, migraciones, despliegue del frontend, borrado de un usuario |
| `docs/` | Producto, arquitectura, modelo de datos, eventos, API, etapas, ADRs y registro de recursos |

## Estado

Se construye por etapas ([`docs/etapas.md`](docs/etapas.md)); el punto actual está en [`docs/estado.md`](docs/estado.md).
