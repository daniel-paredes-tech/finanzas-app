#!/bin/bash
# El implementador no puede entregar su informe con lint o tests en rojo.
#
# Se engancha a dos eventos (ADR 0031):
#  - PreToolUse de `SubagentHandback`, la herramienta con la que el subagente entrega su informe:
#    es el que de verdad bloquea, porque va antes de la entrega.
#  - Stop (SubagentStop), por si otra versión de Claude Code termina con un mensaje de texto.
#
# Comprueba la parte que ha cambiado (según `git status`): frontend → lint-frontend y
# test-frontend; backend → lint-backend y test-unit (los de integración, más lentos, los pasa el
# hilo principal); scripts → `bash -n` de cada .sh cambiado; infra → `jq empty` de cada .json
# cambiado. Si algo falla, exit 2 devuelve el final de la salida al agente y este sigue trabajando.
#
# Para no entrar en bucle, como mucho bloquea 3 veces por agente. A la cuarta deja entregar,
# avisa al usuario (systemMessage) y deja una marca de "rendido": desde entonces, el Stop no
# vuelve a ejecutar nada (tampoco si `stop_hook_active` es true).

MAX_BLOQUEOS=3

command -v jq >/dev/null 2>&1 || { echo '{"systemMessage":"exigir-verde: falta jq; no he comprobado lint ni tests."}'; exit 0; }
[ -n "${CLAUDE_PROJECT_DIR:-}" ] || { echo '{"systemMessage":"exigir-verde: falta CLAUDE_PROJECT_DIR."}'; exit 0; }
cd "$CLAUDE_PROJECT_DIR" || exit 0

entrada=$(cat)
clave=$(printf '%s' "$entrada" | jq -r '[.session_id // "s", .agent_id // "a"] | join("-")' 2>/dev/null)
base="${TMPDIR:-/tmp}/finanzas-exigir-verde-${clave//[^A-Za-z0-9-]/_}"
contador="$base"
rendido="$base.rendido"

evento=$(printf '%s' "$entrada" | jq -r '.hook_event_name // empty' 2>/dev/null)
if [ "$evento" != "PreToolUse" ]; then
  [ -f "$rendido" ] && exit 0
  [ "$(printf '%s' "$entrada" | jq -r '.stop_hook_active // false' 2>/dev/null)" = "true" ] && exit 0
fi

# --untracked-files=all: sin él, una carpeta nueva sale como "?? scripts/" y no se ven sus .sh.
cambios=$(git status --porcelain --untracked-files=all 2>/dev/null)
objetivos=()
grep -qE '^.. "?frontend/' <<<"$cambios" && objetivos+=(lint-frontend test-frontend)
grep -qE '^.. "?backend/' <<<"$cambios" && objetivos+=(lint-backend test-unit)
scripts=$(sed -nE 's/^.. "?(scripts\/[^"]+\.sh)"?$/\1/p' <<<"$cambios")
jsons=$(sed -nE 's/^.. "?(infra\/[^"]+\.json)"?$/\1/p' <<<"$cambios")

fallo=""
salida=""
if [ ${#objetivos[@]} -gt 0 ]; then
  salida=$(make "${objetivos[@]}" 2>&1) || fallo="make ${objetivos[*]}"
fi
for s in $scripts; do
  [ -f "$s" ] || continue
  if ! error=$(bash -n "$s" 2>&1); then
    fallo="${fallo:+$fallo y }bash -n $s"
    salida="$salida"$'\n'"$error"
  fi
done
for j in $jsons; do
  [ -f "$j" ] || continue
  if ! error=$(jq empty "$j" 2>&1); then
    fallo="${fallo:+$fallo y }jq empty $j"
    salida="$salida"$'\n'"$error"
  fi
done

if [ -z "$fallo" ]; then
  rm -f "$contador" "$rendido"
  exit 0
fi

bloqueos=$(( $(cat "$contador" 2>/dev/null || echo 0) + 1 ))
echo "$bloqueos" >"$contador"
if [ "$bloqueos" -gt "$MAX_BLOQUEOS" ]; then
  rm -f "$contador"
  touch "$rendido"
  jq -n --arg o "$fallo" \
    '{systemMessage: ("El implementador ha entregado con " + $o + " en ROJO tras 3 intentos. Revísalo antes de seguir.")}'
  exit 0
fi

{
  echo "No puedes entregar: '$fallo' falla (intento $bloqueos de $MAX_BLOQUEOS). Corrígelo. Los tests y su configuración no los puedes cambiar: si crees que el que falla está mal, explica por qué en tu informe (tras $MAX_BLOQUEOS intentos podrás entregar en rojo y lo decidirá el hilo principal)."
  echo "--- últimas líneas ---"
  tail -40 <<<"$salida"
} >&2
exit 2
