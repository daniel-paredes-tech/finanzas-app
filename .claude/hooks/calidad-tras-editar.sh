#!/bin/bash
# Tras editar o crear un archivo:
#  - Python del backend: reglas de arquitectura y ruff.
#  - TypeScript del frontend: eslint (si ya está instalado).
# exit 2 devuelve los errores a Claude para que los corrija.

command -v jq >/dev/null 2>&1 || { echo "Aviso del harness: falta 'jq'; no he podido revisar la calidad del archivo." >&2; exit 0; }

ENTRADA=$(cat)
ARCHIVO=$(printf '%s' "$ENTRADA" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
[ -n "$ARCHIVO" ] && [ -f "$ARCHIVO" ] || exit 0

# ---------- Backend (Python) ----------
if [[ "$ARCHIVO" == *.py && "$ARCHIVO" == *"/backend/"* ]]; then

  # Regla 1: dominio y aplicación no dependen de AWS (también importaciones sangradas).
  if [[ "$ARCHIVO" == *"/dominio/"* || "$ARCHIVO" == *"/aplicacion/"* ]]; then
    if grep -nE "^[[:space:]]*(import|from)[[:space:]]+(boto3|botocore|aws_lambda_powertools|mypy_boto3[a-z0-9_]*)([[:space:].]|$)" "$ARCHIVO" >&2; then
      echo "Violación de arquitectura en $ARCHIVO: dominio/ y aplicacion/ no pueden importar boto3, botocore ni Powertools. Mueve esa dependencia a infraestructura/ detrás de un puerto (sección 3.2 de CLAUDE.md)." >&2
      exit 2
    fi
  fi

  # Regla 2: un contexto no importa código de otro contexto.
  if [[ "$ARCHIVO" =~ /contextos/([a-z_]+)/ ]]; then
    PROPIO="${BASH_REMATCH[1]}"
    AJENOS=$(grep -nE "^[[:space:]]*(import|from)[[:space:]]+([a-z_]+\.)?contextos\.[a-z_]+" "$ARCHIVO" \
      | grep -vE "contextos\.${PROPIO}([[:space:].]|$)")
    if [ -n "$AJENOS" ]; then
      echo "Violación de arquitectura en $ARCHIVO: el contexto '$PROPIO' importa código de otro contexto. Los contextos solo se comunican por eventos (sección 3.2 de CLAUDE.md):" >&2
      echo "$AJENOS" >&2
      exit 2
    fi
  fi

  # Regla 3: ruff (el del entorno virtual del backend si existe).
  RUFF="$CLAUDE_PROJECT_DIR/backend/.venv/bin/ruff"
  [ -x "$RUFF" ] || RUFF=$(command -v ruff)
  [ -n "$RUFF" ] || exit 0
  if ! RESULTADO=$("$RUFF" check "$ARCHIVO" 2>&1); then
    echo "ruff ha encontrado problemas en $ARCHIVO. Corrígelos antes de seguir:" >&2
    echo "$RESULTADO" >&2
    exit 2
  fi
  exit 0
fi

# ---------- Frontend (TypeScript) ----------
if [[ "$ARCHIVO" =~ \.(ts|tsx)$ && "$ARCHIVO" == *"/frontend/"* ]]; then
  FRONT="${ARCHIVO%%/frontend/*}/frontend"
  ESLINT="$FRONT/node_modules/.bin/eslint"
  [ -x "$ESLINT" ] || exit 0
  if ! RESULTADO=$(cd "$FRONT" && "$ESLINT" "$ARCHIVO" 2>&1); then
    echo "eslint ha encontrado problemas en $ARCHIVO. Corrígelos antes de seguir (los tipos los comprueba 'make lint' con tsc):" >&2
    echo "$RESULTADO" >&2
    exit 2
  fi
fi

exit 0
