#!/bin/bash
# PreToolUse (Bash) de un agente: lista blanca de comandos por perfil.
#
#   bash-permitido.sh <revisor|tester|implementador>
#
# Se suma al guardián del proyecto (que sigue exigiendo --profile, bloqueando Git de escritura,
# etc.). Aquí se va más lejos: ningún agente ejecuta `aws` (los recursos los crea el hilo
# principal con la confirmación del usuario) y solo se admite UN comando simple, sin encadenar,
# redirigir ni sustituir: así nadie esquiva solo-rutas.sh con un `sed -i` o un `cat >`.
#
# Todo va con LISTA BLANCA, también las opciones (tercera revisión del bloque): Git acepta
# opciones largas abreviadas (--open=bash es --open-files-in-pager) y cortas agrupadas (-lObash),
# así que una lista negra de opciones siempre deja variantes. Para Git, cada palabra tiene que ser
# una opción conocida e inofensiva de ese subcomando o un argumento que no empiece por '-'.
# pytest solo con -q, -x o --lf y rutas de backend/tests/; Vitest solo con rutas de src/; make
# solo con objetivos. Ningún agente ejecuta scripts que él mismo pueda escribir.
#
# Esta versión de Claude Code no tiene las herramientas Grep ni Glob (mejora 02, paso 0): se busca
# con `git grep` (con --untracked ve también los archivos nuevos; sigue respetando .gitignore, así
# que nunca lee un .env) y se listan archivos con `git ls-files -co --exclude-standard`.

perfil="${1:-}"
bloquear() { echo "BLOQUEADO por el hook del agente '$perfil': $1" >&2; exit 2; }

command -v jq >/dev/null 2>&1 || bloquear "falta 'jq'; no puedo comprobar el comando."
comando=$(jq -r '.tool_input.command // empty' 2>/dev/null) || bloquear "no he podido leer la entrada del hook."
[ -n "$comando" ] || bloquear "comando vacío."

# Cómo buscar sin Grep: una palabra cada vez y leer los resultados.
buscar="Para buscar, una sola palabra sin espacios ni símbolos: git grep -n --untracked <palabra> [carpeta] (-F si lleva '.' o '-', -i sin mayúsculas); después lee los resultados con Read."

