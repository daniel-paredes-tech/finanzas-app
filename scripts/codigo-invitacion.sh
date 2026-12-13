#!/usr/bin/env bash
# Genera el código de invitación (uno solo, el mismo para todas las personas) y guarda su hash
# en SSM (ADR 0030). El código se muestra UNA vez: apúntalo donde guardes tus notas privadas.
#
#   scripts/codigo-invitacion.sh
#
# Volver a ejecutarlo crea un código nuevo y el anterior deja de valer (en un minuto como mucho:
# la Lambda guarda el hash 60 s en memoria), p. ej. si se ha filtrado. Las cuentas ya creadas no
# se ven afectadas.
#
# El código: 4 grupos de 4 caracteres sin los que se confunden (0/o, 1/l/i), unos 79 bits de
# azar. Se escribe a mano: sin mayúsculas ni símbolos raros.
set -euo pipefail

PARAMETRO="/finanzas/alta/hash-codigo"
raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python="$raiz/backend/.venv/bin/python"
[ -x "$python" ] || { echo "Falta backend/.venv: ejecuta 'make instalar'." >&2; exit 1; }

read -r -p "¿Generar un código nuevo? El anterior dejará de valer. [s/N] " respuesta
[ "$respuesta" = "s" ] || { echo "No se ha hecho nada."; exit 1; }

# El mismo hash que comprueba la Lambda (plataforma/alta/dominio/codigo_invitacion.py).
salida="$(cd "$raiz/backend" && "$python" -c '
import secrets
from plataforma.alta.dominio.codigo_invitacion import hash_de
letras = "abcdefghjkmnpqrstuvwxyz23456789"
codigo = "-".join("".join(secrets.choice(letras) for _ in range(4)) for _ in range(4))
print(codigo, hash_de(codigo))
')"
codigo="${salida% *}"
hash="${salida#* }"

if actual="$(aws ssm get-parameter --name "$PARAMETRO" --profile finanzas --query Parameter.Value --output text 2>/dev/null)"; then
  # Con la app apagada (apagar-app.sh), el registro sigue cerrado: se guarda con el prefijo y
  # encender-app.sh lo abrirá ya con el código nuevo.
  if [ "${actual#apagado:}" != "$actual" ]; then
    hash="apagado:$hash"
    echo "La app está apagada: el código nuevo valdrá cuando ejecutes scripts/encender-app.sh."
  fi
  aws ssm put-parameter --name "$PARAMETRO" --value "$hash" --type String --overwrite --profile finanzas --query Version --output text >/dev/null
else
  aws ssm put-parameter --name "$PARAMETRO" --value "$hash" --type String --description "Hash SHA-256 del codigo de invitacion (ADR 0030)" --tags Key=Proyecto,Value=finanzas-app Key=Etapa,Value=mant-03 Key=Contexto,Value=plataforma Key=GestionadoPor,Value=cli --profile finanzas --query Version --output text >/dev/null
fi

echo
echo "Código de invitación: $codigo"
echo "(No se guarda en ningún sitio más: apúntalo ahora.)"
