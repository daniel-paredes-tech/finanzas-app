#!/bin/bash
# Prueba los hooks de los agentes (ADR 0031) sin Claude: les pasa la entrada JSON que recibirían
# y comprueba el código de salida (0 = deja pasar, 2 = bloquea).
#
#   scripts/probar-hooks-agentes.sh                      → prueba .claude/hooks/agentes
#   scripts/probar-hooks-agentes.sh <carpeta>          → prueba los hooks de una propuesta
#
# Con una carpeta (la propuesta que prepara Claude antes de que el usuario la mueva a .claude/),
# el hook que no esté en ella se toma de .claude/hooks/agentes: así se puede probar la corrección
# de uno solo. La propuesta copia la forma de .claude/ (harness-propuesto/hooks/agentes,
# harness-propuesto/hooks/guardia-comandos.sh, harness-propuesto/agents), para que el usuario la
# mueva de una vez:
#
#   scripts/probar-hooks-agentes.sh harness-propuesto/hooks/agentes
#
# No toca AWS ni Git. Crea archivos solo en un directorio temporal, que borra al terminar.
set -uo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
definitivos="$raiz/.claude/hooks/agentes"
dir="$raiz/${1:-.claude/hooks/agentes}"
[ -d "$dir" ] || { echo "No existe $dir" >&2; exit 1; }
# El guardián vive una carpeta por encima de los hooks de agentes (.claude/hooks o
# harness-propuesto/hooks) y los agentes, dos (.claude/agents o harness-propuesto/agents).
hook() {
  # Los hooks del hilo principal viven en .claude/hooks, no en .claude/hooks/agentes (mejora 04, H-14).
  if [ "$1" = guardia-comandos.sh ] || [ "$1" = calidad-tras-editar.sh ] || [ "$1" = contexto-sesion.sh ]; then
    if [ -f "$dir/../$1" ]; then echo "$dir/../$1"; else echo "$raiz/.claude/hooks/$1"; fi
  elif [ -f "$dir/$1" ]; then echo "$dir/$1"; else echo "$definitivos/$1"; fi
}
agente() {
  if [ -f "$dir/../../agents/$1" ]; then echo "$dir/../../agents/$1"; else echo "$raiz/.claude/agents/$1"; fi
}
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

fallos=0
total=0
omitidos=0
# espera <código esperado> <descripción> <hook> <argumento|-> <json> [CLAUDE_PROJECT_DIR]
espera() {
  local esperado="$1" desc="$2" hook="$3" arg="$4" json="$5" proyecto="${6:-$raiz}" rc
  total=$((total + 1))
  if [ "$arg" = "-" ]; then
    printf '%s' "$json" | CLAUDE_PROJECT_DIR="$proyecto" TMPDIR="$tmp" bash "$(hook "$hook")" >"$tmp/salida" 2>&1
  else
    printf '%s' "$json" | CLAUDE_PROJECT_DIR="$proyecto" TMPDIR="$tmp" bash "$(hook "$hook")" "$arg" >"$tmp/salida" 2>&1
  fi
  rc=$?
  if [ "$rc" = "$esperado" ]; then
    echo "  ok   $desc"
  else
    echo "  FALLO $desc (esperaba $esperado, salió $rc)"
    sed 's/^/        /' "$tmp/salida" | head -5
    fallos=$((fallos + 1))
  fi
}
archivo() { printf '{"tool_input":{"file_path":"%s"}}' "$1"; }
comando() { jq -nc --arg c "$1" '{tool_input:{command:$c}}'; }

