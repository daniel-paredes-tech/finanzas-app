# El proveedor AWS: cómo se conecta Terraform a la cuenta.
provider "aws" {
  region  = var.region
  profile = "finanzas" # el mismo perfil que la CLI (CLAUDE.md, sección 4)

  # Etiquetas que se añaden a todo recurso que las admita.
  # Etapa y Contexto van en cada recurso. GestionadoPor sigue en "cli"
  # hasta el sub-bloque 10.6, para que la importación no muestre cambios.
  default_tags {
    tags = {
      Proyecto      = "finanzas-app"
      GestionadoPor = "cli"
    }
  }
}
