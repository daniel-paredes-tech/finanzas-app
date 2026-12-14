#!/bin/bash
# Se ejecuta antes de cada comando Bash de Claude Code.
# Lee la llamada en JSON por stdin. exit 2 = bloquear y explicar el motivo a Claude.
# Falla cerrado: si no puede leer el comando, lo bloquea.

bloquear() {
  echo "BLOQUEADO por el harness: $1" >&2
  exit 2
}

command -v jq >/dev/null 2>&1 || bloquear "falta 'jq', así que no puedo revisar el comando. Pide al usuario que lo instale (brew install jq)."

ENTRADA=$(cat)
CMD=$(printf '%s' "$ENTRADA" | jq -r '.tool_input.command // empty' 2>/dev/null) \
  || bloquear "la entrada del hook no es JSON válido."
[ -n "$CMD" ] || bloquear "no he podido leer el comando."

# Sin distinguir mayúsculas (mejora 02, paso 0): el disco de macOS no las distingue, así que `GIT`
# ejecuta git, `AWS` ejecuta aws y `.CLAUDE/hooks` es .claude/hooks. Afecta a case, [[ == ]] y
# [[ =~ ]]; las extracciones con grep llevan -i.
shopt -s nocasematch

# Dónde puede empezar un comando: inicio de línea, separadores, subshells $( ), `, { y comillas (bash -c "...").
INICIO="(^|[;&|({\`\"'[:space:]])"
# Hasta dónde llega una invocación: el siguiente separador.
FIN_INVOCACION="[^;&|)\`]*"

# 1. Servicios que pasan la cuenta del plan gratuito a pago o disparan el coste.
PROHIBIDOS=(
  "aws organizations"
  "aws controltower"
  "aws sso-admin"
  "create-nat-gateway"
  "aws kms create-key"
  "aws secretsmanager create-secret"
  "aws wafv2"
  "aws route53 create-hosted-zone"
  "aws route53domains"
  "aws ec2 run-instances"
  "aws rds create"
)
for patron in "${PROHIBIDOS[@]}"; do
  if [[ "$CMD" == *"$patron"* ]]; then
    bloquear "'$patron' está prohibido en este proyecto (sección 4 de CLAUDE.md). Si de verdad hace falta, pregunta al usuario y que lo ejecute él."
  fi
done

# 2. Cada invocación de 'aws' debe usar exactamente el perfil del proyecto.
while IFS= read -r INVOC; do
  [ -n "$INVOC" ] || continue
  if ! [[ "$INVOC" =~ --profile[[:space:]=]finanzas([[:space:]]|$) ]]; then
    bloquear "cada comando 'aws' debe llevar --profile finanzas (también dentro de \$(...), tuberías o bash -c). Invocación: ${INVOC}"
  fi
done < <(printf '%s\n' "$CMD" | grep -oiE "${INICIO}aws[[:space:]]${FIN_INVOCACION}")

