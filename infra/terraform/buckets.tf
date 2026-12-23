# Buckets S3 de la app (ADR 0038). Los de datos guardan objetos bajo <sub>/ (importaciones,
# portabilidad, tickets); los de la web, el frontend que sirve CloudFront (ADR 0014 y 0033).
# Las notificaciones de los buckets van con los eventos (10.4); el bucket del estado de
# Terraform no está aquí a propósito (lo creó la CLI y guarda este estado).

locals {
  buckets = {
    # Datos: caducidad (días) de su regla de ciclo de vida. Los objetos son temporales.
    "importaciones" = { nombre = "finanzas-importaciones-48109cfd", etapa = "6", contexto = "importacion", datos = true, regla = "borrar-csv-a-1-dia", dias = 1, sid = null, distribucion = null }
    "portabilidad"  = { nombre = "finanzas-portabilidad-5b8e2c71", etapa = "v2-05", contexto = "portabilidad", datos = true, regla = "borrar-portabilidad-a-1-dia", dias = 1, sid = null, distribucion = null }
    "tickets"       = { nombre = "finanzas-tickets-340cec2e", etapa = "8", contexto = "tickets", datos = true, regla = "borrar-fotos-a-30-dias", dias = 30, sid = null, distribucion = null }
    # Web: solo su distribución de CloudFront lee (OAC). En el 10.5 será una referencia.
    "web"         = { nombre = "finanzas-web-79d2d087", etapa = "4", contexto = "plataforma", datos = false, regla = null, dias = null, sid = "SoloLaDistribucionDeLaWebLee", distribucion = "E11JG4XWC1ZG0Q" }
    "web-staging" = { nombre = "finanzas-web-staging-5edb5483", etapa = "v2-02", contexto = "web", datos = false, regla = null, dias = null, sid = "SoloLaDistribucionDeStagingLee", distribucion = "E13NVG9NCN8ZIB" }
  }

  # Las dos webs (producción y staging) suben archivos directamente a los buckets de datos
  # con POST prefirmado. En el 10.5 serán referencias a las distribuciones.
  origenes_web = ["https://d2p2v3xreq3qqe.cloudfront.net", "https://ds81h50kdlr13.cloudfront.net"]

  buckets_de_datos = { for clave, b in local.buckets : clave => b if b.datos }
  buckets_web      = { for clave, b in local.buckets : clave => b if !b.datos }
}

resource "aws_s3_bucket" "bucket" {
  for_each = local.buckets

  bucket = each.value.nombre
  # Con objetos dentro, S3 se niega a borrar el bucket; solo la réplica fuerza el borrado.
  force_destroy = !var.proteger_datos

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }
}

resource "aws_s3_bucket_public_access_block" "bucket" {
  for_each = local.buckets

  bucket                  = aws_s3_bucket.bucket[each.key].id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}

# Sin ACL: el dueño de los objetos es siempre la cuenta.
resource "aws_s3_bucket_ownership_controls" "bucket" {
  for_each = local.buckets

  bucket = aws_s3_bucket.bucket[each.key].id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# SSE-S3: sin KMS propio (CLAUDE.md, coste).
resource "aws_s3_bucket_server_side_encryption_configuration" "bucket" {
  for_each = local.buckets

  bucket = aws_s3_bucket.bucket[each.key].id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Los buckets de datos rechazan cualquier acceso sin TLS.
resource "aws_s3_bucket_policy" "solo_tls" {
  for_each = local.buckets_de_datos

  bucket = aws_s3_bucket.bucket[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "SoloConTls"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.bucket[each.key].arn, "${aws_s3_bucket.bucket[each.key].arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_s3_bucket_lifecycle_configuration" "datos" {
  for_each = local.buckets_de_datos

  bucket = aws_s3_bucket.bucket[each.key].id
  rule {
    id     = each.value.regla
    status = "Enabled"
    expiration {
      days = each.value.dias
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_s3_bucket_cors_configuration" "datos" {
  for_each = local.buckets_de_datos

  bucket = aws_s3_bucket.bucket[each.key].id
  cors_rule {
    allowed_headers = ["*"]
    allowed_methods = ["POST"]
    allowed_origins = local.origenes_web
    max_age_seconds = 3000
  }
}

resource "aws_s3_bucket_policy" "web" {
  for_each = local.buckets_web

  bucket = aws_s3_bucket.bucket[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = each.value.sid
      Effect    = "Allow"
      Principal = { Service = "cloudfront.amazonaws.com" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.bucket[each.key].arn}/*"
      Condition = {
        StringEquals = { "AWS:SourceArn" = "arn:aws:cloudfront::${local.cuenta}:distribution/${each.value.distribucion}" }
      }
    }]
  })
}

# Bloqueo de acceso público de toda la cuenta (mejora 04).
resource "aws_s3_account_public_access_block" "cuenta" {
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}
