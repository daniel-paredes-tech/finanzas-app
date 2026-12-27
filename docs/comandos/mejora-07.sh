#!/usr/bin/env bash
# Mejora 07: filtrar por categoría y ver los movimientos desde Resumen. Rama mejoras/07-filtro-categoria.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin recursos nuevos: solo despliegues de la web con scripts/deploy-frontend.sh. Sin secretos.

# ---------------------------------------------------------------------------
# 1 Publicación en staging desde el equipo, 27/12/2026 (E2E antes de fusionar). Resultado:
#   index-BRQCvGMy.js e index-Bjkr0o2A.css; invalidación ID7Q30DNEUU7M7WQLGWCSRATJ2.
#   Producción sin tocar (index-C_vZiB8n.js antes y después).
# ---------------------------------------------------------------------------
WEB_BUCKET=finanzas-web-staging-5edb5483 WEB_DISTRIBUCION=E13NVG9NCN8ZIB scripts/deploy-frontend.sh
