# Vigilancia: alarmas de CloudWatch que avisan por el tema finanzas-alarmas
# (sus suscripciones de email quedan fuera de Terraform, ADR 0038) y el
# analizador de acceso externo de IAM Access Analyzer.

locals {
  # Una alarma por cola de fallidos vigilada: cualquier mensaje es un fallo.
  alarmas_fallidos = {
    "importacion-fallidos"               = "importacion"
    "proyector-etiquetas-fallidos"       = "plataforma"
    "proyector-resumen-fallidos"         = "plataforma"
    "publicador-fallidos"                = "plataforma"
    "solicitudes-transacciones-fallidos" = "transacciones"
  }
}

resource "aws_cloudwatch_metric_alarm" "fallidos" {
  for_each = local.alarmas_fallidos

  alarm_name          = "finanzas-${each.key}"
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.fallidos[each.key].name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.tema["alarmas"].arn]

  tags = {
    Etapa    = "6"
    Contexto = each.value
  }
}

resource "aws_cloudwatch_metric_alarm" "api_errores" {
  alarm_name          = "finanzas-api-errores"
  namespace           = "AWS/ApiGateway"
  metric_name         = "5xx"
  dimensions          = { ApiId = aws_apigatewayv2_api.api.id }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 5
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.tema["alarmas"].arn]

  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}

# Tráfico anómalo (más de 1500 peticiones en 5 minutos): posible abuso o un bucle.
resource "aws_cloudwatch_metric_alarm" "api_trafico" {
  alarm_name          = "finanzas-api-trafico"
  namespace           = "AWS/ApiGateway"
  metric_name         = "Count"
  dimensions          = { ApiId = aws_apigatewayv2_api.api.id }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 1500
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.tema["alarmas"].arn]

  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}

# finanzas-datos llega a su techo de escritura (on_demand_throughput).
resource "aws_cloudwatch_metric_alarm" "datos_throttling" {
  alarm_name          = "finanzas-datos-throttling"
  namespace           = "AWS/DynamoDB"
  metric_name         = "WriteMaxOnDemandThroughputThrottleEvents"
  dimensions          = { TableName = aws_dynamodb_table.datos.name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.tema["alarmas"].arn]

  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}

resource "aws_cloudwatch_metric_alarm" "scheduler_errores" {
  alarm_name          = "finanzas-scheduler-errores"
  alarm_description   = "Un intento del Scheduler no llega a su destino (rol, permiso o Lambda): los recurrentes o el resumen con IA no se ejecutan. Mantenimiento 01"
  namespace           = "AWS/Scheduler"
  metric_name         = "TargetErrorCount"
  dimensions          = { ScheduleGroup = aws_scheduler_schedule_group.app.name }
  statistic           = "Sum"
  period              = 3600
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.tema["alarmas"].arn]

  tags = {
    Etapa    = "mantenimiento-01"
    Contexto = "plataforma"
  }
}

# Una sola alarma para las 29 Lambdas, con métricas combinadas (metric math).
resource "aws_cloudwatch_metric_alarm" "lambda_errores" {
  alarm_name          = "finanzas-lambda-errores"
  alarm_description   = "Errores de Lambda (ADR 0030, R2): salta con un solo fallo de finanzas-tras-confirmar (alguien sin avisos) o con 10 errores en 5 min del resto, sin contar los rechazos del registro (finanzas-pre-registro)."
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 10
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.tema["alarmas"].arn]

  # Los rechazos del registro son errores esperados (código de invitación incorrecto).
  metric_query {
    id = "registro"
    metric {
      namespace   = "AWS/Lambda"
      metric_name = "Errors"
      dimensions  = { FunctionName = module.lambda["pre-registro"].nombre }
      stat        = "Sum"
      period      = 300
    }
  }

  metric_query {
    id = "suscripcion"
    metric {
      namespace   = "AWS/Lambda"
      metric_name = "Errors"
      dimensions  = { FunctionName = module.lambda["tras-confirmar"].nombre }
      stat        = "Sum"
      period      = 300
    }
  }

  # Sin dimensiones: la suma de todas las Lambdas de la cuenta.
  metric_query {
    id = "todos"
    metric {
      namespace   = "AWS/Lambda"
      metric_name = "Errors"
      stat        = "Sum"
      period      = 300
    }
  }

  metric_query {
    id          = "errores"
    expression  = "IF(FILL(suscripcion, 0) > 0, 10, FILL(todos, 0) - FILL(registro, 0))"
    label       = "Errores de Lambda que importan"
    return_data = true
  }

  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}

# Avisa si algo de la cuenta queda accesible desde fuera (H-24 de la mejora 04).
resource "aws_accessanalyzer_analyzer" "acceso_externo" {
  count = local.recursos_de_cuenta

  analyzer_name = "finanzas-acceso-externo"
  type          = "ACCOUNT"

  tags = {
    Etapa    = "v2-04"
    Contexto = "plataforma"
  }
}

# Los roles de GitHub son acceso externo a propósito (OIDC): se archivan.
resource "aws_accessanalyzer_archive_rule" "github_oidc" {
  count = local.recursos_de_cuenta

  analyzer_name = aws_accessanalyzer_analyzer.acceso_externo[0].analyzer_name
  rule_name     = "github-oidc-esperado"

  filter {
    criteria = "resourceType"
    eq       = ["AWS::IAM::Role"]
  }

  filter {
    criteria = "resource"
    contains = ["role/finanzas-github-"]
  }
}
