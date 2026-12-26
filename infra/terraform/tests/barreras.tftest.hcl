# Barreras de arquitectura sobre la infraestructura real (ADR 0040).
# mock_provider inventa las respuestas del proveedor: se evalúa el código de verdad
# sin credenciales y sin crear nada. Se ejecutan con `make terraform`.
# Las políticas de las Lambdas (politicas/lambda) las vigilan los tests de Python.

mock_provider "archive" {}

mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  # El proveedor valida el formato de los ARN aunque sean simulados.
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:eu-south-2:123456789012:prueba" }
  }
  mock_resource "aws_sqs_queue" {
    defaults = { arn = "arn:aws:sqs:eu-south-2:123456789012:prueba" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:eu-south-2:123456789012:function:prueba" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/prueba" }
  }
  mock_resource "aws_iam_policy" {
    defaults = { arn = "arn:aws:iam::123456789012:policy/prueba" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::prueba" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:eu-south-2:123456789012:log-group:prueba" }
  }
  mock_resource "aws_cloudwatch_event_bus" {
    defaults = { arn = "arn:aws:events:eu-south-2:123456789012:event-bus/prueba" }
  }
  mock_resource "aws_cloudwatch_event_rule" {
    defaults = { arn = "arn:aws:events:eu-south-2:123456789012:rule/prueba" }
  }
  mock_resource "aws_cloudfront_distribution" {
    defaults = { arn = "arn:aws:cloudfront::123456789012:distribution/PRUEBA" }
  }
  mock_resource "aws_iam_openid_connect_provider" {
    defaults = { arn = "arn:aws:iam::123456789012:oidc-provider/prueba" }
  }
  mock_resource "aws_apigatewayv2_api" {
    defaults = { execution_arn = "arn:aws:execute-api:eu-south-2:123456789012:prueba" }
  }
  mock_resource "aws_cognito_user_pool" {
    defaults = { arn = "arn:aws:cognito-idp:eu-south-2:123456789012:userpool/eu-south-2_prueba" }
  }
  mock_resource "aws_dynamodb_table" {
    defaults = {
      arn        = "arn:aws:dynamodb:eu-south-2:123456789012:table/prueba"
      stream_arn = "arn:aws:dynamodb:eu-south-2:123456789012:table/prueba/stream/2026-01-01T00:00:00.000"
    }
  }
  mock_resource "aws_scheduler_schedule_group" {
    defaults = { arn = "arn:aws:scheduler:eu-south-2:123456789012:schedule-group/finanzas-app" }
  }
}

variables {
  emails_presupuesto = ["prueba@example.com"]
  email_corte        = "prueba@example.com"
}

run "contrato" {
  module {
    source = "./tests/contrato"
  }

  # Si la lectura del contrato fallara en silencio, las demás reglas pasarían vacías.
  assert {
    condition = (
      length(output.rutas_get) == 17 &&
      contains(output.cabeceras_peticion, "if-match") &&
      contains(output.cabeceras_expuestas, "etag")
    )
    error_message = "No se ha leído bien contratos/api/openapi.yaml (o han cambiado sus GET: actualiza el 17)."
  }
}

