# shellcheck shell=bash
# Función compartida por apagar-app.sh y encender-app.sh (no se ejecuta sola: se carga con `.`).

# cambiar_estado <programación> <ENABLED|DISABLED>
# update-schedule reemplaza la programación entera. Por eso se lee la real y se devuelve igual,
# salvo State: un JSON guardado desharía lo que se hubiera cambiado con Terraform (ADR 0040).
cambiar_estado() {
  local real nueva
  real="$(aws scheduler get-schedule --name "$1" --group-name finanzas-app --profile finanzas --output json)" || return 1
  nueva="$(jq --arg estado "$2" 'del(.Arn, .CreationDate, .LastModificationDate) | .State = $estado' <<<"$real")" || return 1
  aws scheduler update-schedule --cli-input-json "$nueva" --profile finanzas >/dev/null
}
