#!/bin/bash
# PreToolUse (Edit|Write) de un agente: solo deja escribir en las rutas de su perfil.
#
#   solo-rutas.sh <arquitecto|implementador|tester|documentador>
#
# Es lo que separa los papeles: quien escribe los tests no toca el código y quien escribe el
# código no puede "arreglar" un test (ni la configuración que decide si los tests pasan) para
# ponerlo en verde. Falla cerrado: si no puede leer la entrada o la ruta no es del repositorio,
# bloquea (exit 2 devuelve el motivo al agente).
#
# El implementador va con LISTA BLANCA de carpetas de código (revisión del bloque, B4): fuera de
# ellas quedan pyproject.toml, package.json, vite.config.* y demás configuración de la raíz de
# backend/ y frontend/; y dentro de ellas se excluye la configuración que pytest, ruff y mypy leen
# en cualquier carpeta (conftest.py, pytest.ini, pyproject.toml, ruff.toml, mypy.ini...).
# El tester tampoco escribe la configuración de las herramientas (tercera revisión): un pytest.ini
# en backend/tests/ podría desactivar el aislamiento de credenciales o borrar carpetas.
#
# Antes de comparar, la ruta se normaliza (B1): sin mayúsculas (el disco de macOS no las
# distingue), sin "//", "/./" ni "/../", con las carpetas enlazadas resueltas y rechazando un
# enlace en cualquier tramo de la ruta. En [[ == ]] el `*` también cruza `/`.

perfil="${1:-}"
bloquear() { echo "BLOQUEADO por el hook del agente '$perfil': $1" >&2; exit 2; }

command -v jq >/dev/null 2>&1 || bloquear "falta 'jq'; no puedo comprobar la ruta."
[ -n "${CLAUDE_PROJECT_DIR:-}" ] || bloquear "falta CLAUDE_PROJECT_DIR; no sé dónde está el repositorio."

# Configuración de las herramientas (pytest, ruff, mypy, coverage, Vite, ESLint, TypeScript),
# esté en la carpeta que esté: no la escribe ni el implementador ni el tester.
config_herramientas=("*pytest.ini" "*tox.ini" "*setup.cfg" "*pyproject.toml" "*ruff.toml" "*mypy.ini"
  "*.coveragerc" "*vitest.config.*" "*vite.config.*" "*eslint.config.*" "*tsconfig*.json")
# Además, lo que cambia qué ven los tests: el implementador no lo toca; el tester sí (son tests).
config_de_pruebas=("${config_herramientas[@]}" "*conftest.py" "*__snapshots__/*" "*__mocks__/*")

case "$perfil" in
  arquitecto)
    permitidos=("docs/decisiones/*" "docs/v2/*" "contratos/*")
    excluidos=()
    ;;
  implementador)
    permitidos=("backend/compartido/*" "backend/contextos/*" "backend/plataforma/*" "backend/migraciones/*"
      "frontend/src/*" "frontend/index.html" "frontend/public/*" ".github/workflows/*" "infra/*" "scripts/*")
    excluidos=("*.test.ts" "*.test.tsx" "frontend/src/pruebas/*" "frontend/src/api/esquema.d.ts"
      "scripts/probar-*" "scripts/lib/pruebas-*" "scripts/empaquetar-lambda.sh" "${config_de_pruebas[@]}")
    ;;
  tester)
    permitidos=("frontend/src/*.test.ts" "frontend/src/*.test.tsx" "frontend/src/pruebas/*" "backend/tests/*"
      "scripts/probar-*.sh" "scripts/lib/pruebas-*")
    # La prueba del propio harness, el aislamiento de credenciales de los tests y la configuración
    # de las herramientas los cambia el hilo principal (revisiones del bloque).
    excluidos=("scripts/probar-hooks-agentes.sh" "backend/tests/conftest.py" "${config_herramientas[@]}")
    ;;
  documentador)
    permitidos=("docs/*" "README.md" "CHANGELOG.md")
    excluidos=("docs/decisiones/*" "docs/v2/*")
    ;;
  *)
    bloquear "perfil desconocido '$perfil' (revisa el frontmatter del agente)."
    ;;
esac

ruta=$(jq -r '.tool_input.file_path // .tool_input.notebook_path // empty' 2>/dev/null) \
  || bloquear "no he podido leer la entrada del hook."
[ -n "$ruta" ] || bloquear "la herramienta no indica qué archivo toca."

raiz="${CLAUDE_PROJECT_DIR%/}"
case "$ruta" in
  /*) abs="$ruta" ;;
  *) abs="$raiz/${ruta#./}" ;;
esac

# Nada de "..", "." ni "//": la ruta tiene que ser la directa.
case "$abs/" in
  */../*|*/./*|*//*) bloquear "la ruta '$ruta' tiene '..', '.' o '//'; usa la ruta directa." ;;
esac

# Enlaces simbólicos: ni el archivo ni ningún tramo que aún no exista como carpeta (un enlace roto
# también cuenta) puede serlo; la carpeta existente más cercana se resuelve a su ruta real.
[ -L "$abs" ] && bloquear "'$ruta' es un enlace simbólico; escribe en el archivo real."
raiz_real=$(cd -P "$raiz" 2>/dev/null && pwd -P) || bloquear "no puedo resolver la raíz del repositorio."
carpeta=$(dirname "$abs")
resto=$(basename "$abs")
while [ ! -d "$carpeta" ]; do
  [ -L "$carpeta" ] && bloquear "'$carpeta' es un enlace simbólico (roto); escribe en la ruta real."
  resto="$(basename "$carpeta")/$resto"
  carpeta=$(dirname "$carpeta")
done
carpeta_real=$(cd -P "$carpeta" 2>/dev/null && pwd -P) || bloquear "no puedo resolver la carpeta de '$ruta'."
real="$carpeta_real/$resto"
case "$real" in
  "$raiz_real"/*) rel="${real#"$raiz_real"/}" ;;
  *) bloquear "'$ruta' está fuera del repositorio (ruta real: $real)." ;;
esac

# Sin distinguir mayúsculas en todo lo que sigue (case y [[ == ]]).
shopt -s nocasematch

# Nunca secretos, el harness ni Git, sea cual sea el perfil. Git a cualquier profundidad (mejora 02,
# paso 0): una carpeta .git anidada es otro repositorio (con sus hooks y su configuración), un
# archivo .git apunta a uno, y .gitattributes o .gitmodules cambian cómo Git lee el repositorio.
case "$rel" in
  .env|.env.*|*/.env|*/.env.*|*.tfvars|*.tfstate|*.tfstate.*|.claude/*|CLAUDE.md)
    bloquear "'$rel' no lo edita ningún agente (secretos, harness o CLAUDE.md: los cambia el usuario)." ;;
  .git|.git/*|*/.git|*/.git/*|.gitattributes|*/.gitattributes|.gitmodules|*/.gitmodules)
    bloquear "'$rel' es de Git (repositorio, atributos o submódulos): no lo edita ningún agente." ;;
esac

for patron in "${excluidos[@]}"; do
  # shellcheck disable=SC2053  # el patrón se expande a propósito
  [[ "$rel" == $patron ]] && bloquear "'$rel' no es de este agente (excluido: $patron). Si hace falta cambiarlo, pídeselo al hilo principal."
done
for patron in "${permitidos[@]}"; do
  # shellcheck disable=SC2053
  [[ "$rel" == $patron ]] && exit 0
done
bloquear "'$rel' está fuera de sus rutas (${permitidos[*]}). Si hace falta tocarlo, pídeselo al hilo principal."
