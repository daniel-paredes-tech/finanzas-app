# PR: mejora 03, interfaz v2

**Título:** feat(frontend): interfaz v2 dirección B Hucha, tema que tiñe toda la app y distintivo de staging

## Qué cambia
Mejora 03 de la versión 2: interfaz nueva (maqueta B · Hucha, elegida por el usuario; ADR 0034). Solo la web: sin cambios en la API, los datos ni AWS.
- Estilos en 5 capas (`@layer`) con tokens que el tema (verde, rosa o azul) tiñe por completo, en claro y en oscuro. Se retira la paleta azul y naranja.
- Navegación: barra flotante (Inicio, Resumen, Tickets y Más) y hoja "Más" en `<dialog>` modal. El foco va a `<main>` al cambiar de vista.
- Formulario rápido: importe grande, interruptor Gasto/Ingreso, chips de categoría (`dominio/categoriasFrecuentes.ts`) y de método, y `<details>` con el resto. Envío idempotente, doble toque, 409 y 422 sin cambios.
- Inicio con la lista agrupada por día y baldosas de plantilla; Resumen con el anillo de la tasa de ahorro (`AnilloTasa`, en puntos básicos).
- Accesibilidad: `prefers-contrast`, `forced-colors` (lo elegido distinto del foco), movimiento reducido, 44 px y foco visible en los gráficos.
- Distintivo "Staging · datos reales" y título "[staging]" solo con `VITE_ENTORNO=staging` (plugin de Vite que marca solo `index.html`). `cd-staging.yml` lo fija con un literal y `deploy-frontend.sh` lo fija o quita según el destino, se niega a subir a producción un `index.html` marcado y falla cerrado si no puede leerlo.
- ESLint y test contra el atributo `style` en JSX.

## Cómo se ha probado
- `make lint test contratos` en verde (17/12/2026): 1.482 unitarios, 807 de integración, 1.033 del frontend y 952 de contratos.
- Pruebas de mutación del hilo principal en el formulario (1, 2 y 3 tests en rojo según la mutación; código restaurado).
- Dos builds reales comparados (con y sin `VITE_ENTORNO=staging`): solo difiere `index.html`; con `VITE_ENTORNO=Staging` el build falla.
- Contraste WCAG calculado desde los tokens (4,5:1 en texto y 3:1 en lo no textual), en los 3 temas, en claro y en oscuro.
- `revisor`: primera pasada con 1 bloqueante (la rejilla del formulario ensanchaba la página en el móvil) y 7 mejoras, aplicadas; segunda pasada `Veredicto: SIN BLOQUEANTES` y sus 7 mejoras, también aplicadas.
- E2E parte A (17/12/2026): v2 en staging desde el equipo (invalidación `IB1CMHBSL41BSF5N7J2HZK7SD6`, `index-D0brO-o9.js`, `data-entorno="staging"`); producción intacta en `index-TmK6WfrG.js` (v1.0.0). El usuario la revisó en el móvil y el ordenador.

## Recursos de AWS
Ninguno nuevo ni modificado (CSP, cabeceras, CORS y roles sin cambios). Un despliegue de la web a staging (`docs/comandos/mejora-03.sh`).

## ADRs
- 0034, sistema de diseño de la v2 (nuevo).
- Enmienda al 0013 (el tema es una paleta completa).
- Enmienda al 0033 (distintivo de staging).

## Después de fusionar (E2E parte B)
1. `cd-staging` en verde, con el distintivo puesto por el workflow.
2. Etiqueta `v2.0.0` sobre el commit de fusión: `cd-produccion` en verde, los mismos assets que staging e `index.html` sin `data-entorno`.
3. Vuelta atrás a `v1.0.0` con *Run workflow* (la lanza el usuario) y regreso a `v2.0.0`.
4. `/cerrar-etapa`.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
