# Notificaciones de S3: un archivo subido dispara su procesamiento.
# S3 solo admite un recurso de notificación por bucket, con todas sus reglas.

# El CSV de importación va directo a su Lambda (etapa 6).
# scripts/apagar-app.sh la quita entera en caliente: es el interruptor.
resource "aws_s3_bucket_notification" "importaciones" {
  bucket = aws_s3_bucket.bucket["importaciones"].id

  lambda_function {
    id                  = "procesar-csv"
    lambda_function_arn = module.lambda["procesador-importacion"].arn
    events              = ["s3:ObjectCreated:*"]
    filter_suffix       = ".csv"
  }

  depends_on = [aws_lambda_permission.s3]

  lifecycle {
    ignore_changes = [lambda_function]
  }
}

# Los archivos de portabilidad (mejora 05): tres sufijos, una sola Lambda.
resource "aws_s3_bucket_notification" "portabilidad" {
  bucket = aws_s3_bucket.bucket["portabilidad"].id

  # Una lista y no un mapa: S3 guarda las reglas en orden y un mapa se
  # recorre por orden alfabético de claves (el plan vería un cambio).
  dynamic "lambda_function" {
    for_each = [
      { id = "montar-exportacion", sufijo = ".parte.json" },
      { id = "validar-importacion", sufijo = ".subida.zip" },
      { id = "recoger-resultado", sufijo = ".resultado.json" },
    ]
    content {
      id                  = lambda_function.value.id
      lambda_function_arn = module.lambda["portabilidad-archivos"].arn
      events              = ["s3:ObjectCreated:*"]
      filter_suffix       = lambda_function.value.sufijo
    }
  }

  depends_on = [aws_lambda_permission.s3]
}

# La foto del ticket va a una cola (ADR 0025), no a la Lambda directamente:
# así MaximumConcurrency = 2 limita las llamadas a Bedrock.
resource "aws_s3_bucket_notification" "tickets" {
  bucket = aws_s3_bucket.bucket["tickets"].id

  queue {
    id            = "procesar-foto"
    queue_arn     = aws_sqs_queue.trabajo["tickets-subidos"].arn
    events        = ["s3:ObjectCreated:*"]
    filter_suffix = ".jpg"
  }

  depends_on = [aws_sqs_queue_policy.tickets_subidos]
}

resource "aws_lambda_permission" "s3" {
  for_each = {
    "procesador-importacion" = { sid = "s3-finanzas-importaciones", bucket = "importaciones" }
    "portabilidad-archivos"  = { sid = "s3-finanzas-portabilidad", bucket = "portabilidad" }
  }

  statement_id   = each.value.sid
  action         = "lambda:InvokeFunction"
  function_name  = module.lambda[each.key].nombre
  principal      = "s3.amazonaws.com"
  source_arn     = aws_s3_bucket.bucket[each.value.bucket].arn
  source_account = local.cuenta
}
