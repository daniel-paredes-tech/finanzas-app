# Barreras del módulo que crea cada Lambda (ADR 0040), con el proveedor simulado.
mock_provider "aws" {
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/finanzas-prueba" }
  }
}

run "lambda" {
  command = apply

  module {
    source = "./modules/lambda"
  }

  variables {
    nombre          = "finanzas-prueba"
    descripcion_rol = "Rol de prueba"
    handler         = "prueba.handler"
    timeout         = 10
    capas           = []
    variables       = {}
    politica        = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    paquete_inicial = "prueba.zip"
    etiquetas       = { Etapa = "0", Contexto = "prueba" }
  }

  # --- FF-15: un rol de Lambda solo confía en Lambda ---
  assert {
    condition     = jsonencode([for s in jsondecode(aws_iam_role.rol.assume_role_policy).Statement : s.Principal]) == jsonencode([{ Service = "lambda.amazonaws.com" }])
    error_message = "FF-15: el rol de una Lambda solo puede confiar en lambda.amazonaws.com."
  }

  assert {
    condition     = aws_cloudwatch_log_group.logs.retention_in_days == 7
    error_message = "Los logs de las Lambdas se guardan 7 días (CLAUDE.md, coste)."
  }
}
