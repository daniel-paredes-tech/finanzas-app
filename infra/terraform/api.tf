# API HTTP (API Gateway v2): rutas, integraciones con las Lambdas de API,
# autorizador JWT de Cognito, stage con throttling y log de acceso.

resource "aws_apigatewayv2_api" "api" {
  name          = "finanzas-api"
  description   = "API HTTP de finanzas-app"
  protocol_type = "HTTP"

  cors_configuration {
    allow_headers  = ["authorization", "content-type", "idempotency-key", "if-match", "if-none-match"]
    allow_methods  = ["DELETE", "GET", "POST", "PUT"]
    allow_origins  = local.origenes_web
    expose_headers = ["etag", "location"]
    max_age        = 300
  }

  tags = {
    Etapa    = "2"
    Contexto = "plataforma"
  }

  lifecycle {
    # scripts/apagar-app.sh apaga el endpoint en caliente: es el interruptor.
    ignore_changes = [disable_execute_api_endpoint]
  }
}

resource "aws_apigatewayv2_authorizer" "cognito" {
  api_id           = aws_apigatewayv2_api.api.id
  name             = "finanzas-cognito"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    issuer   = "https://${aws_cognito_user_pool.usuarios.endpoint}"
    audience = [aws_cognito_user_pool_client.cliente["web"].id, aws_cognito_user_pool_client.cliente["pruebas"].id]
  }
}

locals {
  # Una integración por Lambda de API. "condicion_cuenta" refleja si su permiso
  # de invocación lleva aws:SourceAccount (todas menos portabilidad).
  integraciones = {
    "transacciones-api" = { descripcion = "Lambda finanzas-transacciones-api", sid = "apigateway-finanzas-api-transacciones", rutas = "*/*/v1/transacciones*", condicion_cuenta = true }
    "recurrentes-api"   = { descripcion = null, sid = "apigateway-finanzas-api-recurrentes", rutas = "*/*/v1/recurrentes*", condicion_cuenta = true }
    "importacion-api"   = { descripcion = null, sid = "apigateway-finanzas-api-importaciones", rutas = "*/*/v1/importaciones/*", condicion_cuenta = true }
    "portabilidad-api"  = { descripcion = null, sid = "apigateway-finanzas-api-portabilidad", rutas = "*/*/v1/portabilidad/*", condicion_cuenta = false }
    "tickets-api"       = { descripcion = null, sid = "apigateway-finanzas-api-tickets", rutas = "*/*/v1/tickets*", condicion_cuenta = true }
    "informes-api"      = { descripcion = "Lambda finanzas-informes-api", sid = "apigateway-finanzas-api-informes", rutas = "*/GET/v1/informes/*", condicion_cuenta = true }
    "plantillas-api"    = { descripcion = "Lambda finanzas-plantillas-api", sid = "apigateway-finanzas-api-plantillas", rutas = "*/*/v1/plantillas*", condicion_cuenta = true }
    "presupuestos-api"  = { descripcion = null, sid = "apigateway-finanzas-api-presupuestos", rutas = "*/*/v1/presupuestos*", condicion_cuenta = true }
  }

  # Ruta -> Lambda que la atiende (contrato: contratos/api/openapi.yaml).
  rutas = {
    "DELETE /v1/plantillas/{id}"                         = "plantillas-api"
    "DELETE /v1/presupuestos/{categoria}"                = "presupuestos-api"
    "DELETE /v1/recurrentes/{id}"                        = "recurrentes-api"
    "DELETE /v1/tickets/{id}"                            = "tickets-api"
    "DELETE /v1/transacciones/{fecha}/{id}"              = "transacciones-api"
    "GET /v1/importaciones/{id}"                         = "importacion-api"
    "GET /v1/informes/comparativa"                       = "informes-api"
    "GET /v1/informes/evolucion"                         = "informes-api"
    "GET /v1/informes/proyeccion"                        = "informes-api"
    "GET /v1/informes/resumen"                           = "informes-api"
    "GET /v1/plantillas"                                 = "plantillas-api"
    "GET /v1/plantillas/{id}"                            = "plantillas-api"
    "GET /v1/portabilidad/exportaciones/{id}"            = "portabilidad-api"
    "GET /v1/portabilidad/importaciones/{id}"            = "portabilidad-api"
    "GET /v1/presupuestos"                               = "presupuestos-api"
    "GET /v1/presupuestos/{categoria}"                   = "presupuestos-api"
    "GET /v1/recurrentes"                                = "recurrentes-api"
    "GET /v1/recurrentes/{id}"                           = "recurrentes-api"
    "GET /v1/tickets"                                    = "tickets-api"
    "GET /v1/tickets/{id}"                               = "tickets-api"
    "GET /v1/transacciones"                              = "transacciones-api"
    "GET /v1/transacciones/{fecha}/{id}"                 = "transacciones-api"
    "POST /v1/importaciones/url-subida"                  = "importacion-api"
    "POST /v1/plantillas"                                = "plantillas-api"
    "POST /v1/portabilidad/exportaciones"                = "portabilidad-api"
    "POST /v1/portabilidad/importaciones/{id}/confirmar" = "portabilidad-api"
    "POST /v1/portabilidad/importaciones/url-subida"     = "portabilidad-api"
    "POST /v1/recurrentes"                               = "recurrentes-api"
    "POST /v1/tickets/url-subida"                        = "tickets-api"
    "POST /v1/transacciones"                             = "transacciones-api"
    "PUT /v1/plantillas/{id}"                            = "plantillas-api"
    "PUT /v1/presupuestos/{categoria}"                   = "presupuestos-api"
    "PUT /v1/recurrentes/{id}"                           = "recurrentes-api"
    "PUT /v1/transacciones/{fecha}/{id}"                 = "transacciones-api"
  }
}

