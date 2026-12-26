# Módulo de apoyo de los tests: lo que el contrato OpenAPI exige a la API.
# No crea nada; solo lee contratos/api/openapi.yaml.
locals {
  openapi = yamldecode(file("${path.module}/../../../../contratos/api/openapi.yaml"))
  metodos = ["get", "post", "put", "delete", "patch"]

  operaciones = flatten([
    for ruta, item in local.openapi.paths : [
      for metodo, operacion in item : {
        ruta       = "${upper(metodo)} ${ruta}"
        metodo     = upper(metodo)
        parametros = jsonencode(concat(try(item.parameters, []), try(operacion.parameters, [])))
        respuestas = jsonencode(try(operacion.responses, {}))
      } if contains(local.metodos, metodo)
    ]
  ])

  # Un parámetro puede ser una referencia ($ref) a components.parameters.
  parametros = flatten([
    for o in local.operaciones : [
      for p in jsondecode(o.parametros) : try(
        {
          nombre = lower(local.openapi.components.parameters[basename(p["$ref"])].name)
          en     = local.openapi.components.parameters[basename(p["$ref"])].in
        },
        { nombre = lower(p.name), en = p.in },
      )
    ]
  ])

  cabeceras_respuesta = flatten([
    for o in local.operaciones : [
      for r in values(jsondecode(o.respuestas)) : [for h in keys(try(r.headers, {})) : lower(h)]
    ]
  ])
}

output "rutas_get" {
  value = toset([for o in local.operaciones : o.ruta if o.metodo == "GET"])
}

output "metodos" {
  value = toset([for o in local.operaciones : o.metodo])
}

output "cabeceras_peticion" {
  value = setunion(["authorization", "content-type"], [for p in local.parametros : p.nombre if p.en == "header"])
}

# Solo las que lee el frontend.
output "cabeceras_expuestas" {
  value = setintersection(["etag", "location"], local.cabeceras_respuesta)
}
