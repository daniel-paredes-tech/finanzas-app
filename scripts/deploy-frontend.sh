#!/usr/bin/env bash
# Despliega la web en S3 + CloudFront (ADR 0014 y ADR 0032).
#
#   scripts/deploy-frontend.sh                                     # producción, desde el equipo
#   WEB_BUCKET=... WEB_DISTRIBUCION=... scripts/deploy-frontend.sh   # otro destino (staging)
#
# Variables (sus nombres quedan fijos desde v1.0.0: volver atrás ejecuta el script de la etiqueta):
#   WEB_BUCKET y WEB_DISTRIBUCION  las dos o ninguna. Sin ellas, descubre el bucket de producción
#                                  (finanzas-web-<8 hex>) y su distribución, como siempre.
#   WEB_DIST                       carpeta ya construida (el CD): no construye, sube esa carpeta.
#   VITE_API_URL, VITE_COGNITO_USER_POOL_ID y VITE_COGNITO_CLIENTE_ID
#                                  las tres o ninguna, y solo cuentan si construye. Sin ellas,
#                                  las lee de AWS con scripts/config-frontend.sh.
#   AWS_PERFIL                     sin definir o `finanzas`: --profile finanzas. Vacía: ningún
#                                  --profile (el CI, con las credenciales del entorno), y solo
#                                  con GITHUB_ACTIONS=true. Cualquier otro valor es un error.
# Todo se valida antes de llamar a AWS; un valor vacío, a medias o raro sale con código 2.
#
# Distintivo de staging (ADR 0033, enmienda): VITE_ENTORNO la fija el script según el destino.
# Con un bucket finanzas-web-staging-* construye con VITE_ENTORNO=staging; con cualquier otro la
# quita, aunque venga de la terminal. Y nunca sube a producción un index.html con
# data-entorno="staging": lo comprueba con WEB_DIST antes de llamar a AWS y, si construye, tras el
# build y antes de subir (código 2).
#
# Pasos (los mismos números que los mensajes de progreso):
# 1. Elige el bucket y la distribución: los de WEB_BUCKET y WEB_DISTRIBUCION o los de producción.
# 2. Construye la web (tsc + vite build), salvo con WEB_DIST.
# 3. Sube primero los archivos con hash (assets/) con caché de un año, `immutable`: su nombre
#    cambia cuando cambia su contenido, así que nunca hay que invalidarlos.
# 4. Los archivos sueltos de la raíz de dist/ (los de frontend/public/, como
#    ejemplo-importacion.csv) con `no-cache`: su nombre no lleva hash.
# 5. Después, index.html con `no-cache`: el navegador y CloudFront lo revalidan siempre, y así
#    apunta enseguida a los assets nuevos. Va después para que nunca apunte a algo que aún no
#    está subido.
# 6. Borra los assets viejos que ya no usa ningún index.html, e invalida "/" e "/index.html"
#    en CloudFront (las 1.000 primeras rutas al mes son gratis).
set -euo pipefail

# Rangos como [a-z] solo en ASCII, sea cual sea el idioma del sistema.
LC_ALL=C

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

error() { # <mensaje>: error de uso, antes de tocar AWS
  echo "$1" >&2
  exit 2
}

definida() { [ -n "${!1+x}" ]; }

encaja() { # <nombre de la variable> <regex>
  [[ "${!1}" =~ $2 ]] || error "$1 no tiene un valor válido."
}

uno() { # <descripción> <valor>: exactamente un valor, o error
  local cuantos
  cuantos="$(wc -w <<<"$2" | tr -d ' ')"
  if [ "$cuantos" != 1 ]; then
    echo "No encuentro $1 (o hay $cuantos). ¿Sesión de aws login caducada?" >&2
    exit 1
  fi
  printf '%s' "$2"
}

# --- Validación (sin llamadas a AWS) ---
con_destino=0
if definida WEB_BUCKET || definida WEB_DISTRIBUCION; then
  definida WEB_BUCKET && definida WEB_DISTRIBUCION || error "WEB_BUCKET y WEB_DISTRIBUCION van juntas: las dos o ninguna."
  encaja WEB_BUCKET '^finanzas-web-[a-z0-9-]{3,40}$'
  encaja WEB_DISTRIBUCION '^E[A-Z0-9]{8,20}$'
  con_destino=1
fi

# Sin WEB_BUCKET el destino es producción (se descubre su bucket más abajo).
if [ "$con_destino" = 1 ] && [[ "$WEB_BUCKET" =~ ^finanzas-web-staging- ]]; then
  export VITE_ENTORNO=staging
  a_staging=1
else
  unset VITE_ENTORNO
  a_staging=0
fi

# La marca con comillas dobles, simples o sin ellas, con espacios junto al `=` y pegada al atributo
# anterior tras sus comillas (todo es HTML válido, y un minificador puede quitar comillas y
# espacios). Se busca sin distinguir mayúsculas, como los nombres de atributo HTML (así `STAGING`
# también salta, que es lo seguro). No vale otro valor ni otro atributo.
marca_staging="(^|[[:space:]\"'])data-entorno[[:space:]]*=[[:space:]]*[\"']?staging([\"'[:space:]>/]|\$)"

no_es_de_staging() { # <index.html>: a producción no se sube un index.html marcado como staging
  [ "$a_staging" = 1 ] && return 0
  # Falla cerrada: si grep no puede leer el archivo (código 2), no se sabe si lleva la marca y no
  # se sube. El `|| codigo=$?` evita que set -e corte el script antes de mirar el código.
  local codigo=0
  if [ -r "$1" ]; then
    grep -qiE "$marca_staging" "$1" || codigo=$?
  else
    codigo=2
  fi
  case "$codigo" in
    0) error "$1 está marcado como staging (data-entorno=\"staging\"): no se sube a producción." ;;
    1) ;;
    *) error "No he podido leer $1 para comprobar si está marcado como staging: no se sube a producción." ;;
  esac
}

