#!/usr/bin/env bash
# Mejora 06: editar movimientos desde la lista del mes. Rama 06-mejoras/editar-movimientos.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin recursos nuevos: solo despliegues de la web con scripts/deploy-frontend.sh. Sin secretos.

# ---------------------------------------------------------------------------
# 1 Publicación en staging desde el equipo, 22/12/2026 (E2E antes de fusionar). El script
#   construye con VITE_ENTORNO=staging porque el bucket es de staging. Resultado:
#   index-DbBSb1L_.js e index-D62SzDha.css; invalidación IEJDABE9JTWR4W04KCEJJVCPBW.
#   Producción sin tocar (sigue en la v2.1.0).
# ---------------------------------------------------------------------------
aws login --profile finanzas
WEB_BUCKET=finanzas-web-staging-5edb5483 WEB_DISTRIBUCION=E13NVG9NCN8ZIB scripts/deploy-frontend.sh
