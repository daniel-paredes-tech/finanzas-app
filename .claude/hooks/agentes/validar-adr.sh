#!/bin/bash
# PostToolUse (Edit|Write) del arquitecto: un ADR (docs/decisiones/NNNN-titulo.md) tiene que
# llamarse así y tener las cuatro secciones de CLAUDE.md, 3.3: contexto, decisión, alternativas
# y consecuencias. Se aceptan las variantes que ya usan los ADR del repositorio
# ("## Alternativas descartadas", "## Opciones", "## Consecuencias y riesgos aceptados").
# exit 2 devuelve al arquitecto lo que falta.

command -v jq >/dev/null 2>&1 || exit 0
[ -n "${CLAUDE_PROJECT_DIR:-}" ] || exit 0
raiz="${CLAUDE_PROJECT_DIR%/}"

ruta=$(jq -r '.tool_input.file_path // empty' 2>/dev/null)
[ -n "$ruta" ] && [ -f "$ruta" ] || exit 0
rel="${ruta#"$raiz"/}"
case "$rel" in
  docs/decisiones/*) ;;
  *) exit 0 ;;
esac

nombre="${rel#docs/decisiones/}"
if ! [[ "$nombre" =~ ^[0-9]{4}-[a-z0-9]+(-[a-z0-9]+)*\.md$ ]]; then
  echo "El ADR '$nombre' debe llamarse NNNN-titulo-en-minusculas.md (sin tildes ni espacios), como los demás de docs/decisiones/." >&2
  exit 2
fi

faltan=()
head -1 "$ruta" | grep -qE '^# [0-9]{4}' || faltan+=("título '# NNNN: …' en la primera línea")
grep -qE '^## Contexto' "$ruta" || faltan+=("## Contexto")
grep -qE '^## Decisi(ó|o)n' "$ruta" || faltan+=("## Decisión")
grep -qE '^## (Alternativas|Opciones)' "$ruta" || faltan+=("## Alternativas descartadas")
grep -qE '^## Consecuencias' "$ruta" || faltan+=("## Consecuencias")

if [ ${#faltan[@]} -gt 0 ]; then
  printf 'Al ADR %s le falta: %s. Añádelo (CLAUDE.md, 3.3: contexto, decisión, alternativas y consecuencias).\n' "$nombre" "${faltan[*]}" >&2
  exit 2
fi
exit 0