echo "solo-rutas.sh"
R="$raiz"
espera 0 "implementador: código del frontend" solo-rutas.sh implementador "$(archivo "$R/frontend/src/App.tsx")"
espera 0 "implementador: ruta relativa" solo-rutas.sh implementador "$(archivo "frontend/src/tema/paletas.ts")"
espera 0 "implementador: backend" solo-rutas.sh implementador "$(archivo "$R/backend/contextos/transacciones/dominio/x.py")"
espera 0 "implementador: workflow" solo-rutas.sh implementador "$(archivo "$R/.github/workflows/ci.yml")"
espera 2 "implementador: un test del frontend" solo-rutas.sh implementador "$(archivo "$R/frontend/src/App.test.tsx")"
espera 2 "implementador: tests del backend" solo-rutas.sh implementador "$(archivo "$R/backend/tests/unit/test_x.py")"
espera 2 "implementador: dobles de prueba" solo-rutas.sh implementador "$(archivo "$R/frontend/src/pruebas/apiFalsa.ts")"
espera 2 "implementador: docs" solo-rutas.sh implementador "$(archivo "$R/docs/estado.md")"
espera 2 "implementador: '..' hacia .claude" solo-rutas.sh implementador "$(archivo "$R/frontend/../.claude/settings.json")"
espera 2 "implementador: .claude" solo-rutas.sh implementador "$(archivo "$R/.claude/agents/x.md")"
espera 2 "implementador: .env" solo-rutas.sh implementador "$(archivo "$R/frontend/.env")"
espera 2 "implementador: fuera del repositorio" solo-rutas.sh implementador "$(archivo "/etc/hosts")"
espera 0 "tester: test del frontend" solo-rutas.sh tester "$(archivo "$R/frontend/src/tema/tema.test.ts")"
espera 0 "tester: test del backend" solo-rutas.sh tester "$(archivo "$R/backend/tests/unit/test_x.py")"
espera 0 "tester: prueba de staging" solo-rutas.sh tester "$(archivo "$R/scripts/probar-staging.sh")"
espera 2 "tester: código" solo-rutas.sh tester "$(archivo "$R/frontend/src/App.tsx")"
espera 2 "tester: backend sin tests" solo-rutas.sh tester "$(archivo "$R/backend/compartido/dinero.py")"
espera 0 "arquitecto: ADR" solo-rutas.sh arquitecto "$(archivo "$R/docs/decisiones/0031-x.md")"
espera 0 "arquitecto: contrato" solo-rutas.sh arquitecto "$(archivo "$R/contratos/api/openapi.yaml")"
espera 2 "arquitecto: código" solo-rutas.sh arquitecto "$(archivo "$R/frontend/src/App.tsx")"
espera 0 "documentador: estado" solo-rutas.sh documentador "$(archivo "$R/docs/estado.md")"
espera 0 "documentador: CHANGELOG" solo-rutas.sh documentador "$(archivo "$R/CHANGELOG.md")"
espera 2 "documentador: ADR" solo-rutas.sh documentador "$(archivo "$R/docs/decisiones/0031-x.md")"
espera 2 "documentador: CLAUDE.md" solo-rutas.sh documentador "$(archivo "$R/CLAUDE.md")"
espera 2 "perfil desconocido" solo-rutas.sh intruso "$(archivo "$R/docs/estado.md")"
# Revisión del bloque, B1: mayúsculas (el disco de macOS no las distingue), "//" y enlaces.
espera 2 "implementador: backend/Tests (mayúsculas)" solo-rutas.sh implementador "$(archivo "$R/backend/Tests/unit/test_x.py")"
espera 2 "implementador: App.Test.tsx (mayúsculas)" solo-rutas.sh implementador "$(archivo "$R/frontend/src/App.Test.tsx")"
espera 2 "implementador: frontend/.ENV (mayúsculas)" solo-rutas.sh implementador "$(archivo "$R/frontend/.ENV")"
espera 2 "implementador: barra doble" solo-rutas.sh implementador "$(archivo "$R/backend//tests/unit/x.py")"
espera 2 "documentador: docs/Decisiones (mayúsculas)" solo-rutas.sh documentador "$(archivo "$R/docs/Decisiones/0031-x.md")"
espera 2 "documentador: claude.md (mayúsculas)" solo-rutas.sh documentador "$(archivo "$R/claude.md")"
mkdir -p "$tmp/e/backend/tests" "$tmp/e/frontend/src"
ln -s ../../.claude/x "$tmp/e/frontend/src/roto"
ln -s ../backend/tests "$tmp/e/frontend/enlace"
ln -s ../backend/tests/t.py "$tmp/e/frontend/f.ts"
espera 2 "implementador: carpeta enlazada a backend/tests" solo-rutas.sh implementador "$(archivo "$tmp/e/frontend/enlace/x.py")" "$tmp/e"
espera 2 "implementador: archivo que es un enlace" solo-rutas.sh implementador "$(archivo "$tmp/e/frontend/f.ts")" "$tmp/e"
espera 0 "implementador: archivo nuevo en carpeta nueva" solo-rutas.sh implementador "$(archivo "$tmp/e/frontend/src/nueva/a/b.ts")" "$tmp/e"
espera 2 "implementador: tramo que es un enlace roto" solo-rutas.sh implementador "$(archivo "$tmp/e/frontend/src/roto/a.ts")" "$tmp/e"
# Segunda revisión, B4: configuración de pytest, ruff y mypy en cualquier carpeta, y lista blanca.
for f in backend/pytest.ini backend/conftest.py backend/contextos/x/conftest.py backend/contextos/x/dominio/ruff.toml \
  backend/mypy.ini backend/.mypy.ini backend/setup.cfg frontend/vitest.config.ts frontend/src/tsconfig.app.json \
  backend/README.md frontend/README.md; do
  espera 2 "implementador: $f" solo-rutas.sh implementador "$(archivo "$R/$f")"
done
espera 0 "implementador: index.html" solo-rutas.sh implementador "$(archivo "$R/frontend/index.html")"
espera 0 "implementador: código de plataforma" solo-rutas.sh implementador "$(archivo "$R/backend/plataforma/alta/x.py")"
espera 2 "tester: la prueba del harness" solo-rutas.sh tester "$(archivo "$R/scripts/probar-hooks-agentes.sh")"
espera 2 "tester: el conftest raíz (aislamiento de credenciales)" solo-rutas.sh tester "$(archivo "$R/backend/tests/conftest.py")"
espera 0 "tester: un conftest de integración" solo-rutas.sh tester "$(archivo "$R/backend/tests/integracion/conftest.py")"
# B4: lo que decide qué es "estar en verde" no es del implementador.
for f in Makefile backend/pyproject.toml backend/pylock.toml frontend/package.json frontend/package-lock.json \
  frontend/vite.config.ts frontend/eslint.config.js frontend/tsconfig.json scripts/empaquetar-lambda.sh; do
  espera 2 "implementador: $f" solo-rutas.sh implementador "$(archivo "$R/$f")"
