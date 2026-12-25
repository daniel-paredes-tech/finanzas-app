# Tablas de DynamoDB (docs/modelo-datos.md, ADR 0007). Contexto: plataforma.
# Protección contra borrado del lado de AWS (local.proteger_datos): prevent_destroy no admite
# variables y la réplica tiene que poder destruirse (ADR 0038).

resource "aws_dynamodb_table" "datos" {
  name                        = "finanzas-datos"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "PK"
  range_key                   = "SK"
  deletion_protection_enabled = local.proteger_datos

  # Outbox (CLAUDE.md 3.2): el publicador de eventos lee este stream.
  stream_enabled   = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "PK"
    type = "S"
  }
  attribute {
    name = "SK"
    type = "S"
  }
  attribute {
    name = "GSI1PK"
    type = "S"
  }
  attribute {
    name = "GSI1SK"
    type = "S"
  }

  # Índice disperso: solo lo llevan los ítems con GSI1PK.
  global_secondary_index {
    name            = "GSI1"
    projection_type = "ALL"
    key_schema {
      attribute_name = "GSI1PK"
      key_type       = "HASH"
    }
    key_schema {
      attribute_name = "GSI1SK"
      key_type       = "RANGE"
    }
    on_demand_throughput {
      max_read_request_units  = 25
      max_write_request_units = 25
    }
  }

  # Techo de gasto bajo demanda (etapa 2, coste).
  on_demand_throughput {
    max_read_request_units  = 50
    max_write_request_units = 25
  }

  # Copias continuas de 35 días (ADR 0029): los datos son reales.
  point_in_time_recovery {
    enabled                 = true
    recovery_period_in_days = 35
  }

  ttl {
    attribute_name = "expiraEn"
    enabled        = true
  }

  tags = {
    Etapa    = "1"
    Contexto = "plataforma"
  }
}

# Respuestas guardadas por la utilidad de idempotencia de Powertools (TTL 24 h).
resource "aws_dynamodb_table" "idempotencia" {
  name                        = "finanzas-idempotencia"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "id"
  deletion_protection_enabled = local.proteger_datos

  attribute {
    name = "id"
    type = "S"
  }

  on_demand_throughput {
    max_read_request_units  = 25
    max_write_request_units = 25
  }

  ttl {
    attribute_name = "expiration"
    enabled        = true
  }

  tags = {
    Etapa    = "1"
    Contexto = "plataforma"
  }
}
