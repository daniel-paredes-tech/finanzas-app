#!/bin/bash
# PreToolUse (Edit|Write) de los agentes que escriben: lo que se va a escribir no puede llevar
# secretos ni datos de personas reales (CLAUDE.md, sección 4: "nunca escribir secretos reales en
# docs/comandos/, en el registro, en ADRs ni en tests").
#
# Va ANTES de escribir: revisa el texto nuevo (`content` de Write, `new_string` de Edit), así el
# secreto nunca llega al disco. Si la entrada no trae texto pero sí un archivo existente (uso como
# PostToolUse o en las pruebas), revisa el archivo.
#
# Busca: claves de acceso de AWS, claves privadas, JWT con firma de verdad (los de los tests son
# cortos y ficticios), contraseñas en la CLI que no sean un marcador <ASÍ> o una variable, y emails
# que no sean de los dominios de ejemplo. Fuera de los tests, también contraseñas en JSON o YAML
# ("TemporaryPassword": "...", password: ...); en los tests son ficticias a propósito.
# exit 2 devuelve las líneas al agente.

command -v jq >/dev/null 2>&1 || { echo "BLOQUEADO: falta 'jq'; no puedo comprobar si hay secretos." >&2; exit 2; }
entrada=$(cat)

tmp=$(mktemp) || exit 2
trap 'rm -f "$tmp"' EXIT
ruta=$(printf '%s' "$entrada" | jq -r '.tool_input.file_path // empty')
if printf '%s' "$entrada" | jq -e '.tool_input | has("content") or has("new_string")' >/dev/null 2>&1; then
  printf '%s' "$entrada" | jq -r '.tool_input.content // .tool_input.new_string' >"$tmp"
  origen="el texto que vas a escribir en ${ruta:-?}"
else
  [ -n "$ruta" ] && [ -f "$ruta" ] || exit 0
  cp "$ruta" "$tmp"
  origen="$ruta"
fi

patrones=(
  -e '(AKIA|ASIA)[0-9A-Z]{16}'
  -e '-----BEGIN [A-Z ]*PRIVATE KEY-----'
  -e 'aws_secret_access_key[[:space:]]*='
  -e 'eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{100,}'
  -e '--(temporary-password|password)[ =]+[^<"$'"'"'[:space:]]'
)
case "$ruta" in
  *.test.ts|*.test.tsx|*/backend/tests/*|backend/tests/*|*/frontend/src/pruebas/*|frontend/src/pruebas/*) ;;
  *) patrones+=(
       -e '"(Temporary)?[Pp]assword"[[:space:]]*:[[:space:]]*"[^<$"]'
       -e '^[[:space:]]*(temporary_?)?password:[[:space:]]*[^<$"'"'"'[:space:]]'
     ) ;;
esac
hallazgos=$(grep -nE "${patrones[@]}" "$tmp" 2>/dev/null)

emails=$(grep -noE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' "$tmp" 2>/dev/null \
  | grep -viE '@(example\.(com|org|net)|ejemplo\.(com|es|org))$' \
  | grep -viE ':(git@github\.com|noreply@[a-z.]+|no-reply@[a-z.]+)$')

[ -z "$hallazgos$emails" ] && exit 0

{
  echo "BLOQUEADO: posible secreto o dato personal en $origen. Sustitúyelo por un marcador (<CONTRASEÑA_TEMPORAL>, <TOKEN>, persona@example.com) o una variable de entorno:"
  [ -n "$hallazgos" ] && cut -c1-160 <<<"$hallazgos"
  [ -n "$emails" ] && sed 's/^/email en la línea /' <<<"$emails"
} >&2
exit 2