done
espera 2 "entrada sin ruta" solo-rutas.sh implementador '{"tool_input":{}}'

echo "bash-permitido.sh"
espera 0 "revisor: git diff" bash-permitido.sh revisor "$(comando "git diff main")"
espera 0 "revisor: make lint-frontend" bash-permitido.sh revisor "$(comando "make lint-frontend")"
espera 2 "revisor: git commit" bash-permitido.sh revisor "$(comando "git commit -m x")"
espera 2 "revisor: make test" bash-permitido.sh revisor "$(comando "make test")"
espera 2 "revisor: git diff --output" bash-permitido.sh revisor "$(comando "git diff --output=x")"
espera 0 "tester: make test-frontend" bash-permitido.sh tester "$(comando "make test-frontend")"
espera 0 "tester: vitest de un archivo" bash-permitido.sh tester "$(comando "npm --prefix frontend test -- src/tema/tema.test.ts")"
espera 0 "tester: pytest de una carpeta" bash-permitido.sh tester "$(comando "backend/.venv/bin/pytest backend/tests/unit")"
espera 2 "tester: aws" bash-permitido.sh tester "$(comando "aws s3 ls --profile finanzas")"
espera 2 "tester: encadenar" bash-permitido.sh tester "$(comando "make test && rm -rf frontend")"
espera 2 "tester: sed -i sobre el código" bash-permitido.sh tester "$(comando "sed -i '' s/a/b/ frontend/src/App.tsx")"
espera 0 "implementador: empaquetar" bash-permitido.sh implementador "$(comando "make empaquetar CONTEXTO=transacciones")"
espera 0 "implementador: build" bash-permitido.sh implementador "$(comando "npm --prefix frontend run build")"
espera 2 "implementador: instalar dependencias" bash-permitido.sh implementador "$(comando "npm --prefix frontend install left-pad")"
espera 2 "implementador: redirigir" bash-permitido.sh implementador "$(comando "cat x > frontend/src/App.test.tsx")"
espera 2 "implementador: sustitución" bash-permitido.sh implementador "$(comando 'git log $(whoami)')"
espera 2 "implementador: varias líneas" bash-permitido.sh implementador "$(comando "make lint
rm -rf docs")"
# B2: opciones de pytest y Vitest que escriben, borran o cargan código; B3: scripts propios.
espera 0 "tester: pytest -q de un archivo" bash-permitido.sh tester "$(comando "backend/.venv/bin/pytest -q backend/tests/unit/test_x.py")"
espera 2 "tester: pytest --junitxml" bash-permitido.sh tester "$(comando "backend/.venv/bin/pytest --junitxml=CLAUDE.md backend/tests/unit")"
espera 2 "tester: pytest --basetemp" bash-permitido.sh tester "$(comando "backend/.venv/bin/pytest --basetemp=docs backend/tests/unit")"
espera 2 "tester: pytest -p" bash-permitido.sh tester "$(comando "backend/.venv/bin/pytest -p plugin backend/tests/unit")"
espera 2 "tester: pytest fuera de backend/tests" bash-permitido.sh tester "$(comando "backend/.venv/bin/pytest backend/compartido")"
espera 2 "tester: pytest con .." bash-permitido.sh tester "$(comando "backend/.venv/bin/pytest backend/tests/../../docs")"
espera 2 "tester: vitest --outputFile" bash-permitido.sh tester "$(comando "npm --prefix frontend test -- --outputFile=CLAUDE.md")"
espera 2 "tester: ejecutar probar-staging.sh" bash-permitido.sh tester "$(comando "scripts/probar-staging.sh")"
espera 0 "tester: bash -n de su script" bash-permitido.sh tester "$(comando "bash -n scripts/probar-staging.sh")"
espera 2 "implementador: make con variables" bash-permitido.sh implementador "$(comando "make test-unit BIN=/tmp")"
# Segunda revisión: Git que lee fuera del repositorio o ejecuta programas.
espera 2 "revisor: git diff --no-index de las credenciales" bash-permitido.sh revisor "$(comando "git diff --no-index /dev/null x/.aws/credentials")"
espera 2 "revisor: git blame --contents" bash-permitido.sh revisor "$(comando "git blame --contents=x README.md")"
espera 2 "revisor: ruta absoluta" bash-permitido.sh revisor "$(comando "git show /etc/hosts")"
espera 2 "revisor: ruta con ~" bash-permitido.sh revisor "$(comando "git show ~/x")"
espera 2 "revisor: git grep -O" bash-permitido.sh revisor "$(comando "git grep -O TODO")"
espera 0 "revisor: git diff --merge-base main" bash-permitido.sh revisor "$(comando "git diff --merge-base main")"
espera 0 "revisor: git grep" bash-permitido.sh revisor "$(comando "git grep -n TEMA_POR_DEFECTO")"
# Tercera revisión: Git con lista blanca de opciones (las abreviaturas y las cortas agrupadas no pasan).
for c in "git grep --open=bash -e MARCA scripts/probar-x.sh" "git grep -lObash MARCA" "git grep -O bash MARCA" \
  "git grep --op=bash x" "git blame --cont=CLAUDE.md -s README.md" "git grep --no-ind x" \
  "git grep --untracked --no-exclude-standard x" "git diff --ext-diff" "git diff --textc" "git diff --out=x" \
  "git log --output=x" "git grep -c --open-files-in-pager=bash x" "git show --format=%H" "git diff -- -x" \
  "git status --ignored" "git ls-files --error-unmatch x" "git rev-parse HEAD" "git diff HEAD..x/../y" \
  "git show HEAD:../x" "git grep -e 'a b'" "git grep foo\\bar" "git grep a*b" "git grep \$HOME"; do
  espera 2 "revisor: $c" bash-permitido.sh revisor "$(comando "$c")"
