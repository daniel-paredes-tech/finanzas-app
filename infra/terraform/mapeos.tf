# Mapeos de origen de eventos: Lambda lee de un stream o de una cola.
# scripts/apagar-app.sh y encender-app.sh los desactivan y activan en
# caliente; por eso "enabled" se ignora (no es deriva, es el interruptor).

# Outbox (ADR 0005 y sección 3.2 de CLAUDE.md): el stream de finanzas-datos
# alimenta al publicador, que convierte los cambios en eventos de dominio.
resource "aws_lambda_event_source_mapping" "publicador" {
  function_name     = module.lambda["publicador-eventos"].arn
  event_source_arn  = aws_dynamodb_table.datos.stream_arn
  starting_position = "LATEST"

  batch_size                         = 100
  maximum_batching_window_in_seconds = 1
  parallelization_factor             = 1
  function_response_types            = ["ReportBatchItemFailures"]
  bisect_batch_on_function_error     = true
  maximum_retry_attempts             = 3
  maximum_record_age_in_seconds      = 3600

  destination_config {
    on_failure {
      destination_arn = aws_sqs_queue.fallidos["publicador-fallidos"].arn
    }
  }

  # Solo los cambios que son eventos de dominio llegan a la Lambda.
  filter_criteria {
    filter {
      pattern = jsonencode({ dynamodb = { NewImage = { tipoEntidad = { S = local.entidades_con_eventos } } } })
    }
    filter {
      pattern = jsonencode({ dynamodb = { OldImage = { tipoEntidad = { S = local.entidades_con_eventos } } } })
    }
    # Estos dos van como texto literal: jsonencode ordena las claves
    # (dynamodb antes que eventName) y Lambda guarda el texto tal cual,
    # así que con jsonencode Terraform vería dos filtros distintos.
    filter {
      pattern = "{\"eventName\":[\"INSERT\"],\"dynamodb\":{\"NewImage\":{\"tipoEntidad\":{\"S\":[\"Exportacion\",\"SolicitudTransaccionPortabilidad\"]}}}}"
    }
    filter {
      pattern = "{\"eventName\":[\"MODIFY\"],\"dynamodb\":{\"NewImage\":{\"tipoEntidad\":{\"S\":[\"ImportacionCompleta\"]},\"estado\":{\"S\":[\"CONFIRMADA\"]}}}}"
    }
  }

  metrics_config {
    metrics = ["EventCount"]
  }

  tags = {
    Etapa    = "5"
    Contexto = "plataforma"
  }

  lifecycle {
    ignore_changes = [enabled]
  }
}

locals {
  entidades_con_eventos = ["Transaccion", "ResumenMensual", "SolicitudTransaccion", "Recurrente"]

  # Las dos colas de trabajo. MaximumConcurrency = 2 limita cuántas Lambdas
  # leen a la vez (en tickets, cuántas llaman a Bedrock: ADR 0025).
  mapeos_colas = {
    "solicitudes-transacciones" = { lambda = "solicitudes-transacciones", lote = 10, etapa = "6", contexto = "transacciones" }
    "tickets-subidos"           = { lambda = "procesador-tickets", lote = 1, etapa = "8", contexto = "tickets" }
  }
}

resource "aws_lambda_event_source_mapping" "cola" {
  for_each = local.mapeos_colas

  function_name           = module.lambda[each.value.lambda].arn
  event_source_arn        = aws_sqs_queue.trabajo[each.key].arn
  batch_size              = each.value.lote
  function_response_types = ["ReportBatchItemFailures"]

  scaling_config {
    maximum_concurrency = 2
  }

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }

  lifecycle {
    ignore_changes = [enabled]
  }
}
