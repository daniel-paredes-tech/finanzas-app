# Las 29 Lambdas del proyecto. Cada una es una llamada al módulo ./modules/lambda
# (rol + política + logs + función + invocación asíncrona). Aquí solo está lo
# que cambia entre ellas; lo común vive en el módulo.

locals {
  # Capa pública de Powertools for AWS Lambda (la publica AWS en su cuenta 017000801446).
  capa_powertools = "arn:aws:lambda:${var.region}:017000801446:layer:AWSLambdaPowertoolsPythonV3-python313-arm64:44"

  # Todavía literales: se convierten en referencias al importar Cognito (10.3)
  # y el bus de eventos (10.4).
  id_user_pool = "eu-south-2_EVKzVxutg"
  bus_eventos  = "finanzas-eventos"

  # Perfil de inferencia europeo de Bedrock (ADR 0003).
  id_modelo = "eu.amazon.nova-2-lite-v1:0"

  # Variables de entorno que llevan las 29.
  variables_comunes = {
    POWERTOOLS_METRICS_NAMESPACE = "finanzas"
    POWERTOOLS_LOG_LEVEL         = "INFO"
  }

  # Lo que se rellena en las plantillas de politicas/lambda/*.json.tftpl.
  variables_politicas = {
    cuenta               = local.cuenta
    region               = var.region
    id_user_pool         = local.id_user_pool
    bucket_portabilidad  = aws_s3_bucket.bucket["portabilidad"].bucket
    bucket_tickets       = aws_s3_bucket.bucket["tickets"].bucket
    bucket_importaciones = aws_s3_bucket.bucket["importaciones"].bucket
  }

  # Clave = nombre sin el prefijo finanzas- (y nombre de su plantilla de política).
  lambdas = {
    "alertas-presupuesto" = {
      handler         = "contextos.presupuestos.entrada.alertas.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Avisos de presupuesto superado, etapa 7, ADR 0022"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-alertas-presupuesto, etapa 7"
      etiquetas       = { Etapa = "7", Contexto = "presupuestos" }
      variables = tomap({
        ARN_TEMA_AVISOS = aws_sns_topic.tema["avisos"].arn
        TABLA_DATOS     = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "alertas-presupuesto-fallidos" }
    }

    "contador-usos-plantillas" = {
      handler         = "contextos.plantillas.entrada.contador_usos.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Contador de usos de las plantillas, etapa 6, ADR 0018"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-contador-usos-plantillas, etapa 6"
      etiquetas       = { Etapa = "6", Contexto = "plantillas" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "contador-usos-plantillas-fallidos" }
    }

    "copia-resumen-ia" = {
      handler         = "contextos.resumen_ia.entrada.copias.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Copia de los resumenes mensuales para el resumen con IA, etapa 9, ADR 0026"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-copia-resumen-ia, etapa 9"
      etiquetas       = { Etapa = "9", Contexto = "resumen-ia" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "copia-resumen-ia-fallidos" }
    }

    "ejecutor-recurrentes" = {
      handler         = "contextos.recurrentes.entrada.ejecutor.handler"
      timeout         = 60
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Crea cada dia los movimientos recurrentes, etapa 7, ADR 0023"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-ejecutor-recurrentes, etapa 7"
      etiquetas       = { Etapa = "7", Contexto = "recurrentes" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 21600, cola_fallidos = "ejecutor-recurrentes-fallidos" }
    }

    "generador-resumen-ia" = {
      handler         = "contextos.resumen_ia.entrada.generador.handler"
      timeout         = 300
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Resumen mensual con IA por email, etapa 9, ADR 0026"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-generador-resumen-ia, etapa 9"
      etiquetas       = { Etapa = "9", Contexto = "resumen-ia" }
      variables = tomap({
        ARN_TEMA_AVISOS = aws_sns_topic.tema["avisos"].arn
        TABLA_DATOS     = aws_dynamodb_table.datos.name
        ID_MODELO       = local.id_modelo
      })
      asincrona = { edad_maxima = 21600, cola_fallidos = "generador-resumen-ia-fallidos" }
    }

    "importacion-api" = {
      handler         = "contextos.importacion.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API de importaciones de CSV, etapa 6, ADR 0020"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-importacion-api, etapa 6"
      etiquetas       = { Etapa = "6", Contexto = "importacion" }
      variables = tomap({
        BUCKET_IMPORTACIONES = aws_s3_bucket.bucket["importaciones"].bucket
        TABLA_DATOS          = aws_dynamodb_table.datos.name
        TABLA_IDEMPOTENCIA   = aws_dynamodb_table.idempotencia.name
      })
      asincrona = null
    }

    "informes-api" = {
      handler         = "contextos.informes.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API HTTP de informes, solo lectura, etapa 5"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-informes-api, etapa 5"
      etiquetas       = { Etapa = "5", Contexto = "informes" }
      variables = tomap({
        TABLA_DATOS        = aws_dynamodb_table.datos.name
        TABLA_IDEMPOTENCIA = aws_dynamodb_table.idempotencia.name
      })
      asincrona = null
    }

    "plantillas-api" = {
      handler         = "contextos.plantillas.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API HTTP de plantillas, etapa 4"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-plantillas-api, etapa 4"
      etiquetas       = { Etapa = "4", Contexto = "plantillas" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "plantillas"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        TABLA_IDEMPOTENCIA      = aws_dynamodb_table.idempotencia.name
      })
      asincrona = null
    }

    "plantillas-portabilidad" = {
      handler         = "contextos.plantillas.entrada.portabilidad.handler"
      timeout         = 60
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Exportar e importar la parte de plantillas, mejora 05"
      descripcion_rol = "Lambda finanzas-plantillas-portabilidad, mejora 05"
      etiquetas       = { Etapa = "v2-05", Contexto = "plantillas" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "plantillas-portabilidad"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        BUCKET_PORTABILIDAD     = aws_s3_bucket.bucket["portabilidad"].bucket
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "plantillas-portabilidad-fallidos" }
    }

    "portabilidad-api" = {
      handler         = "contextos.portabilidad.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API HTTP de portabilidad, exportar e importar, mejora 05"
      descripcion_rol = "Lambda finanzas-portabilidad-api, mejora 05"
      etiquetas       = { Etapa = "v2-05", Contexto = "portabilidad" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "portabilidad-api"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        BUCKET_PORTABILIDAD     = aws_s3_bucket.bucket["portabilidad"].bucket
        TABLA_IDEMPOTENCIA      = aws_dynamodb_table.idempotencia.name
      })
      asincrona = null
    }

    "portabilidad-archivos" = {
      handler         = "contextos.portabilidad.entrada.archivos.handler"
      timeout         = 60
      memoria         = 512
      trazas          = "Active"
      descripcion     = "Montar la exportación, validar la subida y recoger resultados (S3), mejora 05"
      descripcion_rol = "Lambda finanzas-portabilidad-archivos, mejora 05"
      etiquetas       = { Etapa = "v2-05", Contexto = "portabilidad" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "portabilidad-archivos"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        BUCKET_PORTABILIDAD     = aws_s3_bucket.bucket["portabilidad"].bucket
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "portabilidad-fallidos" }
    }

    "portabilidad-eventos" = {
      handler         = "contextos.portabilidad.entrada.eventos.handler"
      timeout         = 900
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Pedir las transacciones de una importación confirmada, mejora 05"
      descripcion_rol = "Lambda finanzas-portabilidad-eventos, mejora 05"
      etiquetas       = { Etapa = "v2-05", Contexto = "portabilidad" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "portabilidad-eventos"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        BUCKET_PORTABILIDAD     = aws_s3_bucket.bucket["portabilidad"].bucket
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "portabilidad-fallidos" }
    }

    "pre-registro" = {
      handler         = "plataforma.alta.entrada.pre_registro.handler"
      timeout         = 5
      memoria         = 256
      trazas          = "PassThrough"
      descripcion     = ""
      descripcion_rol = "Trigger de Cognito del alta, ADR 0030"
      etiquetas       = { Etapa = "mant-03", Contexto = "plataforma" }
      variables = tomap({
        ID_USER_POOL          = local.id_user_pool
        MAX_PERSONAS          = "8"
        PARAMETRO_HASH_CODIGO = "/finanzas/alta/hash-codigo"
      })
      asincrona = null
    }

    "presupuestos-api" = {
      handler         = "contextos.presupuestos.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API de presupuestos, etapa 7, ADR 0022"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-presupuestos-api, etapa 7"
      etiquetas       = { Etapa = "7", Contexto = "presupuestos" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "presupuestos"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        TABLA_IDEMPOTENCIA      = aws_dynamodb_table.idempotencia.name
      })
      asincrona = null
    }

    "presupuestos-portabilidad" = {
      handler         = "contextos.presupuestos.entrada.portabilidad.handler"
      timeout         = 60
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Exportar e importar la parte de presupuestos, mejora 05"
      descripcion_rol = "Lambda finanzas-presupuestos-portabilidad, mejora 05"
      etiquetas       = { Etapa = "v2-05", Contexto = "presupuestos" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "presupuestos-portabilidad"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        BUCKET_PORTABILIDAD     = aws_s3_bucket.bucket["portabilidad"].bucket
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "presupuestos-portabilidad-fallidos" }
    }

    "procesador-importacion" = {
      handler         = "contextos.importacion.entrada.procesador.handler"
      timeout         = 180
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Procesador de los CSV importados, etapa 6, ADR 0020"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-procesador-importacion, etapa 6"
      etiquetas       = { Etapa = "6", Contexto = "importacion" }
      variables = tomap({
        BUCKET_IMPORTACIONES = aws_s3_bucket.bucket["importaciones"].bucket
        TABLA_DATOS          = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "importacion-fallidos" }
    }

    "procesador-tickets" = {
      handler         = "contextos.tickets.entrada.procesador.handler"
      timeout         = 60
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Lee las fotos de tickets con Bedrock, etapa 8, ADR 0025"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-procesador-tickets, etapa 8"
      etiquetas       = { Etapa = "8", Contexto = "tickets" }
      variables = tomap({
        TABLA_DATOS    = aws_dynamodb_table.datos.name
        ID_MODELO      = local.id_modelo
        BUCKET_TICKETS = aws_s3_bucket.bucket["tickets"].bucket
      })
      asincrona = null
    }

    "proyector-etiquetas" = {
      handler         = "contextos.informes.entrada.proyector_etiquetas.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Proyector de informes proyector-etiquetas, etapa 5"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-proyector-etiquetas, etapa 5"
      etiquetas       = { Etapa = "5", Contexto = "informes" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "proyector-etiquetas-fallidos" }
    }

    "proyector-huellas-importacion" = {
      handler         = "contextos.importacion.entrada.huellas.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Huellas para las posibles duplicadas, etapa 6, ADR 0020"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-proyector-huellas-importacion, etapa 6"
      etiquetas       = { Etapa = "6", Contexto = "importacion" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "importacion-fallidos" }
    }

    "proyector-resumen" = {
      handler         = "contextos.informes.entrada.proyector_resumen.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Proyector de informes proyector-resumen, etapa 5"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-proyector-resumen, etapa 5"
      etiquetas       = { Etapa = "5", Contexto = "informes" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "proyector-resumen-fallidos" }
    }

    "publicador-eventos" = {
      handler         = "plataforma.publicador.entrada.handler.handler"
      timeout         = 30
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Publicador de eventos de dominio, outbox por Streams, etapa 5"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-publicador-eventos, etapa 5"
      etiquetas       = { Etapa = "5", Contexto = "plataforma" }
      variables = tomap({
        BUS_EVENTOS = local.bus_eventos
      })
      asincrona = null
    }

    "recurrentes-api" = {
      handler         = "contextos.recurrentes.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API de recurrentes, etapa 7, ADR 0023"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-recurrentes-api, etapa 7"
      etiquetas       = { Etapa = "7", Contexto = "recurrentes" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "recurrentes"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        TABLA_IDEMPOTENCIA      = aws_dynamodb_table.idempotencia.name
      })
      asincrona = null
    }

    "recurrentes-portabilidad" = {
      handler         = "contextos.recurrentes.entrada.portabilidad.handler"
      timeout         = 60
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Exportar e importar la parte de recurrentes, mejora 05"
      descripcion_rol = "Lambda finanzas-recurrentes-portabilidad, mejora 05"
      etiquetas       = { Etapa = "v2-05", Contexto = "recurrentes" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "recurrentes-portabilidad"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        BUCKET_PORTABILIDAD     = aws_s3_bucket.bucket["portabilidad"].bucket
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "recurrentes-portabilidad-fallidos" }
    }

    "solicitudes-transacciones" = {
      handler         = "contextos.transacciones.entrada.solicitudes.handler"
      timeout         = 30
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Crea las transacciones pedidas por otros contextos, etapa 6, ADR 0005 y 0020"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-solicitudes-transacciones, etapa 6"
      etiquetas       = { Etapa = "6", Contexto = "transacciones" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = null
    }

    "tickets-api" = {
      handler         = "contextos.tickets.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API HTTP de tickets, etapa 8, ADR 0024"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-tickets-api, etapa 8"
      etiquetas       = { Etapa = "8", Contexto = "tickets" }
      variables = tomap({
        TABLA_DATOS        = aws_dynamodb_table.datos.name
        TABLA_IDEMPOTENCIA = aws_dynamodb_table.idempotencia.name
        BUCKET_TICKETS     = aws_s3_bucket.bucket["tickets"].bucket
      })
      asincrona = null
    }

    "tickets-eventos" = {
      handler         = "contextos.tickets.entrada.confirmaciones.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Confirma el ticket de una TransaccionRegistrada, etapa 8, ADR 0024"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-tickets-eventos, etapa 8"
      etiquetas       = { Etapa = "8", Contexto = "tickets" }
      variables = tomap({
        TABLA_DATOS = aws_dynamodb_table.datos.name
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "tickets-fallidos" }
    }

    "transacciones-api" = {
      handler         = "contextos.transacciones.entrada.api.handler"
      timeout         = 10
      memoria         = 256
      trazas          = "Active"
      descripcion     = "API HTTP de transacciones, etapa 2"
      descripcion_rol = "Rol de ejecucion de la Lambda finanzas-transacciones-api, etapa 2"
      etiquetas       = { Etapa = "2", Contexto = "transacciones" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "transacciones"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        TABLA_IDEMPOTENCIA      = aws_dynamodb_table.idempotencia.name
      })
      asincrona = null
    }

    "transacciones-portabilidad" = {
      handler         = "contextos.transacciones.entrada.portabilidad.handler"
      timeout         = 60
      memoria         = 256
      trazas          = "Active"
      descripcion     = "Exportar e importar la parte de transacciones, mejora 05"
      descripcion_rol = "Lambda finanzas-transacciones-portabilidad, mejora 05"
      etiquetas       = { Etapa = "v2-05", Contexto = "transacciones" }
      variables = tomap({
        POWERTOOLS_SERVICE_NAME = "transacciones-portabilidad"
        TABLA_DATOS             = aws_dynamodb_table.datos.name
        BUCKET_PORTABILIDAD     = aws_s3_bucket.bucket["portabilidad"].bucket
      })
      asincrona = { edad_maxima = 3600, cola_fallidos = "transacciones-portabilidad-fallidos" }
    }

    "tras-confirmar" = {
      handler         = "plataforma.alta.entrada.tras_confirmar.handler"
      timeout         = 5
      memoria         = 256
      trazas          = "PassThrough"
      descripcion     = ""
      descripcion_rol = "Trigger de Cognito del alta, ADR 0030"
      etiquetas       = { Etapa = "mant-03", Contexto = "plataforma" }
      variables = tomap({
        ID_USER_POOL = local.id_user_pool
        TEMA_AVISOS  = aws_sns_topic.tema["avisos"].arn
      })
      asincrona = null
    }

  }
}

