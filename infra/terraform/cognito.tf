# Cognito: el pool de usuarios (datos reales de personas), sus dos clientes
# y los triggers del alta con código de invitación (ADR 0030).
# El parámetro SSM con el hash del código queda fuera de Terraform: lo crea y
# lo cambia scripts/codigo-invitacion.sh (y apagar-app.sh), y deriva de un secreto.

resource "aws_cognito_user_pool" "usuarios" {
  name                = "finanzas-usuarios"
  user_pool_tier      = "LITE"
  deletion_protection = local.proteger_datos ? "ACTIVE" : "INACTIVE"

  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]

  username_configuration {
    case_sensitive = false
  }

  # MFA opcional con app de autenticación (TOTP).
  mfa_configuration = "OPTIONAL"
  software_token_mfa_configuration {
    enabled = true
  }

  password_policy {
    minimum_length                   = 8
    require_lowercase                = true
    require_uppercase                = true
    require_numbers                  = true
    require_symbols                  = false
    temporary_password_validity_days = 3
  }

  sign_in_policy {
    allowed_first_auth_factors = ["PASSWORD"]
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  user_attribute_update_settings {
    attributes_require_verification_before_update = ["email"]
  }

  email_configuration {
    email_sending_account = "COGNITO_DEFAULT"
  }

  verification_message_template {
    default_email_option = "CONFIRM_WITH_CODE"
    email_subject        = "Tu código para finanzas-app"
    email_message        = "Hola. Tu código para confirmar tu email en finanzas-app es {####}. Si no te has registrado, ignora este mensaje."
  }

  # scripts/invitar-persona.sh (admin-create-user), con la URL de la web.
  admin_create_user_config {
    allow_admin_create_user_only = false
    invite_message_template {
      email_subject = "Tu acceso a finanzas-app"
      # El SMS no se usa (no hay teléfonos), pero CreateUserPool exige un texto de 6
      # caracteres o más: sin él, el proveedor manda "" y crear el pool falla (10.7).
      sms_message   = "finanzas-app: usuario {username}, contraseña temporal {####}"
      email_message = "Hola. Tu usuario es {username} y tu contraseña temporal es {####}. Caduca en 3 días. Entra en https://${aws_cloudfront_distribution.web["web"].domain_name} y elige una contraseña nueva la primera vez."
    }
  }

  # ARNs construidos como texto, no module.lambda[...].arn: esas Lambdas
  # necesitan el ID del pool (ID_USER_POOL y su política), y referenciarlas
  # aquí crearía un ciclo. El ARN de una Lambda se puede predecir por su
  # nombre; el ID del pool no (lo genera AWS), así que el ciclo se rompe aquí.
  lambda_config {
    pre_sign_up       = "arn:aws:lambda:${local.region}:${local.cuenta}:function:finanzas-pre-registro"
    post_confirmation = "arn:aws:lambda:${local.region}:${local.cuenta}:function:finanzas-tras-confirmar"
  }

  tags = {
    Etapa    = "3"
    Contexto = "plataforma"
  }
}

locals {
  # Lo que cambia entre los dos clientes (sin secreto: son clientes públicos).
  # "escritura" nunca lleva email: con él, un token robado bastaría para quedarse con la
  # cuenta (ADR 0041). El alta no lo necesita: el usuario ya es el email.
  clientes_cognito = {
    web = {
      nombre     = "finanzas-web"
      flujos     = ["ALLOW_REFRESH_TOKEN_AUTH", "ALLOW_USER_SRP_AUTH"]
      escritura  = ["locale"]
      validez    = { acceso = 60, id = 60, refresco = 30 }
      unidad_ref = "days"
    }
    # Solo para los scripts de prueba (ADMIN_USER_PASSWORD_AUTH, tokens cortos).
    pruebas = {
      nombre     = "finanzas-pruebas"
      flujos     = ["ALLOW_ADMIN_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
      escritura  = ["locale"]
      validez    = { acceso = 15, id = 15, refresco = 60 }
      unidad_ref = "minutes"
    }
  }
}

resource "aws_cognito_user_pool_client" "cliente" {
  for_each = local.clientes_cognito

  name         = each.value.nombre
  user_pool_id = aws_cognito_user_pool.usuarios.id

  explicit_auth_flows           = each.value.flujos
  prevent_user_existence_errors = "ENABLED"
  enable_token_revocation       = true
  auth_session_validity         = 3
  read_attributes               = ["email", "email_verified"]
  write_attributes              = each.value.escritura

  access_token_validity  = each.value.validez.acceso
  id_token_validity      = each.value.validez.id
  refresh_token_validity = each.value.validez.refresco
  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = each.value.unidad_ref
  }
}

# Cognito solo puede invocar los triggers desde este pool.
resource "aws_lambda_permission" "cognito" {
  for_each = toset(["pre-registro", "tras-confirmar"])

  statement_id   = "cognito-finanzas-usuarios"
  action         = "lambda:InvokeFunction"
  function_name  = module.lambda[each.key].nombre
  principal      = "cognito-idp.amazonaws.com"
  source_arn     = aws_cognito_user_pool.usuarios.arn
  source_account = local.cuenta
}
