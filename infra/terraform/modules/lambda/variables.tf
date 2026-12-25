# Entradas del módulo: lo que cambia de una Lambda a otra.
# Lo que es igual en las 29 (runtime, arquitectura, retención de logs,
# quién asume el rol) está fijo en main.tf y no se puede tocar desde fuera.

variable "nombre" {
  description = "Nombre completo de la función, del rol, de su política y del grupo de logs (finanzas-...)."
  type        = string
}

variable "descripcion" {
  description = "Descripción de la función (vacía si no tiene)."
  type        = string
  default     = ""
}

variable "descripcion_rol" {
  description = "Descripción del rol de ejecución."
  type        = string
}

variable "handler" {
  description = "Ruta del handler dentro del paquete (contextos.<contexto>.entrada.<archivo>.handler)."
  type        = string
}

variable "memoria" {
  description = "Memoria en MB."
  type        = number
  default     = 256
}

variable "timeout" {
  description = "Tiempo máximo de ejecución en segundos."
  type        = number
}

variable "trazas" {
  description = "Modo de X-Ray: Active o PassThrough."
  type        = string
  default     = "Active"

  validation {
    condition     = contains(["Active", "PassThrough"], var.trazas)
    error_message = "trazas debe ser Active o PassThrough."
  }
}

variable "capas" {
  description = "ARNs de las capas (Powertools)."
  type        = list(string)
}

variable "variables" {
  description = "Variables de entorno. Nunca secretos: solo nombres de recursos y ajustes."
  type        = map(string)
}

variable "politica" {
  description = "Documento JSON de la política en línea del rol (mínimo privilegio)."
  type        = string
}

variable "paquete_inicial" {
  description = "Zip con el que se crea la función. Solo se usa al crearla: el código real lo despliega scripts/empaquetar-lambda.sh."
  type        = string
}

variable "asincrona" {
  description = "Invocación asíncrona (EventBridge, S3, Scheduler): edad máxima del evento y ARN de la cola de fallidos. null si la Lambda no se invoca así."
  type = object({
    edad_maxima       = number
    cola_fallidos_arn = string
  })
  default = null
}

variable "etiquetas" {
  description = "Etapa y Contexto. Proyecto y GestionadoPor llegan por default_tags del proveedor."
  type        = map(string)
}

variable "nombre_rol" {
  description = "Nombre del rol de IAM (global en la cuenta). Por defecto, el de la función."
  type        = string
  default     = null
}
