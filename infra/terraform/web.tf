# La web (ADR 0014) y su copia de staging (ADR 0033): CloudFront delante de un
# bucket privado al que solo entra con Origin Access Control, y una política
# de cabeceras de seguridad común. Misma clave que los buckets de buckets.tf.

locals {
  webs = {
    "web" = {
      comentario = "Web de finanzas-app, etapa 4, ADR 0014"
      oac        = "finanzas-web-oac"
      oac_desc   = "CloudFront lee el bucket privado finanzas-web, etapa 4"
      origen     = "finanzas-web-s3"
      etapa      = "4"
      contexto   = "plataforma"
    }
    "web-staging" = {
      comentario = "Web de staging de finanzas-app, mejora 02, ADR 0033"
      oac        = "finanzas-web-staging-oac"
      oac_desc   = "Acceso de la distribucion de staging al bucket finanzas-web-staging (mejora 02, ADR 0033)"
      origen     = "finanzas-web-staging-s3"
      etapa      = "v2-02"
      contexto   = "web"
    }
  }

  # A dónde puede conectarse la web (CSP connect-src): la API, Cognito y la
  # subida directa a los buckets de datos.
  # La URL de la API no puede ser una referencia: habría un ciclo (la API admite
  # en su CORS el dominio de CloudFront, la distribución usa esta política y la
  # política necesitaría la URL de la API). Se lee con un data source por nombre:
  # en un entorno nuevo, el primer apply crea la API sin ella en la CSP y el
  # segundo la añade (ADR 0039).
  url_api = [for id in data.aws_apigatewayv2_apis.api.ids : "https://${id}.execute-api.${local.region}.amazonaws.com"]
  conexiones_web = concat(
    local.url_api,
    ["https://cognito-idp.${local.region}.amazonaws.com"],
    [for clave in ["importaciones", "tickets", "portabilidad"] : "https://${aws_s3_bucket.bucket[clave].bucket_regional_domain_name}"],
  )
}

data "aws_apigatewayv2_apis" "api" {
  name          = "finanzas-api"
  protocol_type = "HTTP"
}

resource "aws_cloudfront_origin_access_control" "web" {
  for_each = local.webs

  name                              = replace(each.value.oac, "finanzas-", "${local.prefijo_global}-")
  description                       = each.value.oac_desc
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_response_headers_policy" "cabeceras" {
  name    = "${local.prefijo_global}-cabeceras-seguridad"
  comment = "Cabeceras de seguridad de la web de finanzas-app, ADR 0014"

  security_headers_config {
    content_security_policy {
      override                = true
      content_security_policy = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src ${join(" ", local.conexiones_web)}; manifest-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; upgrade-insecure-requests; require-trusted-types-for 'script'"
    }
    content_type_options {
      override = true
    }
    frame_options {
      frame_option = "DENY"
      override     = true
    }
    referrer_policy {
      referrer_policy = "strict-origin-when-cross-origin"
      override        = true
    }
    strict_transport_security {
      access_control_max_age_sec = 31536000
      include_subdomains         = false
      preload                    = false
      override                   = true
    }
  }

  custom_headers_config {
    items {
      header   = "Cross-Origin-Opener-Policy"
      value    = "same-origin"
      override = true
    }
    items {
      header   = "Cross-Origin-Resource-Policy"
      value    = "same-origin"
      override = true
    }
    items {
      header   = "Permissions-Policy"
      value    = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
      override = true
    }
  }

  remove_headers_config {
    items {
      header = "Server"
    }
  }
}

resource "aws_cloudfront_distribution" "web" {
  for_each = local.webs

  comment             = each.value.comentario
  enabled             = true
  is_ipv6_enabled     = true
  http_version        = "http2and3"
  price_class         = "PriceClass_100" # solo Europa y Norteamérica: lo más barato
  default_root_object = "index.html"

  origin {
    origin_id                = each.value.origen
    domain_name              = aws_s3_bucket.bucket[each.key].bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.web[each.key].id
  }

  default_cache_behavior {
    target_origin_id           = each.value.origen
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = "658327ea-f89d-4fab-a63d-7e88639e58f6" # gestionada por AWS: CachingOptimized
    response_headers_policy_id = aws_cloudfront_response_headers_policy.cabeceras.id
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  # Certificado por defecto de *.cloudfront.net (sin dominio propio: ADR 0014).
  viewer_certificate {
    cloudfront_default_certificate = true
    minimum_protocol_version       = "TLSv1"
  }

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }
}
