#!/usr/bin/env bash
# Empaqueta el código de un contexto en un zip para Lambda (ADR 0010).
#
#   scripts/empaquetar-lambda.sh transacciones   → dist/transacciones.zip
#   scripts/empaquetar-lambda.sh plataforma      → dist/plataforma.zip (publicador y alta)
#
# El zip de un contexto lleva solo compartido/, el contexto, plataforma/cupo/ (el cupo diario
# de las APIs, ADR 0019) y plataforma/trazas/ (X-Ray, ADR 0042): sin dependencias (boto3 lo trae el runtime y Powertools, la capa
# gestionada), sin tests, sin migraciones y sin otros contextos.
#
# El de plataforma (ADR 0015) lleva compartido/, plataforma/ y cada contexto que tenga un
# paquete publicacion/ (su traductor necesita el dominio y el formato del ítem del contexto).
#
# Es reproducible: el mismo código da el mismo zip, byte a byte (mismo SHA-256). Así Lambda
# (CodeSha256) y, en la etapa 10, Terraform ven que no ha cambiado nada.
#
# Al terminar, importa el handler desde el zip descomprimido (prueba de humo): si falta un
# archivo en el paquete, falla aquí y no en AWS.
set -euo pipefail

contexto="${1:-}"
[[ "$contexto" =~ ^[a-z_]+$ ]] || {
  echo "Uso: $0 <contexto>   (p. ej. transacciones; en Python, con guion bajo)" >&2
  exit 1
}

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backend="$raiz/backend"
python="$backend/.venv/bin/python"
[ -x "$python" ] || { echo "Falta backend/.venv: ejecuta 'make instalar'." >&2; exit 1; }
if [ "$contexto" = plataforma ]; then
  # Los contextos con traductor público, y el paquete de entrada del publicador.
  contextos=()
  for carpeta in "$backend"/contextos/*/publicacion; do
    [ -d "$carpeta" ] && contextos+=("$(basename "$(dirname "$carpeta")")")
  done
  # El publicador (ADR 0015) y los triggers de Cognito del alta (ADR 0030).
  entrada="plataforma.publicador.entrada plataforma.alta.entrada"
else
  [ -d "$backend/contextos/$contexto" ] || { echo "No existe el contexto '$contexto'." >&2; exit 1; }
  contextos=("$contexto")
  entrada="contextos.$contexto.entrada"
fi

destino="$raiz/dist/$contexto.zip"
temporal="$(mktemp -d)"
trap 'rm -rf "$temporal"' EXIT

# 1. Copia solo lo que va en el paquete, sin cachés de Python.
mkdir -p "$temporal/paquete/contextos"
rsync -a --exclude '__pycache__' --exclude '*.pyc' "$backend/compartido" "$temporal/paquete/"
cp "$backend/contextos/__init__.py" "$temporal/paquete/contextos/"
# En el de plataforma, sin el entrada/ de cada contexto: el handler de su API no hace falta.
excluir=()
[ "$contexto" = plataforma ] && excluir=(--exclude "/$contexto/entrada" --exclude '/*/entrada')
# ${a[@]+...}: el bash 3.2 de macOS falla con un array vacío y set -u.
for c in ${contextos[@]+"${contextos[@]}"}; do
  rsync -a --exclude '__pycache__' --exclude '*.pyc' ${excluir[@]+"${excluir[@]}"} \
    "$backend/contextos/$c" "$temporal/paquete/contextos/"
done
if [ "$contexto" = plataforma ]; then
  # Sin plataforma/borrado (ADR 0027): es una herramienta de administración que se ejecuta en
  # local (scripts/borrar-usuario.sh), no código de ninguna Lambda.
  rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude '/plataforma/borrado' \
    "$backend/plataforma" "$temporal/paquete/"
else
  # Solo el cupo (ADR 0019) y las trazas (ADR 0042) de plataforma/: el publicador no hace falta en las APIs.
  mkdir -p "$temporal/paquete/plataforma"
  cp "$backend/plataforma/__init__.py" "$temporal/paquete/plataforma/"
  rsync -a --exclude '__pycache__' --exclude '*.pyc' "$backend/plataforma/cupo" "$backend/plataforma/trazas" \
    "$temporal/paquete/plataforma/"
fi

# 2. Zip reproducible: misma fecha en todos los archivos (1 de enero de 1980, la mínima del
#    formato zip), permisos fijos, orden alfabético, sin atributos extra (-X) y sin
#    entradas de carpeta (-D).
find "$temporal/paquete" -type f -exec chmod 644 {} +
find "$temporal/paquete" -exec touch -h -t 198001010000 {} +
mkdir -p "$raiz/dist"
rm -f "$destino"
(cd "$temporal/paquete" && LC_ALL=C find . -type f | LC_ALL=C sort | zip -q -X -D "$destino" -@)

# 3. Prueba de humo: importar el handler desde el zip, con las bibliotecas del entorno de
#    desarrollo (las mismas versiones que el runtime y la capa, ADR 0010). -I aísla de
#    PYTHONPATH y del directorio actual; la ruta del paquete se añade a mano. Sin credenciales
#    de AWS (ADR 0031): importar un handler no debe poder llamar a la cuenta real.
mkdir "$temporal/prueba"
unzip -q "$destino" -d "$temporal/prueba"
# La misma lista que backend/tests/conftest.py: perfiles, claves, rol por identidad web y
# credenciales de contenedor (con AWS_ROLE_ARN y el token web, botocore las obtendría igual).
env -u AWS_PROFILE -u AWS_DEFAULT_PROFILE -u AWS_ACCESS_KEY_ID -u AWS_SECRET_ACCESS_KEY -u AWS_SESSION_TOKEN \
  -u AWS_SECURITY_TOKEN -u AWS_WEB_IDENTITY_TOKEN_FILE -u AWS_ROLE_ARN \
  -u AWS_CONTAINER_CREDENTIALS_RELATIVE_URI -u AWS_CONTAINER_CREDENTIALS_FULL_URI -u AWS_CONTAINER_AUTHORIZATION_TOKEN \
  AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_EC2_METADATA_DISABLED=true \
  "$python" -I -c "
import sys
sys.path.insert(0, '$temporal/prueba')
import pkgutil, importlib
for nombre in '$entrada'.split():
    paquete = importlib.import_module(nombre)
    for modulo in pkgutil.iter_modules(paquete.__path__):
        importlib.import_module(f'{nombre}.{modulo.name}')
"

echo "$destino"
echo "  $(unzip -Z1 "$destino" | wc -l | tr -d ' ') archivos, $(du -h "$destino" | cut -f1 | tr -d ' ')"
echo "  sha256 (base64, como CodeSha256 de Lambda): $(openssl dgst -sha256 -binary "$destino" | base64)"
