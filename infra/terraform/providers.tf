# El proveedor AWS: cómo se conecta Terraform a la cuenta.
provider "aws" {
  region  = local.region
  profile = "finanzas" # el mismo perfil que la CLI (CLAUDE.md, sección 4)

  # Etiquetas que se añaden a todo recurso que las admita.
  # Etapa y Contexto van en cada recurso. GestionadoPor pasó de "cli" a
  # "terraform" en el sub-bloque 10.6, al terminar la importación (ADR 0038).
  default_tags {
    tags = {
      Proyecto      = "finanzas-app"
      GestionadoPor = "terraform"
    }
  }
}
