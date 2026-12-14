#!/bin/bash
# PostToolUse (Edit|Write) del tester: ejecuta el test que acaba de escribir y le devuelve el
# resultado como contexto adicional, sin bloquear. En la fase roja del TDD el fallo es lo
# esperado; lo que importa es que falle por el motivo correcto (falta el código), y no por un
# error de sintaxis o un import mal escrito. El tester lo ve sin tener que pedirlo.

command -v jq >/dev/null 2>&1 || exit 0
[ -n "${CLAUDE_PROJECT_DIR:-}" ] || exit 0
raiz="${CLAUDE_PROJECT_DIR%/}"

ruta=$(jq -r '.tool_input.file_path // empty' 2>/dev/null)
[ -n "$ruta" ] && [ -f "$ruta" ] || exit 0
rel="${ruta#"$raiz"/}"

case "$rel" in
  frontend/src/*.test.ts|frontend/src/*.test.tsx)
    vitest="$raiz/frontend/node_modules/.bin/vitest"
    [ -x "$vitest" ] || exit 0
    salida=$(cd "$raiz/frontend" && "$vitest" run "${rel#frontend/}" 2>&1); rc=$?
    ;;
  backend/tests/*.py)
    pytest="$raiz/backend/.venv/bin/pytest"
    [ -x "$pytest" ] || exit 0
    salida=$(cd "$raiz/backend" && "$pytest" -q --no-header "${rel#backend/}" 2>&1); rc=$?
    ;;
  *) exit 0 ;;
esac

if [ $rc -eq 0 ]; then estado="PASA"; else estado="FALLA (código $rc)"; fi
resumen="Resultado de ejecutar $rel: $estado. Comprueba que, si falla, es por el comportamiento que aún no existe y no por un error del propio test.
$(tail -30 <<<"$salida")"

jq -n --arg c "$resumen" '{hookSpecificOutput: {hookEventName: "PostToolUse", additionalContext: $c}}'
exit 0
