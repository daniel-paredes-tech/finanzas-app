# Colas SQS (ADR 0038). Dos recursos para que el grafo de dependencias cree primero las
# colas de fallidos (DLQ) y después las de trabajo que apuntan a ellas.
# La clave de cada mapa es el nombre sin el prefijo "finanzas-". Campos: etapa y contexto
# (etiquetas), regla (la regla de EventBridge que puede escribir en la cola, o null) y sid.

data "aws_caller_identity" "actual" {}

locals {
  cuenta = data.aws_caller_identity.actual.account_id

  # 1 MiB: el valor por defecto de SQS desde 2025. El proveedor aún asume 256 KiB si no se
  # escribe, y un apply reduciría el límite de las colas.
  tamano_maximo_mensaje = 1048576

  # Colas de fallidos: visibilidad 30 s (por defecto). Retención de 4 días (345600 s,
  # por defecto) salvo la del publicador, que guarda 14 días porque es la del outbox.
  colas_fallidos = {
    "alertas-presupuesto-fallidos"        = { etapa = "7", contexto = "presupuestos", retencion = 345600, regla = "finanzas-alertas-presupuesto", sid = "SoloLaReglaDeAlertasDejaSusFallidos" }
    "contador-usos-plantillas-fallidos"   = { etapa = "6", contexto = "plantillas", retencion = 345600, regla = "finanzas-contador-usos-plantillas", sid = "SoloLaReglaDelContadorDejaSusFallidos" }
    "copia-resumen-ia-fallidos"           = { etapa = "9", contexto = "resumen-ia", retencion = 345600, regla = "finanzas-copia-resumen-ia", sid = "SoloLaReglaDeLaCopiaDejaSusFallidos" }
    "ejecutor-recurrentes-fallidos"       = { etapa = "7", contexto = "recurrentes", retencion = 345600, regla = null, sid = null }
    "generador-resumen-ia-fallidos"       = { etapa = "9", contexto = "resumen-ia", retencion = 345600, regla = null, sid = null }
    "importacion-fallidos"                = { etapa = "6", contexto = "importacion", retencion = 345600, regla = "finanzas-proyector-huellas-importacion", sid = "SoloLaReglaDeHuellasDejaSusFallidos" }
    "plantillas-portabilidad-fallidos"    = { etapa = "v2-05", contexto = "plantillas", retencion = 345600, regla = "finanzas-plantillas-portabilidad", sid = "SoloSuReglaDejaSusFallidos" }
    "portabilidad-fallidos"               = { etapa = "v2-05", contexto = "portabilidad", retencion = 345600, regla = "finanzas-portabilidad-eventos", sid = "SoloLaReglaDePortabilidadDejaSusFallidos" }
    "presupuestos-portabilidad-fallidos"  = { etapa = "v2-05", contexto = "presupuestos", retencion = 345600, regla = "finanzas-presupuestos-portabilidad", sid = "SoloSuReglaDejaSusFallidos" }
    "proyector-etiquetas-fallidos"        = { etapa = "5", contexto = "informes", retencion = 345600, regla = "finanzas-proyector-etiquetas", sid = "SoloLaReglaDeEsteProyectorDejaSusFallidos" }
    "proyector-resumen-fallidos"          = { etapa = "5", contexto = "informes", retencion = 345600, regla = "finanzas-proyector-resumen", sid = "SoloLaReglaDeEsteProyectorDejaSusFallidos" }
    "publicador-fallidos"                 = { etapa = "5", contexto = "plataforma", retencion = 1209600, regla = null, sid = null }
    "recurrentes-portabilidad-fallidos"   = { etapa = "v2-05", contexto = "recurrentes", retencion = 345600, regla = "finanzas-recurrentes-portabilidad", sid = "SoloSuReglaDejaSusFallidos" }
    "solicitudes-transacciones-fallidos"  = { etapa = "6", contexto = "transacciones", retencion = 345600, regla = "finanzas-solicitudes-transacciones", sid = "SoloLaReglaDeSolicitudesDejaSusFallidos" }
    "tickets-fallidos"                    = { etapa = "8", contexto = "tickets", retencion = 345600, regla = "finanzas-tickets-eventos", sid = "SoloLaReglaDeTicketsDejaSusFallidos" }
    "transacciones-portabilidad-fallidos" = { etapa = "v2-05", contexto = "transacciones", retencion = 345600, regla = "finanzas-transacciones-portabilidad", sid = "SoloSuReglaDejaSusFallidos" }
  }

  # Colas de trabajo. La visibilidad supera el timeout de la Lambda que las consume
  # (si no, un mensaje reaparecería mientras se procesa). dlq: clave en colas_fallidos.
  colas_trabajo = {
    "solicitudes-transacciones" = { etapa = "6", contexto = "transacciones", visibilidad = 180, dlq = "solicitudes-transacciones-fallidos", regla = "finanzas-solicitudes-transacciones", sid = "SoloLaReglaDeSolicitudesEnvia" }
    "tickets-subidos"           = { etapa = "8", contexto = "tickets", visibilidad = 360, dlq = "tickets-fallidos", regla = null, sid = null }
  }

  # Las 18 colas juntas, para las políticas.
  colas = merge(aws_sqs_queue.fallidos, aws_sqs_queue.trabajo)

  # Solo las colas en las que escribe una regla de EventBridge llevan esta política.
  colas_con_regla = { for clave, cola in merge(local.colas_fallidos, local.colas_trabajo) : clave => cola if cola.regla != null }
}

resource "aws_sqs_queue" "fallidos" {
  for_each = local.colas_fallidos

  name                      = "finanzas-${each.key}"
  message_retention_seconds = each.value.retencion
  max_message_size          = local.tamano_maximo_mensaje
  sqs_managed_sse_enabled   = true

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }
}

resource "aws_sqs_queue" "trabajo" {
  for_each = local.colas_trabajo

  name                       = "finanzas-${each.key}"
  visibility_timeout_seconds = each.value.visibilidad
  max_message_size           = local.tamano_maximo_mensaje
  sqs_managed_sse_enabled    = true

  # Tras 3 intentos fallidos el mensaje pasa a su cola de fallidos.
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.fallidos[each.value.dlq].arn
    maxReceiveCount     = 3
  })

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }
}

# Mínimo privilegio: cada cola acepta mensajes solo de su regla de EventBridge.
# En el 10.4, el ARN de la regla pasará a ser una referencia a la regla importada.
resource "aws_sqs_queue_policy" "regla" {
  for_each = local.colas_con_regla

  queue_url = local.colas[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = each.value.sid
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = local.colas[each.key].arn
      Condition = {
        ArnEquals = { "aws:SourceArn" = "arn:aws:events:${var.region}:${local.cuenta}:rule/finanzas-eventos/${each.value.regla}" }
      }
    }]
  })
}

# La cola de fotos subidas solo acepta las notificaciones del bucket de tickets (etapa 8).
resource "aws_sqs_queue_policy" "tickets_subidos" {
  queue_url = aws_sqs_queue.trabajo["tickets-subidos"].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "SoloElBucketDeTicketsEnvia"
      Effect    = "Allow"
      Principal = { Service = "s3.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = aws_sqs_queue.trabajo["tickets-subidos"].arn
      Condition = {
        ArnEquals    = { "aws:SourceArn" = aws_s3_bucket.bucket["tickets"].arn }
        StringEquals = { "aws:SourceAccount" = local.cuenta }
      }
    }]
  })
}
