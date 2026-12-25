# EventBridge Scheduler: los dos trabajos programados (recurrentes cada día,
# resumen con IA cada mes), cada uno con su rol para invocar su Lambda.
# scripts/apagar-app.sh y encender-app.sh cambian su "state" en caliente.

resource "aws_scheduler_schedule_group" "app" {
  name = "finanzas-app"

  tags = {
    Etapa    = "7"
    Contexto = "recurrentes"
  }
}

locals {
  programaciones = {
    "ejecutor-recurrentes" = {
      descripcion = "Cada dia a las 06:00 de Madrid, los movimientos recurrentes del dia. Etapa 7, ADR 0023"
      cron        = "cron(0 6 * * ? *)"
      rol         = "finanzas-scheduler-recurrentes"
      rol_desc    = "Rol que asume EventBridge Scheduler para invocar finanzas-ejecutor-recurrentes, etapa 7"
      sid_rol     = "SoloElSchedulerDeEstaCuenta"
      sid_invocar = "SoloInvocarElEjecutor"
      etapa       = "7"
      contexto    = "recurrentes"
    }
    "generador-resumen-ia" = {
      descripcion = "El dia 1 a las 08:00 de Madrid, el resumen con IA del mes anterior. Etapa 9, ADR 0026"
      cron        = "cron(0 8 1 * ? *)"
      rol         = "finanzas-scheduler-resumen-ia"
      rol_desc    = "Rol que asume EventBridge Scheduler para invocar finanzas-generador-resumen-ia, etapa 9"
      sid_rol     = "SoloLosSchedulesDelGrupoDelProyecto"
      sid_invocar = "SoloInvocarElGenerador"
      etapa       = "9"
      contexto    = "resumen-ia"
    }
  }
}

resource "aws_iam_role" "scheduler" {
  for_each = local.programaciones

  name        = replace(each.value.rol, "finanzas-", "${local.prefijo_global}-")
  description = each.value.rol_desc

  # Solo el Scheduler de esta cuenta y de este grupo puede asumirlo.
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = each.value.sid_rol
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = {
        StringEquals = { "aws:SourceAccount" = local.cuenta }
        ArnEquals    = { "aws:SourceArn" = aws_scheduler_schedule_group.app.arn }
      }
    }]
  })

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }
}

resource "aws_iam_role_policy" "scheduler" {
  for_each = local.programaciones

  name = replace(each.value.rol, "finanzas-", "${local.prefijo_global}-")
  role = aws_iam_role.scheduler[each.key].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = each.value.sid_invocar
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = module.lambda[each.key].arn
      },
      {
        Sid      = "FallidosASuCola"
        Effect   = "Allow"
        Action   = "sqs:SendMessage"
        Resource = aws_sqs_queue.fallidos["${each.key}-fallidos"].arn
      },
    ]
  })
}

resource "aws_scheduler_schedule" "programacion" {
  for_each = local.programaciones

  name                         = "finanzas-${each.key}"
  group_name                   = aws_scheduler_schedule_group.app.name
  description                  = each.value.descripcion
  schedule_expression          = each.value.cron
  schedule_expression_timezone = "Europe/Madrid"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = module.lambda[each.key].arn
    role_arn = aws_iam_role.scheduler[each.key].arn
    # Texto literal: jsonencode escaparía < y > como \u003c y \u003e.
    input = "{\"programadoPara\":\"<aws.scheduler.scheduled-time>\"}"

    retry_policy {
      maximum_retry_attempts       = 185
      maximum_event_age_in_seconds = 86400
    }

    dead_letter_config {
      arn = aws_sqs_queue.fallidos["${each.key}-fallidos"].arn
    }
  }

  lifecycle {
    ignore_changes = [state]
  }
}
