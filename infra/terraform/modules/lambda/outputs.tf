# Salidas: lo que el resto del código necesita de cada Lambda
# (API Gateway, EventBridge, S3 y Cognito, en los sub-bloques 10.3 a 10.5).

output "nombre" {
  value = aws_lambda_function.funcion.function_name
}

output "arn" {
  value = aws_lambda_function.funcion.arn
}

output "invoke_arn" {
  description = "ARN que usa API Gateway para integrarse con la función."
  value       = aws_lambda_function.funcion.invoke_arn
}

output "rol_nombre" {
  description = "Nombre del rol de ejecución (la acción de corte de Budgets le adjunta el Deny)."
  value       = aws_iam_role.rol.name
}

output "rol_arn" {
  value = aws_iam_role.rol.arn
}
