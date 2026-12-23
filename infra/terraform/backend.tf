# Dónde se guarda el estado. La configuración es "parcial": los valores
# concretos llegan en terraform init -backend-config=entornos/<entorno>.backend.hcl,
# para que producción y la réplica usen el mismo código con estados distintos.
terraform {
  backend "s3" {}
}
