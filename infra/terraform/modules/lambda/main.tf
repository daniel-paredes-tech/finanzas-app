# Una Lambda del proyecto completa: rol, permisos, logs, función y,
# si la invoca un servicio de forma asíncrona, su cola de fallidos.
# Los permisos de invocación (lambda:InvokeFunction para API Gateway,
# EventBridge, S3 o Cognito) no están aquí: van junto a su disparador.

terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}

# Rol de ejecución propio: cada Lambda solo puede lo suyo (mínimo privilegio).
resource "aws_iam_role" "rol" {
  name        = coalesce(var.nombre_rol, var.nombre)
  description = var.descripcion_rol

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "SoloLambdaAsumeElRol"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = var.etiquetas
}

resource "aws_iam_role_policy" "permisos" {
  name   = var.nombre
  role   = aws_iam_role.rol.id
  policy = var.politica
}

# El grupo de logs se declara antes que la función: si Lambda lo creara
# al primer uso, no tendría retención (los logs se guardarían para siempre).
resource "aws_cloudwatch_log_group" "logs" {
  name              = "/aws/lambda/${var.nombre}"
  retention_in_days = 7

  tags = var.etiquetas
}

resource "aws_lambda_function" "funcion" {
  function_name = var.nombre
  description   = var.descripcion
  role          = aws_iam_role.rol.arn
  runtime       = "python3.13"
  architectures = ["arm64"]
  handler       = var.handler
  memory_size   = var.memoria
  timeout       = var.timeout
  layers        = var.capas
  filename      = var.paquete_inicial

  environment {
    variables = var.variables
  }

  tracing_config {
    mode = var.trazas
  }

  tags = var.etiquetas

  # La función se da por creada solo cuando su rol ya tiene permisos: lo que
  # cuelga de ella (mapeos de SQS y Streams) los necesita desde el primer momento.
  depends_on = [aws_cloudwatch_log_group.logs, aws_iam_role_policy.permisos]

  lifecycle {
    # El código lo despliega scripts/empaquetar-lambda.sh, no Terraform:
    # sin esto, cada despliegue aparecería como deriva. "publish" solo cuenta
    # al desplegar código (no se publican versiones); la importación lo deja
    # vacío y no hace falta que un apply lo toque.
    ignore_changes = [filename, source_code_hash, publish]
  }
}

resource "aws_lambda_function_event_invoke_config" "asincrona" {
  count = var.asincrona == null ? 0 : 1

  function_name                = aws_lambda_function.funcion.function_name
  maximum_retry_attempts       = 2
  maximum_event_age_in_seconds = var.asincrona.edad_maxima

  destination_config {
    on_failure {
      destination = var.asincrona.cola_fallidos_arn
    }
  }
}
