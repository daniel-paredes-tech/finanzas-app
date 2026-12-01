#!/bin/bash
# Al empezar, reanudar o compactar la sesión, recuerda a Claude dónde estamos.
# Lo que se imprime por stdout se añade al contexto.

ESTADO="$CLAUDE_PROJECT_DIR/docs/estado.md"
echo "=== Estado actual del proyecto (docs/estado.md) ==="
if [ -f "$ESTADO" ]; then
  cat "$ESTADO"
else
  echo "Aún no existe docs/estado.md: estamos en la etapa 0."
fi
echo ""
echo "=== Últimos commits ==="
git -C "$CLAUDE_PROJECT_DIR" log --oneline -5 2>/dev/null || echo "(sin repositorio git todavía)"
echo ""
echo "Recuerda: CLAUDE.md manda. Una etapa a la vez, confirmación antes de tocar AWS, Definition of Done antes de cerrar."