# Paquete provisional con el que se crea una función que aún no existe
# (la réplica del 10.7). En producción no se usa: las funciones ya existen
# y el código real lo sube scripts/empaquetar-lambda.sh.
data "archive_file" "paquete_inicial" {
  type                    = "zip"
  source_content          = "# Código provisional: el real se despliega con scripts/empaquetar-lambda.sh\n"
  source_content_filename = "provisional.py"
  output_path             = "${path.module}/.terraform/paquete-inicial.zip"
}

module "lambda" {
  source   = "./modules/lambda"
  for_each = local.lambdas

  nombre          = "finanzas-${each.key}"
  descripcion     = each.value.descripcion
  descripcion_rol = each.value.descripcion_rol
  handler         = each.value.handler
  memoria         = each.value.memoria
  timeout         = each.value.timeout
  trazas          = each.value.trazas
  capas           = [local.capa_powertools]
  variables       = merge(local.variables_comunes, each.value.variables)
  politica        = templatefile("${path.module}/politicas/lambda/${each.key}.json.tftpl", local.variables_politicas)
  paquete_inicial = data.archive_file.paquete_inicial.output_path
  etiquetas       = each.value.etiquetas

  asincrona = each.value.asincrona == null ? null : {
    edad_maxima       = each.value.asincrona.edad_maxima
    cola_fallidos_arn = aws_sqs_queue.fallidos[each.value.asincrona.cola_fallidos].arn
  }
}
