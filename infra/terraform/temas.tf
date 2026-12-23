# Temas SNS (ADR 0038). Las suscripciones de email quedan fuera de Terraform: llevan emails
# reales y necesitan confirmación humana. Ambos temas usan la política por defecto.

locals {
  temas = {
    # Alarmas de CloudWatch para el propietario (etapa 6).
    "alarmas" = { etapa = "6", contexto = "plataforma", clave_kms = null }
    # Emails de presupuestos y del resumen con IA, filtrados por persona (etapa 7, ADR 0026).
    # Clave gestionada por AWS (sin coste, no es un KMS propio).
    "avisos" = { etapa = "7", contexto = "presupuestos", clave_kms = "alias/aws/sns" }
  }
}

resource "aws_sns_topic" "tema" {
  for_each = local.temas

  name              = "finanzas-${each.key}"
  kms_master_key_id = each.value.clave_kms

  tags = {
    Etapa    = each.value.etapa
    Contexto = each.value.contexto
  }
}