# Un solo comando simple: sin ; & | < > ` $( ni saltos de línea, y sin comillas ni comodines
# (cada palabra se compara tal cual; con comillas, lo que ve el hook no sería lo que ejecuta bash).
case "$comando" in
  *";"*|*"&"*|*"|"*|*"<"*|*">"*|*'`'*|*'$'*|*$'\n'*|*"'"*|*'"'*|*'\'*|*'*'*|*'?'*|*'['*|*'{'*)
    bloquear "solo se admite un comando simple, sin ; & | < > \` \$ comillas, \\, comodines ni varias líneas. $buscar" ;;
  *" /"*|*"=/"*|*" ~"*|*"=~"*)
    bloquear "nada de rutas absolutas ni de '~': usa rutas relativas a la raíz del repositorio." ;;
esac

read -r -a palabras <<<"$comando"

# --- Git de lectura: lista blanca de opciones por subcomando ---------------------------------
# Opciones admitidas (exactas o con su valor, que se comprueba aparte). Ninguna escribe archivos,
# lee fuera del repositorio ni ejecuta programas. En grep, --untracked sí, pero no
# --no-exclude-standard (leería lo ignorado, como los .env).
git_opciones() {
  case "$1" in
    status)   echo "-s --short -b --branch --porcelain" ;;
    diff)     echo "--stat --numstat --shortstat --name-only --name-status --merge-base --cached --staged -w --ignore-all-space --no-color --word-diff -U<n> --unified=<n> --diff-filter=<v> -M -R" ;;
    log)      echo "--oneline --graph --decorate --all --stat --name-only --name-status -p --patch --follow --merges --no-merges --reverse --first-parent -n -<n> -n<n> --max-count=<n> --since=<v> --until=<v> --author=<v> --grep=<v> --no-color" ;;
    show)     echo "--stat --name-only --name-status -p --patch --oneline --no-patch -s -w --no-color" ;;
    blame)    echo "-L -s -w -e -n -l --porcelain --line-porcelain" ;;
    ls-files) echo "-c --cached -m --modified -d --deleted -o --others --exclude-standard -s --stage" ;;
    grep)     echo "-n -i -l -L -w -F -E -c -h -H -I -e -A -B -C -A<n> -B<n> -C<n> --line-number --ignore-case --files-with-matches --files-without-match --word-regexp --fixed-strings --extended-regexp --count --cached --untracked --max-depth=<n>" ;;
    *) return 1 ;;
  esac
}
# Letras que se pueden agrupar en una sola opción corta (-in, -lw...).
git_cortas() {
  case "$1" in
    status) echo "sb" ;; diff) echo "wMR" ;; log) echo "p" ;; show) echo "psw" ;;
    blame) echo "swenl" ;; ls-files) echo "cmdos" ;; grep) echo "nilLwFEchHI" ;; *) echo "" ;;
  esac
}
opcion_valida() { # <subcomando> <palabra>
  local sub="$1" p="$2" o cortas
  for o in $(git_opciones "$sub"); do
    case "$o" in
      *"<n>") [[ "$p" =~ ^${o%<n>}[0-9]+$ ]] && return 0 ;;
      *"<v>") [[ "$p" =~ ^${o%<v>}[A-Za-z0-9_.:@,/-]+$ ]] && return 0 ;;
      *) [ "$p" = "$o" ] && return 0 ;;
    esac
  done
  cortas=$(git_cortas "$sub")
  [ -n "$cortas" ] && [[ "$p" =~ ^-[$cortas]+$ ]] && return 0
  return 1
}
git_lectura() {
  local sub="${palabras[1]:-}" i p tras_guion=0
  git_opciones "$sub" >/dev/null || return 1
  for ((i = 2; i < ${#palabras[@]}; i++)); do
    p="${palabras[$i]}"
    if [ "$tras_guion" = 0 ] && [ "$p" = "--" ]; then tras_guion=1; continue; fi
    if [ "$tras_guion" = 0 ] && [[ "$p" == -* ]]; then
      opcion_valida "$sub" "$p" || bloquear "'git $sub $p': esa opción no está en la lista blanca de '$sub' (las abreviaturas tampoco). Opciones admitidas: $(git_opciones "$sub")."
      continue
    fi
    # Argumento: revisión, ruta o patrón simple. Un rango A..B solo en diff y log.
    if [[ "$p" == *..* ]]; then
      [[ "$sub" =~ ^(diff|log)$ && "$p" =~ ^[A-Za-z0-9_][A-Za-z0-9_/^~-]*\.\.\.?[A-Za-z0-9_][A-Za-z0-9_/^~-]*$ ]] \
        || bloquear "'$p': '..' solo se admite en un rango de revisiones (main..HEAD) de git diff o git log."
      continue
    fi
    [[ "$p" =~ ^[A-Za-z0-9_.:@,][A-Za-z0-9_.:=@,/^~-]*$ ]] \
      || bloquear "'$p' no es una revisión, ruta o patrón simple. $buscar"
  done
  return 0
}

# --- Resto de comandos: expresiones exactas ----------------------------------------------------
case "$comando" in
  *..*) [ "${palabras[0]}" = git ] || bloquear "nada de '..' en el comando: usa rutas directas desde la raíz del repositorio." ;;
esac

objetivos='lint|lint-backend|lint-frontend|test|test-backend|test-frontend|test-unit|contratos'
make_tests="^make ($objetivos)( ($objetivos))*\$"
tests_front="^npm --prefix frontend (test|run (test|lint))( -- src/[A-Za-z0-9_./-]+( src/[A-Za-z0-9_./-]+)*)?\$"
tests_back="^backend/\\.venv/bin/pytest( -q| -x| --lf)*( backend/tests/[A-Za-z0-9_./:-]+)+\$"
sintaxis="^bash -n scripts/[A-Za-z0-9_./-]+\\.sh\$"

case "$perfil" in
  revisor)
    reglas=("^make (lint|lint-backend|lint-frontend)( (lint|lint-backend|lint-frontend))*\$")
    ayuda="git status, git diff --merge-base main, git log --oneline main..HEAD, git show <rev>, git grep -n --untracked <palabra>, git ls-files -co --exclude-standard <carpeta> (en lugar de Glob), make lint-frontend lint-backend. $buscar"
    ;;
  tester)
    reglas=("$make_tests" "$tests_front" "$tests_back" "$sintaxis")
    ayuda="git diff, git grep -n --untracked <palabra>, git ls-files -co --exclude-standard <carpeta>, make lint-frontend test-frontend, make lint-backend test-unit, npm --prefix frontend test -- src/<archivo>, backend/.venv/bin/pytest -q backend/tests/<ruta>, bash -n scripts/<script>.sh."
    ;;
  implementador)
    reglas=("$make_tests" "$tests_front" "$tests_back" "$sintaxis"
      "^make empaquetar( CONTEXTO=[a-z_]+)?\$"
      "^npm --prefix frontend run (build|tipos-api)\$")
    ayuda="git diff, git grep -n --untracked <palabra>, git ls-files -co --exclude-standard <carpeta>, make lint-frontend test-frontend, make lint-backend test-unit, npm --prefix frontend test -- src/<archivo>, backend/.venv/bin/pytest -q backend/tests/<ruta>, make empaquetar CONTEXTO=<contexto>, npm --prefix frontend run build."
    ;;
  *) bloquear "perfil desconocido '$perfil' (revisa el frontmatter del agente)." ;;
esac

if [ "${palabras[0]}" = git ]; then
  git_lectura && exit 0
  bloquear "'git ${palabras[1]:-}' no está en la lista de este agente. Puedes usar: $ayuda"
fi
for regla in "${reglas[@]}"; do
  [[ "$comando" =~ $regla ]] && exit 0
done
bloquear "'$comando' no está en la lista de este agente. Desde la raíz, con rutas relativas y un comando cada vez: $ayuda Si de verdad hace falta otra cosa (dependencias, AWS, Git de escritura, scripts), pídeselo al hilo principal."
