# 0028: Sin Terraform: la CLI y el registro como fuente de la infraestructura

- **Estado:** sustituida por el ADR 0038 (23/12/2026)
- **Fecha:** 2026-12-13
- **Decidida por:** el usuario (mantenimiento 02, cierre del proyecto)

## Contexto
El plan original (`docs/etapas.md`, CLAUDE.md) era montar todo con la AWS CLI, registrando cada recurso, y en una última etapa (la 10) codificarlo en Terraform con bloques `import`, comprobar `terraform plan` sin cambios y hacer una réplica en otra región.

Tras la etapa 9 el usuario aparcó la etapa 10 (13/12/2026) y, en el mantenimiento 02, decidió descartarla para terminar el proyecto y empezar a usar la app de verdad.

## Decisión
- **No habrá etapa 10.** La infraestructura sigue gestionada con la CLI (`GestionadoPor=cli`).
- La fuente de verdad de la infraestructura es:
  - `docs/registro-recursos.md`: el inventario de cada recurso, incluidos los "invisibles" (roles, permisos, mapeos, destinos);
  - `docs/comandos/etapa-N.sh` y `docs/comandos/mantenimiento-NN.sh`: los comandos exactos, sin secretos;
  - `infra/`: los JSON de políticas, alarmas, reglas, programaciones y configuración que esos comandos usan.
- Las notas "en Terraform, …" del registro se quedan: no estorban y orientan si algún día se importa.
- Cualquier recurso nuevo o cambiado se sigue registrando como hasta ahora (skill `/registrar-recurso`).

## Alternativas descartadas
- **Hacer la etapa 10:** es el paso "de portfolio" más vistoso, pero son unos 300 recursos que importar y refactorizar, y el usuario prefiere usar la app ya.
- **Terraform solo para lo nuevo:** mezclar dos formas de gestionar la misma cuenta confunde más de lo que ayuda.

## Consecuencias
- No hay réplica automatizada: reconstruir la app en otra cuenta significa seguir los `docs/comandos/` en orden, a mano.
- Queda sin hacer el pendiente "permisos IAM por atributo" (`dynamodb:Attributes`), que se iba a valorar al codificar los roles: **riesgo aceptado**. Las políticas ya limitan cada rol a las claves `USER#*` (`LeadingKeys`) y a acciones concretas; el riesgo que queda es un fallo de nuestro propio código que lea o toque otros ítems de la misma persona.
- Terraform deja de ser requisito: el README ya no pide instalarlo.
- Si el proyecto se retoma con Terraform, este ADR se sustituye por uno nuevo; el registro sigue siendo la lista de importación.
