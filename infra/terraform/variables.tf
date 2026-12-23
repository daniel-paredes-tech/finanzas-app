# Los valores por defecto son los de producción (ADR 0038: sin .tfvars).
# La réplica los cambia en la línea de comandos: terraform plan -var region=...
variable "region" {
  description = "Región de AWS donde vive la app (ADR 0003)."
  type        = string
  default     = "eu-south-2"
}