done
for c in "git status --short" "git diff --stat" "git diff --merge-base main --name-only" "git log --oneline main..HEAD" \
  "git log --oneline -10" "git log -n5 --stat" "git show HEAD~1 --stat" "git show HEAD:docs/estado.md" \
  "git blame -L 10,20 README.md" "git ls-files -o --exclude-standard" "git grep -in veredicto -- docs" \
  "git grep -c -e TODO frontend/src" "git grep -C3 -w ETag backend" "git diff main...HEAD -- backend/tests"; do
  espera 0 "revisor: $c" bash-permitido.sh revisor "$(comando "$c")"
done
espera 0 "tester: git grep" bash-permitido.sh tester "$(comando "git grep -n describe frontend/src")"
espera 2 "tester: git grep -O" bash-permitido.sh tester "$(comando "git grep -Obash x")"
espera 2 "revisor: pytest (no ejecuta tests)" bash-permitido.sh revisor "$(comando "backend/.venv/bin/pytest -q backend/tests/unit")"
espera 2 "implementador: '..' fuera de Git" bash-permitido.sh implementador "$(comando "make test-unit ..")"

echo "solo-rutas.sh (tercera revisión: configuración de las herramientas)"
for f in backend/tests/pytest.ini backend/tests/unit/tox.ini backend/tests/setup.cfg backend/tests/pyproject.toml \
  backend/tests/ruff.toml frontend/src/vitest.config.ts; do
  espera 2 "tester: $f" solo-rutas.sh tester "$(archivo "$R/$f")"
done
espera 0 "tester: __mocks__ en frontend/src (son dobles de prueba)" solo-rutas.sh tester "$(archivo "$R/frontend/src/pruebas/__mocks__/api.ts")"
for f in backend/contextos/x/pyproject.toml backend/plataforma/pyproject.toml frontend/src/__mocks__/api.ts \
  frontend/src/tema/__mocks__/x.ts; do
  espera 2 "implementador: $f" solo-rutas.sh implementador "$(archivo "$R/$f")"
done

echo "guardia-comandos.sh (hilo principal, tercera revisión)"
for c in "cp x .claude/agents/revisor.md" "rm .claude/skills/cerrar-etapa/SKILL.md" "echo x > .claude/agents/tester.md" \
  "sed -i '' s/a/b/ .claude/agents/implementador.md" "git diff --output=.claude/hooks/x" "git grep --open=bash x" \
  "git grep -lObash x" "git diff --no-index a b" "git blame --cont=x README.md" "git diff --ext-diff" \
  "git grep --untracked --no-exclude-standard x" "git commit -m x"; do
  espera 2 "guardián: $c" guardia-comandos.sh - "$(comando "$c")"
done
for c in "cat .claude/agents/revisor.md" "git diff --stat" "git log --oneline -10" "git grep -n Veredicto" \
  "git show HEAD --stat" "git diff --merge-base main" "git status --short"; do
  espera 0 "guardián: $c" guardia-comandos.sh - "$(comando "$c")"
done

echo "exigir-veredicto.sh"
veredicto() { jq -nc --arg m "$1" --arg a "$2" '{session_id:"p", agent_id:$a, last_assistant_message:$m}'; }
espera 0 "sin bloqueantes" exigir-veredicto.sh - "$(veredicto $'Hallazgos...\n\nVeredicto: SIN BLOQUEANTES' a1)"
espera 0 "con bloqueantes y negrita" exigir-veredicto.sh - "$(veredicto $'B1 ...\n**Veredicto: 2 BLOQUEANTES**\n' a2)"
espera 0 "un bloqueante" exigir-veredicto.sh - "$(veredicto $'B1 ...\nVeredicto: 1 BLOQUEANTE' a3)"
espera 2 "sin veredicto" exigir-veredicto.sh - "$(veredicto $'Todo bien, creo.' a4)"
espera 2 "veredicto que no es la última línea" exigir-veredicto.sh - "$(veredicto $'Veredicto: SIN BLOQUEANTES\nAunque hay algo raro.' a5)"
espera 2 "sin veredicto, 2.º intento" exigir-veredicto.sh - "$(veredicto $'Sigue sin.' a6)"
espera 2 "sin veredicto, 2.º intento" exigir-veredicto.sh - "$(veredicto $'Sigue sin.' a6)"
espera 0 "sin veredicto, 3.er intento: deja terminar" exigir-veredicto.sh - "$(veredicto $'Sigue sin.' a6)"
espera 0 "entrada sin el mensaje: no bloquea" exigir-veredicto.sh - '{"session_id":"p","agent_id":"a7"}'
# El subagente entrega su informe con la herramienta SubagentHandback (PreToolUse, tool_input.message).
entrega() { jq -nc --arg m "$1" --arg a "$2" '{session_id:"p", agent_id:$a, hook_event_name:"PreToolUse", tool_name:"SubagentHandback", tool_input:{message:$m}}'; }
espera 0 "SubagentHandback con veredicto" exigir-veredicto.sh - "$(entrega $'Hallazgos...\nVeredicto: SIN BLOQUEANTES' h1)"
espera 2 "SubagentHandback sin veredicto" exigir-veredicto.sh - "$(entrega 'listo' h2)"

