# finanzas-app

[![CI](https://github.com/daniel-paredes-tech/finanzas-app/actions/workflows/ci.yml/badge.svg)](https://github.com/daniel-paredes-tech/finanzas-app/actions/workflows/ci.yml)

Aplicación web **serverless** de finanzas personales en AWS, guiada por eventos y con la infraestructura en Terraform. Está en uso, para mí y algunas personas cercanas.

> Proyecto personal de aprendizaje y portfolio. El código es público, pero la aplicación no está abierta: para registrarse hace falta un código de invitación.

## Qué hace

- Registro rápido de gastos e ingresos, con plantillas y movimientos recurrentes.
- Tasa de ahorro, comparativa entre meses, proyección a fin de mes y cuánto se puede gastar hoy.
- Presupuestos por categoría con aviso por email.
- Importación de extractos en CSV y lectura de fotos de tickets con IA, que la persona confirma antes de guardar.
- Resumen mensual por email redactado con IA, a partir solo de cifras agregadas.
- Exportación, importación y borrado de los datos de cada persona.

## Arquitectura

```mermaid
flowchart LR
  N[Navegador] --> CF[CloudFront + S3<br/>React]
  N --> CO[Cognito]
  N --> API[API Gateway<br/>autorizador JWT]
  API --> L[Lambdas de API]
  L --> DB[(DynamoDB)]
  DB -- Streams --> P[Lambda publicadora]
  P --> EB{{EventBridge}}
  EB --> PR[Proyectores de informes]
  EB --> AL[Avisos de presupuesto]
  PR --> DB
  AL --> SNS[SNS: email]
  N -- subida firmada --> S3[S3: tickets y CSV]
  S3 --> PT[Lambdas procesadoras]
  PT -- fotos --> BR[Bedrock]
  PT --> DB
```

Son 29 Lambdas en Python, repartidas en 9 contextos y unas pocas piezas de plataforma. El detalle está en [`docs/arquitectura.md`](docs/arquitectura.md).

## Decisiones que merece la pena mirar

| Tema | Qué se hizo |
|---|---|
| Diseño | Arquitectura hexagonal; los contextos solo se comunican con eventos ([ADR 0001](docs/decisiones/0001-arquitectura-hexagonal-y-eventos.md)) |
| Fiabilidad | Patrón outbox con DynamoDB Streams: nunca se guarda un cambio sin que salga su evento ([ADR 0015](docs/decisiones/0015-publicacion-de-eventos.md)) |
| Concurrencia | Idempotencia en las escrituras y bloqueo optimista con `ETag` e `If-Match` ([ADR 0009](docs/decisiones/0009-concurrencia-e-idempotencia-en-la-api.md)) |
| Coste | Límites por ruta, cupo diario por persona y corte por presupuesto ([ADR 0019](docs/decisiones/0019-proteccion-frente-a-abuso-y-coste.md)) |
| Entrega continua | GitHub Actions con OIDC, sin claves guardadas ([ADR 0032](docs/decisiones/0032-ci-cd-con-github-actions-y-oidc.md)) |
| Calidad | Tests que vigilan las reglas de arquitectura ([ADR 0035](docs/decisiones/0035-fitness-functions-de-arquitectura.md)) |
| Infraestructura | Creada con la AWS CLI y después importada a Terraform: 342 recursos, sin recrear ninguno ([ADR 0038](docs/decisiones/0038-terraform-por-importacion.md)) |

Todas las decisiones, con las alternativas descartadas, están en [`docs/decisiones/`](docs/decisiones/).

## Tecnologías

- **Backend:** Python 3.13, Powertools for AWS Lambda, mypy estricto, ruff, pytest y moto.
- **Frontend:** React, TypeScript, Vite y Vitest.
- **AWS:** Lambda, API Gateway, DynamoDB, EventBridge, SQS, SNS, S3, CloudFront, Cognito, Bedrock, X-Ray y CloudWatch.
- **Infraestructura y entrega:** Terraform y GitHub Actions.

## Desarrollo

En macOS, con Homebrew: `brew install awscli python@3.13 jq node`. Para `make terraform` hace falta también Terraform. Los tests no usan ninguna cuenta de AWS.

```bash
make instalar    # instala el backend y el frontend
make lint        # ruff, mypy, TypeScript y ESLint
make test        # tests del backend y de la web
make contratos   # eventos y API contra sus esquemas
make terraform   # formato, validación y barreras de la infraestructura
make             # lista todas las tareas
```

Los nombres de los recursos y los scripts de despliegue están hechos para mi cuenta de AWS: para desplegarla en otra hay que adaptarlos.

## Estructura

| Carpeta | Contenido |
|---|---|
| `backend/` | Lambdas en Python: `contextos/<contexto>/{dominio,aplicacion,infraestructura,entrada}`, piezas comunes, migraciones y tests |
| `contratos/` | `api/openapi.yaml` y los JSON Schema de los eventos |
| `frontend/` | La aplicación web |
| `infra/terraform/` | La infraestructura actual. El resto de `infra/` son los JSON de la época de la CLI |
| `scripts/` | Empaquetado, migraciones, despliegue y borrado de los datos de una persona |
| `docs/` | Producto, arquitectura, modelo de datos, eventos, API, guía de uso y decisiones |

## Cómo se hizo

Lo construí por etapas con Claude Code como ayudante: reglas escritas ([`CLAUDE.md`](CLAUDE.md)), barreras automáticas ([`.claude/`](.claude/)), tests y mi aprobación en cada paso. El recorrido está en [`docs/etapas.md`](docs/etapas.md) y [`docs/estado.md`](docs/estado.md), y los cambios de cada versión, en [`CHANGELOG.md`](CHANGELOG.md).

## Licencia

[MIT](LICENSE)
