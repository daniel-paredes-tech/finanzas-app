# Dónde se guarda el estado. La configuración es "parcial": los valores
# concretos llegan en terraform init -backend-config=entornos/produccion.backend.hcl
# (en una cuenta nueva, otro .hcl con su bucket). La réplica del 10.7 usó el mismo
# backend con otro workspace (ADR 0039, entorno.tf).
terraform {
  backend "s3" {}
}
