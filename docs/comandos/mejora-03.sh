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

# ---------------------------------------------------------------------------
# 2 Tras fusionar el PR #20 (17/12/2026), desde GitHub Actions y no desde el equipo:
#   - cd-staging al fusionar en main (c27644e): invalidación I5I49RW4PJOWY4K8PIW04IBV63.
#   - Etiqueta v2.0.0 (la crea y sube el usuario) y cd-produccion: invalidación
#     I67558H9X7W3YSZSGZWPF4FQXX. Mismos assets que staging (index-D0brO-o9.js).
#   Comprobaciones de solo lectura del hilo principal:
# ---------------------------------------------------------------------------
aws cloudfront list-invalidations --distribution-id E13NVG9NCN8ZIB --profile finanzas
aws cloudfront list-invalidations --distribution-id E11JG4XWC1ZG0Q --profile finanzas

# ---------------------------------------------------------------------------
# 3 Ensayo de vuelta atrás (17/12/2026), desde GitHub Actions (Run workflow, lo lanza el usuario):
#   - cd-produccion desde la etiqueta v1.0.0: invalidación I5DL1863HGKIGASGWXP1YGIGWD; producción
#     sirve otra vez index-TmK6WfrG.js (el asset de la v1.0.0 del 14/12/2026).
#   - cd-produccion desde la etiqueta v2.0.0: invalidación I1ZHCRGG6MQ97D5H16SJD2FIIV; vuelve
#     index-D0brO-o9.js. Comprobado con curl, shasum y:
# ---------------------------------------------------------------------------
aws cloudfront list-invalidations --distribution-id E11JG4XWC1ZG0Q --profile finanzas