# 3. Secretos: ni leerlos ni tocarlos desde Bash (los 'deny' de Read no cubren Bash).
#    También con ':' delante, como en `git show HEAD:.env` (mejora 02, paso 0).
if [[ "$CMD" =~ (^|[[:space:]/:\'\"=\<\>])\.env(\.[[:alnum:]_-]+)?([[:space:]\'\";|\&\)\>]|$) ]]; then
  bloquear "los archivos .env no se leen ni se tocan desde Claude (sección 4 de CLAUDE.md). Si necesitas un valor, pídeselo al usuario."
fi
if ! [[ "$CMD" =~ ^[[:space:]]*terraform[[:space:]] ]]; then
  if [[ "$CMD" == *".tfstate"* ]] || [[ "$CMD" =~ \.tfvars([^.]|$) ]]; then
    bloquear "el estado de Terraform y los .tfvars reales pueden contener secretos: no se leen desde Bash. Usa 'terraform output' o 'terraform state show'."
  fi
fi
#    Las credenciales de AWS y las claves SSH (~/.aws, ~/.ssh, $HOME/.aws, /Users/x/.ssh, .aws/ tras
#    un `cd ~`): los 'deny' de Read no cubren Bash. `amazonaws.com` no cuenta (no lleva '.' delante).
if [[ "$CMD" =~ (^|[^[:alnum:]_-])\.(aws|ssh)([/[:space:]\'\";|\&\)]|$) ]]; then
  bloquear "las credenciales de AWS (~/.aws) y las claves SSH (~/.ssh) no se leen ni se tocan desde Claude. La sesión de la CLI la abre el usuario con 'aws login --profile finanzas'."
fi

# 4. El harness no se modifica desde Bash (los 'deny' de Edit no cubren Bash). Incluye los agentes
#    y las skills: las barreras de cada agente viven en su frontmatter (tercera revisión, ADR 0031).
if [[ "$CMD" =~ \.claude/(settings|hooks|agents|skills) ]]; then
  if [[ "$CMD" =~ (\>|sed[[:space:]]+-i|perl[[:space:]]+-[a-z]*i|--output|(^|[[:space:];&|])(rm|mv|cp|tee|chmod|chown|truncate|ln|install|dd|rsync|python3?|node)[[:space:]]) ]]; then
    bloquear "el harness (.claude/settings*, hooks, agents y skills) solo lo modifica el usuario. Propón el cambio y que lo haga él."
  fi
fi

# 5. Git: Claude solo puede leer. Cada invocación se revisa por separado.
while IFS= read -r INVOC; do
  [ -n "$INVOC" ] || continue
  RESTO=${INVOC#*[gG][iI][tT]}
  RESTO=${RESTO%[;&|)\`]}
  # Opciones globales inofensivas: -C <ruta>, --no-pager, -P.
  RESTO=$(printf '%s' "$RESTO" | sed -E 's/^([[:space:]]+(-C[[:space:]]+[^[:space:]]+|--no-pager|-P))*[[:space:]]*//')
  SUB=${RESTO%%[[:space:]]*}
  ARGS=$(printf '%s' "${RESTO#"$SUB"}" | sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//')
  # Con nocasematch, `git PUSH` cae en el `*` (en macOS acabaría en libexec/git-core/git-push) y
  # `git STATUS` en la lista de lectura. Las opciones, en cambio, sí distinguen mayúsculas (-o de
  # ls-files no es -O de grep): dentro de cada rama se comparan sin nocasematch.
  case "$SUB" in
    status|diff|log|show|blame|rev-parse|ls-files|shortlog|describe|grep)
      shopt -u nocasematch
      # Opciones de estos subcomandos que escriben (--output), ejecutan programas (--open-files-in-pager,
      # -O, --ext-diff, --textconv) o leen fuera del repositorio (--no-index, --contents, --no-exclude*),
      # también abreviadas (Git acepta --op, --cont...) o agrupadas (-lObash). Tercera revisión, ADR 0031.
      if [[ " $ARGS" =~ [[:space:]](--o([[:space:]=]|$)|--ou|--op|--no-i|--ext|--textc|--con|--no-exc|-[A-Za-z]*O) ]]; then
        bloquear "'git $SUB $ARGS' usa una opción que escribe, ejecuta un programa o lee fuera del repositorio. Si de verdad hace falta, que lo ejecute el usuario."
      fi
      ;;
    branch)
      shopt -u nocasematch
      [[ -z "$ARGS" || "$ARGS" =~ ^(--show-current|-a|-r|-v|-vv|--list|--all|--merged|--no-merged)([[:space:]]|$) ]] \
        || bloquear "'git branch $ARGS' modifica ramas; lo ejecuta el usuario. Solo puedes listar ramas."
      ;;
    remote)
      shopt -u nocasematch
      [[ -z "$ARGS" || "$ARGS" =~ ^(-v|show|get-url)([[:space:]]|$) ]] \
        || bloquear "'git remote $ARGS' modifica remotos; lo ejecuta el usuario."
      ;;
    *)
      bloquear "'git $SUB' lo ejecuta el usuario, no Claude (sección 4 de CLAUDE.md). Explícale qué comando ejecutar y por qué, y espera a que lo haga."
      ;;
  esac
  shopt -s nocasematch
done < <(printf '%s\n' "$CMD" | grep -oiE "${INICIO}git([[:space:]]${FIN_INVOCACION})?([;&|)\`]|$)")

# 6. GitHub CLI: solo lectura de pull requests. Cada invocación se revisa por separado.
while IFS= read -r INVOC; do
  [ -n "$INVOC" ] || continue
  if ! [[ "$INVOC" =~ gh[[:space:]]+pr[[:space:]]+(view|list|diff)([[:space:]]|$) ]]; then
    bloquear "las acciones en GitHub las hace el usuario. Solo puedes usar 'gh pr view', 'gh pr list' y 'gh pr diff'."
  fi
done < <(printf '%s\n' "$CMD" | grep -oiE "${INICIO}gh[[:space:]]${FIN_INVOCACION}")

exit 0
