# 0003 — Región de AWS

- **Estado:** aceptada
- **Fecha:** 2026-12-01

## Contexto
Todos los recursos regionales (DynamoDB, Lambda, API Gateway, Cognito, EventBridge, S3, Bedrock) van a una sola región. Cambiarla después significa recrearlo todo. La app guarda datos financieros de varias personas que viven en España y usa Bedrock con un modelo con visión.

## Opciones
| Región | A favor | En contra |
|---|---|---|
| `us-east-1` (N. Virginia) | La que más modelos de Bedrock tiene y donde suelen llegar antes las novedades | Más latencia desde España; los datos salen de la UE |
| `eu-west-1` (Irlanda) | Datos en la UE, buena latencia, región madura con casi todos los servicios | Menos modelos de Bedrock que `us-east-1` |
| `eu-south-2` (España) | Mínima latencia, datos en España | Región más nueva: comprobar que están todos los servicios y el modelo |

## Cómo decidir
1. Para cada región candidata: `aws bedrock list-foundation-models --region <r> --by-output-modality TEXT --query "modelSummaries[?contains(inputModalities, 'IMAGE')].modelId" --profile finanzas`.
2. Elegir la región de la UE más cercana que tenga un modelo pequeño con visión. Si ninguna lo tiene, `us-east-1`, documentando aquí el motivo.

## Datos recogidos (2026-12-01)
- **Modelos pequeños con visión** en `eu-south-2`, `eu-west-1`, `eu-central-1` y `eu-west-3`: `anthropic.claude-haiku-5-5`, `amazon.nova-2-lite-v1:0` y `amazon.nova-lite-v1:0`, todos con tipo de inferencia `INFERENCE_PROFILE` (no se invocan directamente en la región). `eu-west-1` y `us-east-1` tienen además modelos pequeños `ON_DEMAND` (Gemma 3, Ministral 3).
- **Perfiles de inferencia** en `eu-south-2`: `eu.anthropic.claude-haiku-5-5` y `eu.amazon.nova-2-lite-v1:0` (ACTIVE) enrutan solo a regiones de la UE: `eu-central-1`, `eu-north-1`, `eu-south-1`, `eu-south-2`, `eu-west-1`, `eu-west-3`. Los perfiles `global.` pueden enrutar fuera de la UE.
- **Servicios** (parámetros públicos de SSM `/aws/service/global-infrastructure/regions/eu-south-2/services`): Lambda, DynamoDB y Streams, API Gateway, Cognito, EventBridge y Scheduler, SNS, SQS, S3, Bedrock, X-Ray, CloudWatch Logs y SSM disponibles. Budgets y CloudFront son globales.
- **Powertools** (`/aws/service/powertools/python/arm64/python3.13/latest`): capa `AWSLambdaPowertoolsPythonV3-python313-arm64` publicada en `eu-south-2` (versión 44).

## Decisión
**`eu-south-2` (España)** para todos los recursos regionales. Para Bedrock se usan **perfiles de inferencia `eu.`**, nunca `global.`. El ID del perfil va en una variable de entorno (p. ej. `ID_MODELO=eu.anthropic.claude-haiku-5-5`); qué modelo concreto se usa se decide en la etapa 8.

## Consecuencias
- Datos en reposo (DynamoDB, S3, logs) en España; latencia mínima para los usuarios.
- La inferencia de Bedrock puede ejecutarse en cualquiera de las 6 regiones de la UE del perfil: los datos no salen de la UE, pero sí pueden salir de España durante el procesamiento. Se documenta en `docs/producto.md` ("Privacidad") en la etapa 8.
- **IAM en la etapa 8**: el rol de `procesador-tickets` necesita `bedrock:InvokeModel` sobre el ARN del perfil de inferencia **y** sobre el modelo fundacional en cada región de destino (`arn:aws:bedrock:<region>::foundation-model/<id>`), acotado a esas regiones.
- Antes de la etapa 8, repetir la comprobación (`list-inference-profiles` y una invocación de prueba): los catálogos cambian y el plan gratuito puede restringir modelos.
- El perfil de CLI `finanzas` usa `region = eu-south-2`.
- Región más nueva: algún ejemplo o documentación puede asumir otras regiones; se comprueba la disponibilidad de cada servicio nuevo antes de usarlo.
