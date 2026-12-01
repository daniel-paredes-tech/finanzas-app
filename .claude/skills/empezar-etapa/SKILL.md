---
name: empezar-etapa
description: Arranca una etapa del proyecto finanzas-app. Úsala cuando el usuario quiera empezar o continuar una etapa.
argument-hint: "[número de etapa]"
disable-model-invocation: true
---

1. Lee `docs/estado.md` y, en `docs/etapas.md`, la etapa indicada por el usuario (si no la indica, la siguiente pendiente). Lee también los documentos de `docs/` que esa etapa toque (modelo de datos, eventos, API...) y los ADRs relacionados.
2. Comprueba que la etapa anterior está cerrada según `docs/estado.md`. Si no, avisa y para.
3. Explica en pocas frases el objetivo de la etapa y los conceptos de AWS y de diseño que se van a aprender.
4. Presenta el plan en pasos numerados siguiendo el bucle de trabajo de la sección 6 de CLAUDE.md: contrato, tests, código, recursos AWS, prueba de extremo a extremo, aviso de commit (que hace el usuario). Para cada recurso AWS indica también los recursos "invisibles" que conlleva.
5. Indica qué ADRs habrá que escribir.
6. **Espera la aprobación del usuario antes de tocar nada.**
7. Al aprobarse, pide al usuario que cree él la rama de la etapa (`etapa/NN-nombre`) desde `main` actualizado, explicándole los comandos sin ejecutarlos. Compruébalo con `git status` y entonces actualiza `docs/estado.md` con la etapa en curso y su plan.