if definida WEB_DIST; then
  [ -f "$WEB_DIST/index.html" ] && [ -d "$WEB_DIST/assets" ] || error "WEB_DIST ($WEB_DIST) debe tener index.html y assets/."
  no_es_de_staging "$WEB_DIST/index.html"
else
  vite=0
  for variable in VITE_API_URL VITE_COGNITO_USER_POOL_ID VITE_COGNITO_CLIENTE_ID; do
    definida "$variable" && vite=$((vite + 1))
  done
  case "$vite" in
    0) ;;
    3)
      encaja VITE_API_URL '^https://[a-z0-9]+\.execute-api\.eu-south-2\.amazonaws\.com$'
      encaja VITE_COGNITO_USER_POOL_ID '^eu-south-2_[A-Za-z0-9]+$'
      encaja VITE_COGNITO_CLIENTE_ID '^[a-z0-9]{20,32}$'
      ;;
    *) error "VITE_API_URL, VITE_COGNITO_USER_POOL_ID y VITE_COGNITO_CLIENTE_ID van juntas: las tres o ninguna." ;;
  esac
fi

# Sin --profile solo en GitHub Actions: en un equipo, un AWS_PERFIL vacío usaría las credenciales
# por defecto, que pueden ser de otra cuenta.
perfil=(--profile finanzas)
if definida AWS_PERFIL && [ "$AWS_PERFIL" != finanzas ]; then
  if [ -z "$AWS_PERFIL" ] && [ "${GITHUB_ACTIONS-}" = true ]; then
    perfil=()
  else
    error "AWS_PERFIL solo puede ser 'finanzas' o, en GitHub Actions (GITHUB_ACTIONS=true), vacía."
  fi
fi
# Con bash 3.2 (macOS) y set -u, "${perfil[@]}" falla si el array está vacío.
aws_() { aws "$@" ${perfil[@]+"${perfil[@]}"}; }

# --- Destino ---
echo "1. Bucket y distribución"
if [ "$con_destino" = 1 ]; then
  bucket="$WEB_BUCKET"
  distribucion="$WEB_DISTRIBUCION"
else
  # Solo el bucket de producción: el de staging (finanzas-web-staging-*) no encaja.
  nombres="$(aws_ s3api list-buckets --query 'Buckets[].Name' --output text)"
  candidatos=""
  for nombre in $nombres; do
    [[ "$nombre" =~ ^finanzas-web-[0-9a-f]{8}$ ]] && candidatos="${candidatos:+$candidatos }$nombre"
  done
  bucket="$(uno "el bucket de producción finanzas-web-<8 hex>" "$candidatos")"
  origen="$bucket.s3.eu-south-2.amazonaws.com"
  distribucion="$(aws_ cloudfront list-distributions --query "DistributionList.Items[?Origins.Items[0].DomainName=='$origen'].Id" --output text)"
  distribucion="$(uno "la distribución de $bucket" "$distribucion")"
fi
dominio="$(aws_ cloudfront get-distribution --id "$distribucion" --query 'Distribution.DomainName' --output text)"
echo "   bucket $bucket · distribución $distribucion · https://$dominio"

if definida WEB_DIST; then
  echo "2. Web ya construida en $WEB_DIST"
  dist="$WEB_DIST"
else
  echo "2. Construir la web"
  if [ "$vite" = 0 ]; then
    eval "$("$raiz/scripts/config-frontend.sh")"
  fi
  export VITE_API_URL VITE_COGNITO_USER_POOL_ID VITE_COGNITO_CLIENTE_ID
  (cd "$raiz/frontend" && npm run --silent build)
  dist="$raiz/frontend/dist"
  [ -f "$dist/index.html" ] && [ -d "$dist/assets" ] || { echo "El build no ha dejado index.html y assets/." >&2; exit 1; }
  no_es_de_staging "$dist/index.html"
fi

echo "3. Assets con hash: caché de un año"
aws_ s3 sync "$dist/assets" "s3://$bucket/assets" --cache-control "public, max-age=31536000, immutable" --only-show-errors

echo "4. Archivos sueltos (sin hash): siempre revalidados"
# Uno a uno y sin --delete: así nunca se toca index.html ni assets/.
for ruta in "$dist"/*; do
  nombre="${ruta##*/}"
  [ "$nombre" = index.html ] || [ "$nombre" = assets ] && continue
  recursivo=()
  [ -d "$ruta" ] && recursivo=(--recursive)
  aws_ s3 cp "$ruta" "s3://$bucket/$nombre" ${recursivo[@]+"${recursivo[@]}"} --cache-control "no-cache" --only-show-errors
done

echo "5. index.html: siempre revalidado"
aws_ s3 cp "$dist/index.html" "s3://$bucket/index.html" --cache-control "no-cache" --content-type "text/html; charset=utf-8" --only-show-errors

echo "6. Borrar assets viejos e invalidar index.html en CloudFront"
aws_ s3 sync "$dist/assets" "s3://$bucket/assets" --delete --only-show-errors
invalidacion="$(aws_ cloudfront create-invalidation --distribution-id "$distribucion" --paths "/" "/index.html" --query 'Invalidation.Id' --output text)"
echo "   invalidación $invalidacion (tarda unos segundos)"

echo
echo "Desplegada: https://$dominio"
