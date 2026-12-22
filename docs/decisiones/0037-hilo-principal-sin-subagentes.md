# 0037: Hilo principal sin subagentes

- **Estado:** aceptada (mantenimiento 06)
- **Fecha:** 2026-12-21
- **Decidida por:** el usuario
- **Sustituye a:** ADR 0031 (harness de cinco agentes)
- **Modifica:** CLAUDE.md (secciones 1 y 6), la skill `/cerrar-etapa` y el CI. El usuario borra `.claude/agents/` y `.claude/hooks/agentes/` y actualiza la skill.

## Contexto
El ADR 0031 repartió el trabajo entre cinco subagentes (arquitecto, tester, implementador, revisor y documentador) con hooks propios. Funcionó, pero salió caro: cada subagente arranca sin contexto y vuelve a leer los documentos (entre 200.000 y 730.000 tokens por ronda), y cada traspaso añade espera. En la mejora 05 se gastó el 40 % de los tokens de la semana. Además, para cambios pequeños el bucle completo es desproporcionado.

## Decisión
1. **Sin subagentes.** El hilo principal planifica, escribe tests y código, toca AWS (con confirmación), se autorrevisa y documenta. Solo lanza un agente si el usuario lo pide.
2. **Eficiencia de tokens como regla de prioridad alta** (CLAUDE.md, sección 1): leer lo justo, no releer, explicaciones breves, recortar el alcance y proponer `/compact`.
3. **La revisión independiente se sustituye por** una autorrevisión del diff con tres listas (arquitectura, seguridad e interfaz) antes de cerrar, y, cuando el usuario quiera una segunda opinión, `/code-review` o `/security-review`.
4. **Se mantienen** las barreras que no dependen de los agentes: permisos, hook guardián, hook de calidad (capas, contextos y lint tras cada edición), hook de contexto, CI con lint, tests y contratos, y la Definition of Done de `/cerrar-etapa`.
5. Se retiran `.claude/agents/`, `.claude/hooks/agentes/`, `scripts/probar-hooks-agentes.sh` y su trabajo `harness` en el CI.

## Alternativas
- **Mantener los cinco agentes:** separación de papeles garantizada por hooks, pero con un coste en tokens y tiempo que el usuario no quiere asumir.
- **Modo ligero y modo completo:** sin agentes en lo pequeño y con agentes en lo grande. Se descarta porque mantener los dos caminos (agentes, hooks y su prueba) también cuesta, y el usuario prefiere uno solo.
- **Quedarse solo con el revisor:** mantiene una mirada independiente, pero se paga en cada bloque. `/code-review` cubre esa necesidad cuando se pida.

## Consecuencias
- Menos tokens y menos espera por bloque.
- Se pierde la garantía por diseño de que quien escribe el código no toca los tests. Se compensa con la regla de CLAUDE.md ("nunca arreglar un test para ponerlo en verde sin decirlo"), el CI y la autorrevisión.
- Se pierde el hook `sin-secretos.sh` de los agentes. La regla de no escribir secretos (CLAUDE.md, sección 4) sigue vigente, y la Definition of Done revisa los comandos y el registro.
- Los ADRs anteriores que mencionan agentes (0001, 0017, 0031, 0034 y 0035) se quedan como historia.
