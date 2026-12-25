# Eventos de dominio (sección 3.2 de CLAUDE.md, docs/eventos.md): el bus propio,
# una regla por consumidor con su destino y su cola de fallidos, y el permiso
# de EventBridge para invocar cada Lambda.

resource "aws_cloudwatch_event_bus" "eventos" {
  name        = "finanzas-eventos"
  description = "Bus de eventos de dominio de finanzas-app, etapa 5"

  tags = {
    Etapa    = "5"
    Contexto = "plataforma"
  }
}

locals {
  eventos_transaccion = ["TransaccionRegistrada", "TransaccionModificada", "TransaccionEliminada"]
  portabilidad_ambas  = ["ExportacionSolicitada", "ImportacionConfirmada"]

  # Clave = nombre de la regla sin finanzas- (y de su Lambda, salvo la cola).
  # "cuenta": si el permiso de invocación lleva aws:SourceAccount (las de la
  # mejora 05 se crearon sin él; añadirlo reemplazaría el permiso).
  reglas = {
    "alertas-presupuesto" = {
      descripcion = "ResumenMensualRecalculado hacia las alertas de presupuesto, etapa 7"
      etapa       = "7", contexto = "presupuestos", dlq = "alertas-presupuesto-fallidos", cuenta = true
      patron      = { source = ["finanzas.informes"], "detail-type" = ["ResumenMensualRecalculado"] }
    }
    "contador-usos-plantillas" = {
      descripcion = "Altas y bajas de transacciones con origen PLANTILLA hacia el contador de usos, etapa 6"
      etapa       = "6", contexto = "plantillas", dlq = "contador-usos-plantillas-fallidos", cuenta = true
      patron = {
        source        = ["finanzas.transacciones"]
        "detail-type" = ["TransaccionRegistrada", "TransaccionEliminada"]
        detail        = { transaccion = { origen = ["PLANTILLA"] } }
      }
    }
    "copia-resumen-ia" = {
      descripcion = "ResumenMensualRecalculado hacia la copia de resumen-ia, etapa 9"
      etapa       = "9", contexto = "resumen-ia", dlq = "copia-resumen-ia-fallidos", cuenta = true
      patron      = { source = ["finanzas.informes"], "detail-type" = ["ResumenMensualRecalculado"] }
    }
    "plantillas-portabilidad" = {
      descripcion = "Portabilidad de plantillas, mejora 05"
      etapa       = "v2-05", contexto = "plantillas", dlq = "plantillas-portabilidad-fallidos", cuenta = false
      patron      = { source = ["finanzas.portabilidad"], "detail-type" = local.portabilidad_ambas }
    }
    "portabilidad-eventos" = {
      descripcion = "Importación confirmada, mejora 05"
      etapa       = "v2-05", contexto = "portabilidad", dlq = "portabilidad-fallidos", cuenta = false
      patron      = { source = ["finanzas.portabilidad"], "detail-type" = ["ImportacionConfirmada"] }
    }
    "presupuestos-portabilidad" = {
      descripcion = "Portabilidad de presupuestos, mejora 05"
      etapa       = "v2-05", contexto = "presupuestos", dlq = "presupuestos-portabilidad-fallidos", cuenta = false
      patron      = { source = ["finanzas.portabilidad"], "detail-type" = local.portabilidad_ambas }
    }
    "proyector-etiquetas" = {
      descripcion = "Eventos de transaccion hacia finanzas-proyector-etiquetas, etapa 5"
      etapa       = "5", contexto = "informes", dlq = "proyector-etiquetas-fallidos", cuenta = true
      patron      = { source = ["finanzas.transacciones"], "detail-type" = local.eventos_transaccion }
    }
    # Las transacciones que no vienen de una importación (ADR 0020).
    "proyector-huellas-importacion" = {
      descripcion = "Transacciones no importadas hacia las huellas de importacion, etapa 6"
      etapa       = "6", contexto = "importacion", dlq = "importacion-fallidos", cuenta = true
      patron = {
        source = ["finanzas.transacciones"]
        "$or" = [
          {
            "detail-type" = ["TransaccionRegistrada", "TransaccionEliminada"]
            detail        = { transaccion = { origen = [{ "anything-but" = "IMPORTACION" }] } }
          },
          {
            "detail-type" = ["TransaccionModificada"]
            detail        = { despues = { origen = [{ "anything-but" = "IMPORTACION" }] } }
          },
        ]
      }
    }
    "proyector-resumen" = {
      descripcion = "Eventos de transaccion hacia finanzas-proyector-resumen, etapa 5"
      etapa       = "5", contexto = "informes", dlq = "proyector-resumen-fallidos", cuenta = true
      patron      = { source = ["finanzas.transacciones"], "detail-type" = local.eventos_transaccion }
    }
    "recurrentes-portabilidad" = {
      descripcion = "Portabilidad de recurrentes, mejora 05"
      etapa       = "v2-05", contexto = "recurrentes", dlq = "recurrentes-portabilidad-fallidos", cuenta = false
      patron      = { source = ["finanzas.portabilidad"], "detail-type" = local.portabilidad_ambas }
    }
    # La única con una cola como destino (ADR 0005): quien pide una transacción.
    "solicitudes-transacciones" = {
      descripcion = null
      etapa       = "6", contexto = "transacciones", dlq = "solicitudes-transacciones-fallidos", cuenta = null
      patron = {
        source        = ["finanzas.importacion", "finanzas.recurrentes", "finanzas.portabilidad"]
        "detail-type" = ["TransaccionSolicitada"]
      }
    }
    "tickets-eventos" = {
      descripcion = "TransaccionRegistrada con origen TICKET hacia la confirmacion del ticket, etapa 8"
      etapa       = "8", contexto = "tickets", dlq = "tickets-fallidos", cuenta = true
      patron = {
        source        = ["finanzas.transacciones"]
        "detail-type" = ["TransaccionRegistrada"]
        detail        = { transaccion = { origen = ["TICKET"] } }
      }
    }
    "transacciones-portabilidad" = {
      descripcion = "Portabilidad de transacciones, mejora 05"
      etapa       = "v2-05", contexto = "transacciones", dlq = "transacciones-portabilidad-fallidos", cuenta = false
      patron      = { source = ["finanzas.portabilidad"], "detail-type" = ["ExportacionSolicitada"] }
    }
  }

  # Las reglas que invocan una Lambda (todas menos la de la cola).
  reglas_a_lambda = { for clave, regla in local.reglas : clave => regla if clave != "solicitudes-transacciones" }
}