echo "validar-adr.sh"
mkdir -p "$tmp/p/docs/decisiones"
cat >"$tmp/p/docs/decisiones/0099-bueno.md" <<'FIN'
# 0099: Bueno
## Contexto
## Decisión
## Alternativas descartadas
## Consecuencias y riesgos aceptados
FIN
printf '# 0098: Malo\n## Contexto\n## Decisión\n' >"$tmp/p/docs/decisiones/0098-malo.md"
printf '# Sin número\n' >"$tmp/p/docs/decisiones/Nombre Raro.md"
printf 'texto\n' >"$tmp/p/otro.md"
espera 0 "ADR completo" validar-adr.sh - "$(archivo "$tmp/p/docs/decisiones/0099-bueno.md")" "$tmp/p"
espera 2 "ADR sin alternativas ni consecuencias" validar-adr.sh - "$(archivo "$tmp/p/docs/decisiones/0098-malo.md")" "$tmp/p"
espera 2 "ADR con nombre incorrecto" validar-adr.sh - "$(archivo "$tmp/p/docs/decisiones/Nombre Raro.md")" "$tmp/p"
espera 0 "otro archivo: no aplica" validar-adr.sh - "$(archivo "$tmp/p/otro.md")" "$tmp/p"
printf 'Texto suelto\n# 0097: Título en la 2.ª línea\n## Contexto\n## Decisión\n## Alternativas\n## Consecuencias\n' >"$tmp/p/docs/decisiones/0097-titulo-tarde.md"
espera 2 "ADR sin el título en la primera línea" validar-adr.sh - "$(archivo "$tmp/p/docs/decisiones/0097-titulo-tarde.md")" "$tmp/p"
for f in "$raiz"/docs/decisiones/[0-9]*.md; do
  espera 0 "ADR existente $(basename "$f")" validar-adr.sh - "$(archivo "$f")"
done