resource "aws_apigatewayv2_integration" "lambda" {
  for_each = local.integraciones

  api_id                 = aws_apigatewayv2_api.api.id
  description            = each.value.descripcion
  integration_type       = "AWS_PROXY"
  integration_method     = "POST"
  integration_uri        = module.lambda[each.key].arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 12000
}

resource "aws_apigatewayv2_route" "ruta" {
  for_each = local.rutas

  api_id             = aws_apigatewayv2_api.api.id
  route_key          = each.key
  target             = "integrations/${aws_apigatewayv2_integration.lambda[each.value].id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# API Gateway solo puede invocar cada Lambda desde sus rutas.
resource "aws_lambda_permission" "api" {
  for_each = local.integraciones

  statement_id   = each.value.sid
  action         = "lambda:InvokeFunction"
  function_name  = module.lambda[each.key].nombre
  principal      = "apigateway.amazonaws.com"
  source_arn     = "${aws_apigatewayv2_api.api.execution_arn}/${each.value.rutas}"
  source_account = each.value.condicion_cuenta ? local.cuenta : null
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/apigateway/finanzas-api"
  retention_in_days = 7

  tags = {
    Etapa    = "2"
    Contexto = "plataforma"
  }
}

resource "aws_apigatewayv2_stage" "defecto" {
  api_id      = aws_apigatewayv2_api.api.id
  name        = "$default"
  auto_deploy = true

  # Throttling (CLAUDE.md, coste): 1 petición/s y ráfagas de 5 por defecto;
  # las lecturas (GET), 5/s y ráfagas de 10.
  default_route_settings {
    throttling_burst_limit = 5
    throttling_rate_limit  = 1
  }

  dynamic "route_settings" {
    for_each = [for ruta in keys(local.rutas) : ruta if startswith(ruta, "GET ")]
    content {
      route_key              = route_settings.value
      throttling_burst_limit = 10
      throttling_rate_limit  = 5
    }
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api.arn
    # Texto literal y no jsonencode: jsonencode ordenaría las claves.
    format = "{\"requestId\":\"$context.requestId\",\"time\":\"$context.requestTime\",\"routeKey\":\"$context.routeKey\",\"status\":\"$context.status\",\"latencyMs\":\"$context.responseLatency\",\"integrationStatus\":\"$context.integrationStatus\",\"integrationLatencyMs\":\"$context.integrationLatency\",\"integrationError\":\"$context.integrationErrorMessage\",\"error\":\"$context.error.message\"}"
  }

  tags = {
    Etapa    = "2"
    Contexto = "plataforma"
  }

  # Las rutas se crean antes que el stage las publique.
  depends_on = [aws_apigatewayv2_route.ruta]
}
