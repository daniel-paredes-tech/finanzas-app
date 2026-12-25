# Despliegue de la web desde GitHub Actions sin claves (ADR 0032): GitHub
# demuestra quién es con un token OIDC y asume un rol de vida corta.

resource "aws_iam_openid_connect_provider" "github" {
  count = local.recursos_de_cuenta

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  # IAM ya no usa la huella para GitHub (confía en su CA), pero la API la guarda.
  thumbprint_list = ["ab9d0263244dd0326eb67015705a667e79cfe998"]

  tags = {
    Etapa    = "v2-02"
    Contexto = "web"
  }
}

locals {
  # El sub lleva los IDs inmutables del propietario y del repositorio
  # (un repo borrado y recreado con el mismo nombre no hereda el acceso).
  repo_github = "repo:daniel-paredes-tech@257599433/finanzas-app@1478602538"

  despliegues_github = {
    # Producción: solo desde una etiqueta de versión (v*).
    "produccion" = {
      web         = "web"
      descripcion = "Despliegue de la web de produccion desde GitHub Actions por OIDC, ADR 0032"
      sid         = "SoloEtiquetasDeVersionDesdeGitHubActions"
      condicion   = { StringLike = { "token.actions.githubusercontent.com:sub" = "${local.repo_github}:ref:refs/tags/v*" } }
    }
    # Staging: solo desde main.
    "staging" = {
      web         = "web-staging"
      descripcion = "Despliegue de la web de staging desde GitHub Actions por OIDC, ADR 0032"
      sid         = "SoloMainDesdeGitHubActions"
      condicion   = { StringEquals = { "token.actions.githubusercontent.com:sub" = "${local.repo_github}:ref:refs/heads/main" } }
    }
  }
}

resource "aws_iam_role" "github" {
  for_each = { for clave, d in local.despliegues_github : clave => d if local.recursos_de_cuenta == 1 }

  name        = "finanzas-github-${each.key}"
  description = each.value.descripcion

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = each.value.sid
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github[0].arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      # La audiencia siempre exacta; el sub, según el entorno.
      Condition = merge(
        each.value.condicion,
        {
          StringEquals = merge(
            { "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com" },
            lookup(each.value.condicion, "StringEquals", {}),
          )
        },
      )
    }]
  })

  tags = {
    Etapa    = "v2-02"
    Contexto = "web"
  }
}

# Solo subir y borrar su web e invalidar su distribución.
resource "aws_iam_role_policy" "github" {
  for_each = { for clave, d in local.despliegues_github : clave => d if local.recursos_de_cuenta == 1 }

  name = "finanzas-github-${each.key}-despliegue"
  role = aws_iam_role.github[each.key].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListarElBucketParaSync"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = aws_s3_bucket.bucket[each.value.web].arn
      },
      {
        Sid      = "SubirYBorrarLaWeb"
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:DeleteObject"]
        Resource = "${aws_s3_bucket.bucket[each.value.web].arn}/*"
      },
      {
        Sid      = "InvalidarSuDistribucion"
        Effect   = "Allow"
        Action   = ["cloudfront:CreateInvalidation", "cloudfront:GetDistribution"]
        Resource = aws_cloudfront_distribution.web[each.value.web].arn
      },
    ]
  })
}
