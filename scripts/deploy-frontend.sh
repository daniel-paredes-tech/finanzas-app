#!/usr/bin/env bash
# Despliega la web en S3 + CloudFront (ADR 0014).
#
#   scripts/deploy-frontend.sh
#
# 1. Lee de AWS (solo lectura) la configuración de la web, el bucket y la distribución: nada
#    de IDs escritos a mano.
# 2. Construye la web (tsc + vite build) con esa configuración.
# 3. Sube primero los archivos con hash (assets/) con caché de un año, `immutable`: su nombre
#    cambia cuando cambia su contenido, así que nunca hay que invalidarlos.
# 4. Después, index.html con `no-cache`: el navegador y CloudFront lo revalidan siempre, y así
#    apunta enseguida a los assets nuevos. Va después para que nunca apunte a algo que aún no
#    está subido.
# 5. Borra los assets viejos que ya no usa ningún index.html, e invalida "/" e "/index.html"
#    en CloudFront (las 1.000 primeras rutas al mes son gratis).
#
# Necesita la AWS CLI con una sesión vigente (aws login --profile finanzas) y frontend/
# instalado (make instalar).
set -euo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

uno() { # <descripción> <valor>: exactamente un valor, o error
  local cuantos
  cuantos="$(wc -w <<<"$2" | tr -d ' ')"
  if [ "$cuantos" != 1 ]; then
    echo "No encuentro $1 (o hay $cuantos). ¿Sesión de aws login caducada?" >&2
    exit 1
  fi
  printf '%s' "$2"
}

echo "1. Configuración, bucket y distribución (lectura de AWS)"
eval "$("$raiz/scripts/config-frontend.sh")"
bucket="$(aws s3api list-buckets --profile finanzas --query "Buckets[?starts_with(Name, 'finanzas-web-')].Name" --output text)"
bucket="$(uno "el bucket finanzas-web-*" "$bucket")"
origen="$bucket.s3.eu-south-2.amazonaws.com"
distribucion="$(aws cloudfront list-distributions --profile finanzas --query "DistributionList.Items[?Origins.Items[0].DomainName=='$origen'].Id" --output text)"
distribucion="$(uno "la distribución de $bucket" "$distribucion")"
dominio="$(aws cloudfront get-distribution --id "$distribucion" --profile finanzas --query 'Distribution.DomainName' --output text)"
echo "   bucket $bucket · distribución $distribucion · https://$dominio"

echo "2. Construir la web"
(cd "$raiz/frontend" && npm run --silent build)
dist="$raiz/frontend/dist"
[ -f "$dist/index.html" ] && [ -d "$dist/assets" ] || { echo "El build no ha dejado index.html y assets/." >&2; exit 1; }

echo "3. Assets con hash: caché de un año"
aws s3 sync "$dist/assets" "s3://$bucket/assets" --cache-control "public, max-age=31536000, immutable" --only-show-errors --profile finanzas

echo "4. index.html: siempre revalidado"
aws s3 cp "$dist/index.html" "s3://$bucket/index.html" --cache-control "no-cache" --content-type "text/html; charset=utf-8" --only-show-errors --profile finanzas

echo "5. Borrar assets viejos e invalidar index.html en CloudFront"
aws s3 sync "$dist/assets" "s3://$bucket/assets" --delete --only-show-errors --profile finanzas
invalidacion="$(aws cloudfront create-invalidation --distribution-id "$distribucion" --paths "/" "/index.html" --profile finanzas --query 'Invalidation.Id' --output text)"
echo "   invalidación $invalidacion (tarda unos segundos)"

echo
echo "Desplegada: https://$dominio"