echo "sin-secretos.sh"
printf 'Usuario prueba-a@example.com y alguien@ejemplo.com\nTOKEN = "eyJraWQiOiJmaWN0aWNpbyJ9.eyJzdWIiOiJmaWN0aWNpbyJ9.firma-ficticia"\n--temporary-password "<CONTRASEÑA_TEMPORAL>"\ngit@github.com:x/y.git\n' >"$tmp/limpio.md"
printf 'clave AKIA%s\n' "ABCDEFGHIJKLMNOP" >"$tmp/clave.md"
printf 'aws cognito-idp admin-create-user --temporary-password Hola1234x\n' >"$tmp/contrasena.md"
printf 'Escribe a persona.real@gmail.com\n' >"$tmp/email.md"
printf -- '-----BEGIN RSA PRIVATE KEY-----\n' >"$tmp/privada.md"
espera 0 "marcadores, ejemplos y token ficticio" sin-secretos.sh - "$(archivo "$tmp/limpio.md")"
espera 2 "clave de acceso de AWS" sin-secretos.sh - "$(archivo "$tmp/clave.md")"
espera 2 "contraseña temporal real" sin-secretos.sh - "$(archivo "$tmp/contrasena.md")"
espera 2 "email real" sin-secretos.sh - "$(archivo "$tmp/email.md")"
espera 2 "clave privada" sin-secretos.sh - "$(archivo "$tmp/privada.md")"
# Antes de escribir (PreToolUse): el texto nuevo de Write (content) y de Edit (new_string).
escribe() { jq -nc --arg c "$1" '{hook_event_name:"PreToolUse", tool_name:"Write", tool_input:{file_path:"docs/x.md", content:$c}}'; }
cambia() { jq -nc --arg c "$1" '{hook_event_name:"PreToolUse", tool_name:"Edit", tool_input:{file_path:"docs/x.md", old_string:"a", new_string:$c}}'; }
espera 0 "antes de escribir: texto limpio" sin-secretos.sh - "$(escribe 'clave <CLAVE_DE_ACCESO> y persona@example.com')"
espera 2 "antes de escribir: clave de AWS en Write" sin-secretos.sh - "$(escribe "clave AKIA$(printf ABCDEFGHIJKLMNOP)")"
espera 2 "antes de escribir: email real en Edit" sin-secretos.sh - "$(cambia 'Escribe a persona.real@gmail.com')"
espera 0 "antes de escribir: Edit limpio" sin-secretos.sh - "$(cambia 'nada que ver')"
escribe_en() { jq -nc --arg r "$1" --arg c "$2" '{hook_event_name:"PreToolUse", tool_name:"Write", tool_input:{file_path:$r, content:$c}}'; }
espera 2 "contraseña en JSON (infra)" sin-secretos.sh - "$(escribe_en "$R/infra/x.json" '{"TemporaryPassword": "Hola1234x"}')"
espera 2 "contraseña en YAML (docs)" sin-secretos.sh - "$(escribe_en "$R/docs/x.md" '  password: Hola1234x')"
espera 0 "contraseña con marcador en JSON" sin-secretos.sh - "$(escribe_en "$R/infra/x.json" '{"TemporaryPassword": "<CONTRASEÑA_TEMPORAL>"}')"
espera 0 "contraseña ficticia en un test" sin-secretos.sh - "$(escribe_en "$R/frontend/src/a.test.ts" 'password: "Clave123"')"
for f in "$raiz"/docs/*.md "$raiz"/docs/comandos/*.sh; do
  espera 0 "docs actual $(basename "$f")" sin-secretos.sh - "$(archivo "$f")"
done

echo "ejecutar-test-editado.sh"
espera 0 "un archivo que no es test: nada" ejecutar-test-editado.sh - "$(archivo "$R/frontend/src/App.tsx")"
# Este caso ejecuta Vitest de verdad: necesita el frontend instalado. El job harness del CI no lo
# instala (lo hace el job frontend, que ya corre Vitest), así que sin node_modules se omite, como
# el caso de ruff (mejora 04).
if [ -d "$R/frontend/node_modules" ]; then
  total=$((total + 1))
  if printf '%s' "$(archivo "$R/frontend/src/tema/tema.test.ts")" | CLAUDE_PROJECT_DIR="$R" bash "$(hook ejecutar-test-editado.sh)" \
    | jq -e '.hookSpecificOutput.additionalContext | test("PASA")' >/dev/null; then
    echo "  ok   un test del frontend: devuelve PASA como contexto"
  else
    echo "  FALLO un test del frontend: no devuelve PASA"; fallos=$((fallos + 1))
  fi
else
  echo "  --   el frontend no está instalado: se omite el caso de Vitest"; omitidos=$((omitidos + 1))
fi

echo "exigir-verde.sh"
mkdir -p "$tmp/limpio" && git -C "$tmp/limpio" init -q
espera 0 "sin cambios: deja terminar" exigir-verde.sh - '{"session_id":"p","agent_id":"v1"}' "$tmp/limpio"
# Un repositorio con un cambio en frontend/ y un lint-frontend que falla: bloquea 3 veces y a la
# cuarta deja entregar avisando al usuario.
mkdir -p "$tmp/rojo/frontend" && git -C "$tmp/rojo" init -q
printf 'lint-frontend:\n\t@echo "error de prueba"; exit 1\ntest-frontend:\n\t@true\n' >"$tmp/rojo/Makefile"
echo "cambio" >"$tmp/rojo/frontend/a.ts"
rojo='{"session_id":"p","agent_id":"v2","hook_event_name":"PreToolUse","tool_name":"SubagentHandback","tool_input":{"message":"hecho"}}'
espera 2 "en rojo: bloquea la entrega (1)" exigir-verde.sh - "$rojo" "$tmp/rojo"
espera 2 "en rojo: bloquea la entrega (2)" exigir-verde.sh - "$rojo" "$tmp/rojo"
espera 2 "en rojo: bloquea la entrega (3)" exigir-verde.sh - "$rojo" "$tmp/rojo"
espera 0 "en rojo, 4.º intento: deja entregar y avisa" exigir-verde.sh - "$rojo" "$tmp/rojo"
grep -q "ROJO" "$tmp/salida" && echo "  ok   el aviso del 4.º intento dice ROJO" || { echo "  FALLO el aviso no dice ROJO"; fallos=$((fallos + 1)); }
total=$((total + 1))
# Tras rendirse, el Stop no vuelve a ejecutar make ni a bloquear (revisión del bloque).
espera 0 "rendido: el Stop no vuelve a bloquear" exigir-verde.sh - '{"session_id":"p","agent_id":"v2","hook_event_name":"SubagentStop"}' "$tmp/rojo"
espera 0 "Stop con stop_hook_active: no bloquea" exigir-verde.sh - '{"session_id":"p","agent_id":"v3","hook_event_name":"SubagentStop","stop_hook_active":true}' "$tmp/rojo"
# Un script cambiado con un error de sintaxis también es "rojo".
mkdir -p "$tmp/script/scripts" && git -C "$tmp/script" init -q
printf '#!/bin/bash\nif [ 1 ; then\n' >"$tmp/script/scripts/roto.sh"
espera 2 "script con error de sintaxis: bloquea" exigir-verde.sh - '{"session_id":"p","agent_id":"v4","hook_event_name":"PreToolUse"}' "$tmp/script"
mkdir -p "$tmp/json/infra" && git -C "$tmp/json" init -q
printf '{"Version": "2012-10-17",\n' >"$tmp/json/infra/roto.json"
espera 2 "JSON de infra roto: bloquea" exigir-verde.sh - '{"session_id":"p","agent_id":"v5","hook_event_name":"PreToolUse"}' "$tmp/json"

# Mejora 02, paso 0: las mejoras pendientes 1 a 4 del ADR 0031.
# texto <sí|no> <descripción> <archivo> <texto>: el archivo contiene (o no) el texto.
texto() {
  local quiere="$1" desc="$2" f="$3" t="$4" hay=no
  total=$((total + 1))
  grep -qF -- "$t" "$f" && hay=sí
  if [ "$hay" = "$quiere" ]; then echo "  ok   $desc"; else
    echo "  FALLO $desc ($(basename "$f"): esperaba '$quiere' para «${t}»)"; fallos=$((fallos + 1)); fi
}

echo "mejora pendiente 1: sin Grep ni Glob (no existen en esta versión de Claude Code)"
espera 0 "revisor: git grep --untracked (archivos nuevos)" bash-permitido.sh revisor "$(comando "git grep --untracked -n Veredicto")"
espera 0 "revisor: git grep -F --untracked" bash-permitido.sh revisor "$(comando "git grep -n -F --untracked @ts-ignore frontend/src")"
espera 0 "tester: git grep --untracked" bash-permitido.sh tester "$(comando "git grep --untracked -n describe frontend/src")"
espera 2 "revisor: git grep --untracked --no-exclude-standard (vería los ignorados, como .env)" bash-permitido.sh revisor "$(comando "git grep --untracked --no-exclude-standard x")"
espera 2 "revisor: git grep --untr (abreviatura)" bash-permitido.sh revisor "$(comando "git grep --untr x")"
texto no "bash-permitido.sh no remite a la herramienta Grep" "$(hook bash-permitido.sh)" "herramienta Grep"
texto no "revisor.md no remite a la herramienta Grep" "$(agente revisor.md)" "herramienta **Grep**"
texto no "revisor.md no busca «con Grep»" "$(agente revisor.md)" "busca con Grep"
texto no "revisor.md no declara Grep ni Glob" "$(agente revisor.md)" "tools: Read, Grep, Glob"
texto sí "revisor.md explica git grep --untracked" "$(agente revisor.md)" "git grep -n --untracked"

echo "mejora pendiente 2: git ls-files en la ayuda del revisor"
espera 0 "revisor: git ls-files -co --exclude-standard <carpeta>" bash-permitido.sh revisor "$(comando "git ls-files -co --exclude-standard backend/contextos")"
texto sí "bash-permitido.sh: la ayuda del revisor nombra git ls-files" "$(hook bash-permitido.sh)" "git ls-files -co --exclude-standard <carpeta>"
texto sí "revisor.md explica git ls-files" "$(agente revisor.md)" "git ls-files -co --exclude-standard"

echo "mejora pendiente 3: Git anidado en solo-rutas.sh"
for f in backend/contextos/x/.git/config infra/.git/hooks/pre-commit frontend/src/.git frontend/src/.gitattributes \
  scripts/.gitmodules .gitattributes .gitmodules; do
  espera 2 "implementador: $f" solo-rutas.sh implementador "$(archivo "$R/$f")"
done
espera 2 "documentador: docs/.gitattributes" solo-rutas.sh documentador "$(archivo "$R/docs/.gitattributes")"
espera 2 "documentador: docs/.GIT/config (mayúsculas)" solo-rutas.sh documentador "$(archivo "$R/docs/.GIT/config")"
espera 2 "tester: backend/tests/.gitmodules" solo-rutas.sh tester "$(archivo "$R/backend/tests/.gitmodules")"
espera 0 "implementador: frontend/src/gitea.ts (no es Git)" solo-rutas.sh implementador "$(archivo "$R/frontend/src/gitea.ts")"
espera 0 "documentador: docs/git.md (no es Git)" solo-rutas.sh documentador "$(archivo "$R/docs/git.md")"

echo "mejora pendiente 4: guardián (:.env, ~/.aws, ~/.ssh y mayúsculas)"
for c in "git show HEAD:.env" "git show HEAD~3:.env.local" "cat ~/.aws/credentials" "ls ~/.aws" "cat ~/.ssh/id_ed25519" \
  "ls ~/.ssh" "cat \$HOME/.aws/config" "cat /Users/x/.ssh/config" "cd ~ && cat .aws/credentials" "cat ~/.AWS/credentials" \
  "GIT commit -m x" "Git push" "git PUSH" "GH pr merge 1" "AWS s3 ls" "AWS organizations list-roots --profile finanzas" \
  "cat .ENV" "cp x .CLAUDE/hooks/y" "echo x > .Claude/agents/revisor.md" "Git grep -O x" "git grep -lObash x"; do
  espera 2 "guardián: $c" guardia-comandos.sh - "$(comando "$c")"
done
# Las opciones de Git sí distinguen mayúsculas: -o (ls-files) no es -O (grep, ejecuta un programa).
for c in "aws s3 ls --profile finanzas" "curl -s https://s3.eu-south-2.amazonaws.com" "cat docs/uso.md" \
  "git show HEAD:docs/estado.md" "cat frontend/src/entorno.ts" "git status --short" \
  "git ls-files -o --exclude-standard" "git ls-files -co --exclude-standard docs" "git log --oneline -5" \
  "git grep -n --untracked Veredicto"; do
  espera 0 "guardián: $c" guardia-comandos.sh - "$(comando "$c")"
done

echo "mejora 04 (H-14): guardián, un caso por cada servicio de PROHIBIDOS y el estado de Terraform"
for c in "aws organizations list-roots --profile finanzas" "aws controltower list-landing-zones --profile finanzas" \
  "aws sso-admin list-instances --profile finanzas" "aws ec2 create-nat-gateway --subnet-id x --profile finanzas" \
  "aws kms create-key --profile finanzas" "aws secretsmanager create-secret --name x --profile finanzas" \
  "aws wafv2 list-web-acls --scope REGIONAL --profile finanzas" \
  "aws route53 create-hosted-zone --name x --caller-reference y --profile finanzas" \
  "aws route53domains list-domains --profile finanzas" "aws ec2 run-instances --image-id x --profile finanzas" \
  "aws rds create-db-instance --db-instance-identifier x --profile finanzas" \
  "cat infra/terraform.tfstate" "cat infra/terraform.tfstate.backup" "cat infra/produccion.tfvars"; do
  espera 2 "guardián: $c" guardia-comandos.sh - "$(comando "$c")"
done
# Controles: leer o listar no está prohibido, y una plantilla de ejemplo no es un .tfvars real.
for c in "aws ec2 describe-nat-gateways --profile finanzas" "aws kms list-keys --profile finanzas" \
  "cat infra/ejemplo.tfvars.example"; do
  espera 0 "guardián: $c" guardia-comandos.sh - "$(comando "$c")"
done

echo "mejora 04 (H-14): calidad-tras-editar.sh"
# El hook lee archivos reales: se crean en el directorio temporal, bajo una carpeta backend/.
py() { mkdir -p "$(dirname "$tmp/$1")"; printf '%b' "$2" >"$tmp/$1"; archivo "$tmp/$1"; }
espera 2 "dominio importa boto3" calidad-tras-editar.sh - \
  "$(py backend/contextos/demo/dominio/malo.py 'import boto3\n\nX = boto3\n')"
espera 2 "dominio importa botocore sangrado" calidad-tras-editar.sh - \
  "$(py backend/contextos/demo/dominio/sangrado.py 'def f():\n    from botocore import exceptions\n    return exceptions\n')"
espera 2 "aplicacion importa Powertools" calidad-tras-editar.sh - \
  "$(py backend/contextos/demo/aplicacion/malo.py 'from aws_lambda_powertools import Logger\n\nX = Logger\n')"
espera 2 "aplicacion importa los tipos de boto3" calidad-tras-editar.sh - \
  "$(py backend/contextos/demo/aplicacion/tipos.py 'import mypy_boto3_dynamodb\n\nX = mypy_boto3_dynamodb\n')"
espera 2 "un contexto importa otro" calidad-tras-editar.sh - \
  "$(py backend/contextos/tickets/aplicacion/ajeno.py 'from contextos.transacciones.dominio import transaccion\n\nX = transaccion\n')"
espera 0 "infraestructura puede importar boto3" calidad-tras-editar.sh - \
  "$(py backend/contextos/demo/infraestructura/bien.py 'import boto3\n\nCLIENTE = boto3.client("s3")\n')"
espera 0 "un contexto importa su propio dominio" calidad-tras-editar.sh - \
  "$(py backend/contextos/tickets/aplicacion/propio.py 'from contextos.tickets.dominio import ticket\n\nX = ticket\n')"
espera 0 "dominio sin dependencias" calidad-tras-editar.sh - "$(py backend/contextos/demo/dominio/bien.py 'X = 1\n')"
espera 0 "Python fuera del backend" calidad-tras-editar.sh - "$(py scripts/otro/dominio/x.py 'import boto3\n\nX = boto3\n')"
espera 0 "archivo que no existe" calidad-tras-editar.sh - "$(archivo "$tmp/backend/contextos/demo/dominio/no-existe.py")"
# El CI no instala el entorno de Python: sin ruff el hook deja pasar, así que este caso solo corre con ruff.
if [ -x "$raiz/backend/.venv/bin/ruff" ] || command -v ruff >/dev/null 2>&1; then
  espera 2 "ruff encuentra un import sin usar" calidad-tras-editar.sh - \
    "$(py backend/contextos/demo/infraestructura/sin_usar.py 'import os\n')"
else
  echo "  --   ruff no está instalado: se omite el caso de ruff"; omitidos=$((omitidos + 1))
fi

echo "mejora 04 (H-14): contexto-sesion.sh"
# contiene <descripción> <texto>: lo que imprimió el último hook debe incluir el texto.
contiene() {
  total=$((total + 1))
  if grep -qF "$2" "$tmp/salida"; then echo "  ok   $1"; else echo "  FALLO $1 (falta: $2)"; fallos=$((fallos + 1)); fi
}
espera 0 "inyecta el estado" contexto-sesion.sh - "{}"
contiene "imprime docs/estado.md" "# Estado del proyecto"
mkdir -p "$tmp/proyecto-vacio"
espera 0 "sin estado.md" contexto-sesion.sh - "{}" "$tmp/proyecto-vacio"
contiene "sin estado.md avisa de la etapa 0" "Aún no existe docs/estado.md"

echo
echo "$((total - fallos))/$total correctas, $omitidos omitidos (sin el frontend instalado o sin ruff)"
[ "$fallos" -eq 0 ]
