# Estado de producción (ADR 0038). Se usa con:
#   terraform -chdir=infra/terraform init -backend-config=entornos/produccion.backend.hcl
bucket       = "finanzas-terraform-estado-81810f4e"
key          = "produccion/terraform.tfstate"
region       = "eu-south-2"
profile      = "finanzas"
encrypt      = true
use_lockfile = true
