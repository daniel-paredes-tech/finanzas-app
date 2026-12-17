#!/usr/bin/env bash
# Mejora 03: interfaz v2, dirección B · Hucha (ADR 0034, enmiendas a 0013 y 0033; plan
# docs/v2/03-interfaz.md). Rama mejoras/03-interfaz.
# Registro de los comandos ejecutados, en orden. NO es un script para lanzar de una vez.
# Sin recursos nuevos: solo despliegues de la web con scripts/deploy-frontend.sh. Sin secretos.

# ---------------------------------------------------------------------------
# 1 Primera publicación de la v2 en staging, desde el equipo, 17/12/2026 (parte A de la E2E,
#   antes de fusionar). El script construye con VITE_ENTORNO=staging porque el bucket es de
#   staging. Resultado: index-D0brO-o9.js e index-DBTmFek-.css; invalidación
#   IB1CMHBSL41BSF5N7J2HZK7SD6. Producción sin tocar (sigue en index-TmK6WfrG.js, v1.0.0).
# ---------------------------------------------------------------------------
aws login --profile finanzas
WEB_BUCKET=finanzas-web-staging-5edb5483 WEB_DISTRIBUCION=E13NVG9NCN8ZIB scripts/deploy-frontend.sh
