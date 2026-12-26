# Un mismo código, varios entornos (ADR 0039). El entorno sale del workspace de
# Terraform y no de una variable: la configuración de la réplica no se puede
# aplicar por error sobre el estado de producción, y un workspace desconocido
# falla en el plan (no hay clave en el mapa).
#
#   default -> producción (eu-south-2), el estado de siempre.
#   replica -> copia temporal en eu-west-1 (sub-bloque 10.7), mismo bucket de
#              estado con la clave env:/replica/..., para destruirse al terminar.
#   cuenta-nueva -> la mudanza (hacia 03/2027), con otro bucket de estado.
locals {
  entornos = {
    default = {
      region         = "eu-south-2"
      proteger_datos = true
      prefijo_global = "finanzas"
      de_cuenta      = true
      sufijos_buckets = {
        "importaciones" = "48109cfd"
        "portabilidad"  = "5b8e2c71"
        "tickets"       = "340cec2e"
        "web"           = "79d2d087"
        "web-staging"   = "5edb5483"
      }
    }
    # La cuenta a la que se muda la app: igual que producción salvo los buckets.
    # Sus nombres son únicos en todo S3 y los antiguos siguen ocupados mientras
    # exista la cuenta actual.
    cuenta-nueva = {
      region         = "eu-south-2"
      proteger_datos = true
      prefijo_global = "finanzas"
      de_cuenta      = true
      sufijos_buckets = {
        "importaciones" = "bfd0e984"
        "portabilidad"  = "90ff562d"
        "tickets"       = "bfa90c31"
        "web"           = "7a195e78"
        "web-staging"   = "158ce70d"
      }
    }
    replica = {
      region         = "eu-west-1"
      proteger_datos = false
      prefijo_global = "finanzas-replica"
      de_cuenta      = false
      sufijos_buckets = {
        "importaciones" = "48109cfd"
        "portabilidad"  = "5b8e2c71"
        "tickets"       = "340cec2e"
        "web"           = "79d2d087"
        "web-staging"   = "5edb5483"
      }
    }
  }
  entorno = local.entornos[terraform.workspace]

  region = local.entorno.region
  # Protección contra borrado del lado de AWS en lo que guarda datos reales.
  proteger_datos = local.entorno.proteger_datos
  # Prefijo de los nombres globales de la cuenta (IAM, buckets de S3, piezas
  # de CloudFront). Los regionales (Lambda, DynamoDB, SQS, API...) se llaman
  # igual en las dos regiones sin chocar.
  prefijo_global = local.entorno.prefijo_global
  # Lo que existe una sola vez por cuenta (presupuesto, OIDC de GitHub, bloqueo
  # público de S3, anomalías, Access Analyzer) solo lo crea producción.
  recursos_de_cuenta = local.entorno.de_cuenta ? 1 : 0
}