run "infraestructura" {
  command = apply

  # --- FF-14: mínimo privilegio en los roles que no son de Lambda ---
  assert {
    condition = alltrue(flatten([
      for politica in concat(
        values(aws_iam_role_policy.scheduler)[*].policy,
        values(aws_iam_role_policy.github)[*].policy,
        aws_iam_role_policy.budgets_accion[*].policy,
        ) : [
        for s in jsondecode(politica).Statement :
        !contains(flatten([s.Resource]), "*") && !anytrue([for a in flatten([s.Action]) : endswith(a, "*")])
        if s.Effect == "Allow"
      ]
    ]))
    error_message = "FF-14: un rol de Scheduler, GitHub o Budgets tiene un comodín en Action o Resource."
  }

  # Ni plantillas huérfanas ni Lambdas sin plantilla: los tests de Python leen las plantillas.
  assert {
    condition = (
      toset([for f in fileset("politicas/lambda", "*.json.tftpl") : "finanzas-${trimsuffix(f, ".json.tftpl")}"]) ==
      toset([for l in module.lambda : l.nombre])
    )
    error_message = "FF-14: las plantillas de politicas/lambda no son exactamente las de las Lambdas."
  }

  # --- FF-15: el Scheduler fija el ARN del GRUPO y la cuenta (fallo de la etapa 9) ---
  assert {
    condition = alltrue(flatten([
      for rol in aws_iam_role.scheduler : [
        for s in jsondecode(rol.assume_role_policy).Statement :
        try(s.Condition.ArnEquals["aws:SourceArn"], "") == "arn:aws:scheduler:eu-south-2:123456789012:schedule-group/finanzas-app" &&
        try(s.Condition.StringEquals["aws:SourceAccount"], "") == "123456789012"
      ]
    ]))
    error_message = "FF-15: la confianza del Scheduler debe fijar el ARN del grupo finanzas-app y la cuenta."
  }

  # --- FF-16: todas las Lambdas en el corte de emergencia (ADR 0019) ---
  assert {
    condition = (
      toset(aws_budgets_budget_action.corte[0].definition[0].iam_action_definition[0].roles) == toset([for l in module.lambda : l.rol_nombre]) &&
      length(flatten([for s in jsondecode(aws_iam_role_policy.budgets_accion[0].policy).Statement : s.Resource])) == length(module.lambda)
    )
    error_message = "FF-16: alguna Lambda ha quedado fuera del corte de Budgets."
  }

  # --- FF-22: la CSP y HSTS no se relajan (ADR 0014 y 0034) ---
  assert {
    condition = alltrue([
      for csp in [aws_cloudfront_response_headers_policy.cabeceras.security_headers_config[0].content_security_policy[0].content_security_policy] :
      startswith(csp, "default-src 'none';") &&
      strcontains(csp, "; style-src 'self';") &&
      strcontains(csp, "; frame-ancestors 'none';") &&
      !strcontains(csp, "'unsafe-")
    ])
    error_message = "FF-22: la CSP de CloudFront se ha relajado."
  }

  assert {
    condition     = aws_cloudfront_response_headers_policy.cabeceras.security_headers_config[0].strict_transport_security[0].access_control_max_age_sec > 0
    error_message = "FF-22: falta HSTS."
  }

  assert {
    condition = alltrue([
      for csp in [aws_cloudfront_response_headers_policy.cabeceras.security_headers_config[0].content_security_policy[0].content_security_policy] :
      !strcontains(csp, "*") && !strcontains(csp, "https: ") && !strcontains(csp, "https:;") &&
      alltrue([for clave in ["importaciones", "portabilidad", "tickets"] : strcontains(csp, " https://${aws_s3_bucket.bucket[clave].bucket_regional_domain_name}")])
    ])
    error_message = "FF-22: connect-src debe nombrar cada bucket de subida, sin comodines."
  }

  # --- FF-23: el CORS cubre el contrato ---
  assert {
    condition     = length(setsubtract(run.contrato.cabeceras_peticion, aws_apigatewayv2_api.api.cors_configuration[0].allow_headers)) == 0
    error_message = "FF-23: falta en allow_headers una cabecera del contrato."
  }

  assert {
    condition     = length(setsubtract(run.contrato.cabeceras_expuestas, aws_apigatewayv2_api.api.cors_configuration[0].expose_headers)) == 0
    error_message = "FF-23: falta en expose_headers una cabecera que lee el frontend."
  }

  assert {
    condition     = length(setsubtract(run.contrato.metodos, aws_apigatewayv2_api.api.cors_configuration[0].allow_methods)) == 0
    error_message = "FF-23: falta en allow_methods un método del contrato."
  }

  # scripts/cors-desarrollo.sh envía infra/apigateway/cors.json: debe decir lo mismo que api.tf.
  assert {
    condition = alltrue([
      for json in [jsondecode(file("../apigateway/cors.json"))] :
      toset(json.AllowHeaders) == toset(aws_apigatewayv2_api.api.cors_configuration[0].allow_headers) &&
      toset(json.AllowMethods) == toset(aws_apigatewayv2_api.api.cors_configuration[0].allow_methods) &&
      toset(json.ExposeHeaders) == toset(aws_apigatewayv2_api.api.cors_configuration[0].expose_headers) &&
      json.MaxAge == aws_apigatewayv2_api.api.cors_configuration[0].max_age
    ])
    error_message = "infra/apigateway/cors.json no coincide con el CORS de api.tf: cambia los dos."
  }

  # --- FF-25: throttling y logs de acceso (ADR 0019) ---
  assert {
    condition = (
      aws_apigatewayv2_stage.defecto.default_route_settings[0].throttling_rate_limit == 1 &&
      aws_apigatewayv2_stage.defecto.default_route_settings[0].throttling_burst_limit == 5
    )
    error_message = "FF-25: el throttling por defecto debe ser 1 por segundo y ráfaga 5."
  }

  assert {
    condition     = toset([for r in aws_apigatewayv2_stage.defecto.route_settings : r.route_key]) == run.contrato.rutas_get
    error_message = "FF-25: las rutas con ajuste propio deben ser exactamente los GET del contrato."
  }

  assert {
    condition     = alltrue([for r in aws_apigatewayv2_stage.defecto.route_settings : r.throttling_rate_limit == 5 && r.throttling_burst_limit == 10])
    error_message = "FF-25: cada GET debe tener 5 por segundo y ráfaga 10."
  }

  assert {
    condition = !anytrue([
      for r in concat(
        [for r in aws_apigatewayv2_stage.defecto.route_settings : r.detailed_metrics_enabled],
        [for r in aws_apigatewayv2_stage.defecto.default_route_settings : r.detailed_metrics_enabled],
      ) : r == true
    ])
    error_message = "FF-25: las métricas detalladas se cobran."
  }

  assert {
    condition = (
      can(jsondecode(aws_apigatewayv2_stage.defecto.access_log_settings[0].format)) &&
      !strcontains(aws_apigatewayv2_stage.defecto.access_log_settings[0].format, "$context.identity.") &&
      !strcontains(aws_apigatewayv2_stage.defecto.access_log_settings[0].format, "$context.authorizer.")
    )
    error_message = "FF-25: el log de acceso debe ser JSON y no llevar IP, agente ni usuario."
  }

  # --- Los buckets de producción guardan datos reales: cambiar un nombre los recrearía ---
  assert {
    condition = jsonencode({ for clave, b in aws_s3_bucket.bucket : clave => b.bucket }) == jsonencode({
      "importaciones" = "finanzas-importaciones-48109cfd"
      "portabilidad"  = "finanzas-portabilidad-5b8e2c71"
      "tickets"       = "finanzas-tickets-340cec2e"
      "web"           = "finanzas-web-79d2d087"
      "web-staging"   = "finanzas-web-staging-5edb5483"
    })
    error_message = "Ha cambiado el nombre de un bucket de producción: Terraform lo borraría y crearía otro."
  }

  # --- ADR 0041: el email no se cambia con el token de la persona ---
  # Quien robara un token pondría su email y se quedaría la cuenta con "he olvidado mi contraseña".
  # Lista exacta: vacía o sin definir, Cognito deja escribir todos los atributos estándar.
  assert {
    condition     = alltrue([for c in aws_cognito_user_pool_client.cliente : try(c.write_attributes == toset(["locale"]), false)])
    error_message = "ADR 0041: un cliente de Cognito puede escribir algo más que locale (con email, un token robado basta para quedarse con la cuenta)."
  }

  assert {
    condition     = length(setintersection(values(local.entornos["default"].sufijos_buckets), values(local.entornos["cuenta-nueva"].sufijos_buckets))) == 0
    error_message = "La cuenta nueva no puede reutilizar nombres de bucket de la actual."
  }
}
