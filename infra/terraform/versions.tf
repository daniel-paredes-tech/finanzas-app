# Qué versiones de Terraform y del proveedor admite este código.
# Las versiones exactas que se usan quedan fijadas en .terraform.lock.hcl (se commitea).
terraform {
  # 1.10 es la primera con bloqueo nativo en S3 (use_lockfile).
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0" # cualquier 6.x, nunca un 7.0 que pueda romper algo
    }
    # Crea en local el zip provisional de las Lambdas (lambdas.tf).
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.0"
    }
  }
}
