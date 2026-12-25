# Control del gasto (ADR 0019): el presupuesto mensual con sus avisos y la
# acción de corte, que adjunta un Deny a los roles de las 29 Lambdas si el
# gasto real pasa de 10 USD.

# Datos personales: sus valores van en avisos.auto.tfvars (ignorado por Git;
# plantilla en avisos.auto.tfvars.example), nunca en el código.
variable "emails_presupuesto" {
  description = "Emails que reciben los avisos del presupuesto (1 y 3 USD reales, 3 USD previstos)."
  type        = list(string)
  sensitive   = true
}

variable "email_corte" {
  description = "Email al que avisa Budgets cuando ejecuta la acción de corte (y que recibe el resumen de anomalías de coste)."
  type        = string
  sensitive   = true
}

resource "aws_budgets_budget" "mensual" {
  count = local.recursos_de_cuenta

  name              = "finanzas-presupuesto-mensual"
  budget_type       = "COST"
  limit_amount      = "3.0"
  limit_unit        = "USD"
  time_unit         = "MONTHLY"
  time_period_start = "2026-11-01_00:00"

  # Coste real: sin contar créditos ni reembolsos (los créditos lo esconderían).
  cost_types {
    include_credit             = false
    include_refund             = false
    include_discount           = true
    include_other_subscription = true
    include_recurring          = true
    include_subscription       = true
    include_support            = true
    include_tax                = true
    include_upfront            = true
    use_amortized              = false
    use_blended                = false
  }

  dynamic "notification" {
    for_each = [
      { tipo = "ACTUAL", umbral = 1 },
      { tipo = "ACTUAL", umbral = 3 },
      { tipo = "FORECASTED", umbral = 3 },
    ]
    content {
      notification_type          = notification.value.tipo
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value.umbral
      threshold_type             = "ABSOLUTE_VALUE"
      subscriber_email_addresses = var.emails_presupuesto
    }
  }

  tags = {
    Etapa    = "0"
    Contexto = "plataforma"
  }
}

# El corte: un Deny de todo lo que gasta, para adjuntar a las Lambdas.
resource "aws_iam_policy" "cortar_app" {
  count = local.recursos_de_cuenta

  name        = "finanzas-cortar-app"
  description = "Corte de emergencia del gasto, Deny para las Lambdas, ADR 0019"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "CorteDeEmergenciaDelGasto"
      Effect   = "Deny"
      Action   = ["dynamodb:*", "events:PutEvents", "s3:*", "sqs:SendMessage", "sqs:ReceiveMessage", "bedrock:*"]
      Resource = "*" # un Deny amplio es lo que se busca: cortar todo
    }]
  })

  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}

resource "aws_iam_role" "budgets_accion" {
  count = local.recursos_de_cuenta

  name        = "finanzas-budgets-accion"
  description = "Lo asume AWS Budgets para adjuntar finanzas-cortar-app, ADR 0019"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "SoloBudgetsAsumeElRol"
      Effect    = "Allow"
      Principal = { Service = "budgets.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.cuenta } }
    }]
  })

  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}

# Solo puede adjuntar o quitar finanzas-cortar-app, y solo a los roles de las Lambdas.
resource "aws_iam_role_policy" "budgets_accion" {
  count = local.recursos_de_cuenta

  name = "finanzas-budgets-accion"
  role = aws_iam_role.budgets_accion[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "SoloAdjuntarElCorteALasLambdasDelProyecto"
      Effect    = "Allow"
      Action    = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
      Resource  = [for lambda in module.lambda : lambda.rol_arn]
      Condition = { ArnEquals = { "iam:PolicyARN" = aws_iam_policy.cortar_app[0].arn } }
    }]
  })
}

resource "aws_budgets_budget_action" "corte" {
  count = local.recursos_de_cuenta

  budget_name        = aws_budgets_budget.mensual[0].name
  action_type        = "APPLY_IAM_POLICY"
  approval_model     = "AUTOMATIC"
  notification_type  = "ACTUAL"
  execution_role_arn = aws_iam_role.budgets_accion[0].arn

  action_threshold {
    action_threshold_type  = "ABSOLUTE_VALUE"
    action_threshold_value = 10
  }

  definition {
    iam_action_definition {
      policy_arn = aws_iam_policy.cortar_app[0].arn
      roles      = [for lambda in module.lambda : lambda.rol_nombre]
    }
  }

  subscriber {
    subscription_type = "EMAIL"
    address           = var.email_corte
  }

  # Se creó sin etiquetas; se añaden al importarla (convención de CLAUDE.md).
  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}

# Detección de anomalías de coste (etapa 6): resumen diario por email si una
# anomalía pasa de 1 USD de impacto. El monitor de servicios lo crea la propia
# cuenta y solo puede haber uno, así que queda fuera de Terraform: aquí solo se
# referencia (en una cuenta nueva, su ARN cambia).
locals {
  monitor_anomalias = "arn:aws:ce::${local.cuenta}:anomalymonitor/7faa5264-a98d-429f-929e-3d41f06d1c05"
}

resource "aws_ce_anomaly_subscription" "anomalias" {
  count = local.recursos_de_cuenta

  name             = "finanzas-anomalias"
  frequency        = "DAILY"
  monitor_arn_list = [local.monitor_anomalias]

  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      values        = ["1"]
      match_options = ["GREATER_THAN_OR_EQUAL"]
    }
  }

  subscriber {
    type    = "EMAIL"
    address = var.email_corte
  }

  tags = {
    Etapa    = "6"
    Contexto = "plataforma"
  }
}
