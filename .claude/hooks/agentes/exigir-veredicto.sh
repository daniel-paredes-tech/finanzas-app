#!/bin/bash
# El informe del revisor tiene que acabar con una línea de veredicto que el hilo principal pueda
# leer sin interpretar:
#
#   Veredicto: SIN BLOQUEANTES
#   Veredicto: 2 BLOQUEANTES
#
# Dos formas de engancharlo, porque depende de cómo entregue el subagente su informe:
#  - PreToolUse sobre `SubagentHandback` (la herramienta con la que el subagente devuelve su
#    informe en las versiones actuales de Claude Code): se lee `tool_input.message`. Es la buena:
#    si falta el veredicto, la entrega se bloquea antes de llegar al hilo principal.
#  - Stop (SubagentStop) con `last_assistant_message`, para versiones que terminan con un mensaje
#    de texto. Si la entrada no lo trae (lo normal cuando hay SubagentHandback), no hace nada: ya
#    lo ha comprobado el PreToolUse.
#
# Como mucho bloquea 2 veces por agente, para no entrar en bucle; a la tercera deja pasar y avisa.

MAX_BLOQUEOS=2

command -v jq >/dev/null 2>&1 || { echo '{"systemMessage":"exigir-veredicto: falta jq; no he comprobado el veredicto."}'; exit 0; }
entrada=$(cat)

mensaje=$(printf '%s' "$entrada" | jq -r '.tool_input.message // .last_assistant_message // empty' 2>/dev/null)
[ -n "$mensaje" ] || exit 0

# Última línea con texto, sin negritas ni espacios a los lados.
ultima=$(printf '%s\n' "$mensaje" | sed -e 's/\*//g' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | grep -v '^$' | tail -1)
if [[ "$ultima" =~ ^Veredicto:\ (SIN\ BLOQUEANTES|[1-9][0-9]*\ BLOQUEANTES?)$ ]]; then
  exit 0
fi

clave=$(printf '%s' "$entrada" | jq -r '[.session_id // "s", .agent_id // "a"] | join("-")' 2>/dev/null)
contador="${TMPDIR:-/tmp}/finanzas-exigir-veredicto-${clave//[^A-Za-z0-9-]/_}"
bloqueos=$(( $(cat "$contador" 2>/dev/null || echo 0) + 1 ))
echo "$bloqueos" >"$contador"
if [ "$bloqueos" -gt "$MAX_BLOQUEOS" ]; then
  rm -f "$contador"
  echo '{"systemMessage":"El revisor ha entregado su informe sin la línea de veredicto. Léelo con cuidado antes de dar nada por bueno."}'
  exit 0
fi

echo "Tu informe debe terminar con una última línea exacta: 'Veredicto: SIN BLOQUEANTES' o 'Veredicto: N BLOQUEANTES' (N = número de hallazgos BLOQUEANTE). Repite el informe completo y termina con esa línea." >&2
exit 2
