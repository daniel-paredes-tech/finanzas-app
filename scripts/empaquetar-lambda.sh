#!/usr/bin/env bash
# Empaqueta el código de un contexto en un zip para Lambda (ADR 0010).
#
#   scripts/empaquetar-lambda.sh transacciones   → dist/transacciones.zip
#
# El zip lleva solo compartido/ y el contexto: sin dependencias (boto3 lo trae el runtime y
# Powertools, la capa gestionada), sin tests, sin migraciones y sin otros contextos.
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
[ -d "$backend/contextos/$contexto" ] || { echo "No existe el contexto '$contexto'." >&2; exit 1; }

destino="$raiz/dist/$contexto.zip"
temporal="$(mktemp -d)"
trap 'rm -rf "$temporal"' EXIT

# 1. Copia solo lo que va en el paquete, sin cachés de Python.
mkdir -p "$temporal/paquete/contextos"
rsync -a --exclude '__pycache__' --exclude '*.pyc' "$backend/compartido" "$temporal/paquete/"
cp "$backend/contextos/__init__.py" "$temporal/paquete/contextos/"
rsync -a --exclude '__pycache__' --exclude '*.pyc' \
  "$backend/contextos/$contexto" "$temporal/paquete/contextos/"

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
#    PYTHONPATH y del directorio actual; la ruta del paquete se añade a mano.
mkdir "$temporal/prueba"
unzip -q "$destino" -d "$temporal/prueba"
"$python" -I -c "
import sys
sys.path.insert(0, '$temporal/prueba')
import contextos.$contexto.entrada
import pkgutil, importlib
for modulo in pkgutil.iter_modules(contextos.$contexto.entrada.__path__):
    importlib.import_module(f'contextos.$contexto.entrada.{modulo.name}')
"

echo "$destino"
echo "  $(unzip -Z1 "$destino" | wc -l | tr -d ' ') archivos, $(du -h "$destino" | cut -f1 | tr -d ' ')"
echo "  sha256 (base64, como CodeSha256 de Lambda): $(openssl dgst -sha256 -binary "$destino" | base64)"
