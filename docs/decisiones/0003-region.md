# 0003 — Región de AWS

- **Estado:** pendiente (se decide en la etapa 0, antes de crear el primer recurso)
- **Fecha:** —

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

## Decisión
—

## Consecuencias
—
