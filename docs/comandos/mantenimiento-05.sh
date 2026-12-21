#!/usr/bin/env bash
# Mantenimiento 05 (21/12/2026): el lector del ZIP de portabilidad acepta el ZIP rehecho por el Mac
# (Safari lo descomprime y el Finder lo recomprime en una carpeta con entradas __MACOSX/).
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez. Sin secretos.
# Solo cambia el código: sin recursos nuevos ni cambios de IAM, colas, reglas o rutas.

# 1. Copia de vuelta atrás de las 6 Lambdas que cambian (dist/ está en .gitignore), verificada con
#    su CodeSha256 (6 de 6). Cambian las 3 de portabilidad (lector_zip.py) y las 3 de plataforma,
#    porque su zip lleva el dominio de todos los contextos.
for F in finanzas-publicador-eventos finanzas-pre-registro finanzas-tras-confirmar \
  finanzas-portabilidad-eventos finanzas-portabilidad-archivos finanzas-portabilidad-api; do
  curl -s -o "dist/vuelta-atras-m05/${F}.zip" \
    "$(aws lambda get-function --function-name "${F}" --profile finanzas --query Code.Location --output text)"
done

# 2. Redespliegue en ese orden (la API la última), cada una seguida de
#    `aws lambda wait function-updated --function-name <F> --profile finanzas`:
aws lambda update-function-code --function-name <F> --zip-file fileb://dist/<contexto>.zip --profile finanzas
# Volver atrás: --zip-file fileb://dist/vuelta-atras-m05/<F>.zip

# 3. Resultado: scripts/comprobar-deriva.sh 29 de 29; alarma finanzas-lambda-errores en OK.
