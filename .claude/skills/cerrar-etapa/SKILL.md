---
name: cerrar-etapa
description: Verifica la Definition of Done de la etapa en curso y la cierra. Úsala cuando el usuario quiera dar por terminada una etapa.
disable-model-invocation: true
---

Recorre la Definition of Done de la sección 6 de CLAUDE.md sin saltarte ningún punto:

1. Ejecuta `make lint test contratos` y muestra el resultado.
2. Repasa con el usuario la prueba de extremo a extremo y los criterios de "terminado" de la etapa en `docs/etapas.md`, incluidas las pruebas de idempotencia (misma `Idempotency-Key`, mismo evento dos veces, misma ejecución programada dos veces) y de versionado (`If-Match` antiguo → 412) que apliquen.
3. Comprueba que la infraestructura coincide con el código (ADR 0038):
- `terraform -chdir=infra/terraform plan -detailed-exitcode` debe dar 0; si da 2, muestra qué cambia y por qué.
- `scripts/comprobar-deriva.sh` debe dar "N de N": el código desplegado en las Lambdas es el de la rama.
- Cruza `aws resourcegroupstaggingapi get-resources --tag-filters Key=Proyecto,Values=finanzas-app --profile finanzas` con `terraform -chdir=infra/terraform show -json | jq -r '.. | .arn? // empty' | sort -u` y señala todo lo que no esté en el estado, salvo las exclusiones del ADR 0038 (bucket del estado, parámetro SSM del código de invitación, suscripciones de email).
4. Comprueba que `docs/comandos/<bloque>.sh` y `infra/terraform/` no contienen secretos ni datos personales (contraseñas, tokens, claves, emails): solo marcadores o variables. Los emails van en `infra/terraform/avisos.auto.tfvars`, que no debe aparecer en `git status` ni en ningún commit.
5. Comprueba que existen los ADRs de las decisiones nuevas.
6. Haz la autorrevisión de todos los cambios del bloque (git diff --merge-base main y lo que no esté commiteado) con tres listas: arquitectura, seguridad e interfaz. Si hay bloqueantes, la etapa no se cierra: corrígelos (añadiendo el test que falte) y repite la revisión.
7. Si todo está en verde: actualiza tú docs/estado.md (bloque cerrado, qué se aprendió y qué sigue), CHANGELOG.md y lo demás que haya cambiado. Después, sin ejecutar ningún comando de Git que modifique nada, dile al usuario qué falta por commitear, propón el mensaje en Conventional Commits y el título y la descripción del pull request. Espera a que el usuario confirme que lo ha creado y fusionado, y compruébalo con git log.
8. Termina con un resumen de lo aprendido en la etapa, pensado para que el usuario pueda explicarlo en una entrevista.