resource "aws_cloudwatch_event_rule" "regla" {
  for_each = local.reglas

  name           = "finanzas-${each.key}"
  description    = each.value.descripcion
  event_bus_name = aws_cloudwatch_event_bus.eventos.name
  # El proveedor compara patrones como JSON, no como texto: el orden de las
  # claves que pone jsonencode aquí no importa.
  event_pattern = jsonencode(each.value.patron)

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }
}

resource "aws_cloudwatch_event_target" "destino" {
  for_each = local.reglas

  rule           = aws_cloudwatch_event_rule.regla[each.key].name
  event_bus_name = aws_cloudwatch_event_bus.eventos.name
  target_id      = each.key == "solicitudes-transacciones" ? "cola" : "lambda"
  arn            = each.key == "solicitudes-transacciones" ? aws_sqs_queue.trabajo[each.key].arn : module.lambda[each.key].arn

  # Reintentos durante 24 h; lo que no se entrega va a su cola de fallidos.
  retry_policy {
    maximum_retry_attempts       = 185
    maximum_event_age_in_seconds = 86400
  }

  dead_letter_config {
    arn = aws_sqs_queue.fallidos[each.value.dlq].arn
  }
}

resource "aws_lambda_permission" "eventos" {
  for_each = local.reglas_a_lambda

  statement_id   = "eventbridge-finanzas-${each.key}"
  action         = "lambda:InvokeFunction"
  function_name  = module.lambda[each.key].nombre
  principal      = "events.amazonaws.com"
  source_arn     = aws_cloudwatch_event_rule.regla[each.key].arn
  source_account = each.value.cuenta ? local.cuenta : null
}
