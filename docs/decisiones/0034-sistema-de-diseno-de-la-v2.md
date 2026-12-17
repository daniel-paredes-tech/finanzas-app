# 0034: Sistema de diseño de la v2

- **Estado:** aceptada (mejora 03, aprobada por el usuario el 15/12/2026)
- **Fecha:** 15/12/2026
- **Decidida por:** el usuario (dirección B · Hucha, con chips para las 4 categorías más usadas y "Otras…"; el 15/12/2026). Fuente del sistema y sin "Hoy puedes gastar" en Inicio: decisiones por defecto, reversibles. El resto, propuesto por el `arquitecto`. Plan: `docs/v2/03-interfaz.md`.
- **Modifica:** ADR 0013 (enmienda "Tema como paleta completa") y ADR 0033 (enmienda "Distintivo de staging")

## Contexto
La versión 2 quiere una interfaz más moderna en la que el tema de color tiña toda la app, no solo el acento. El usuario vio tres maquetas (`docs/v2/maquetas/`) y eligió la B, "Hucha": fondo teñido, tarjetas, chips grandes para el pulgar y barra flotante. Había que fijar, antes de escribir código:
- cómo se derivan los colores de cada tema sin escribir a mano 3 × 2 paletas, y cómo se garantiza el contraste WCAG AA en los seis casos;
- cómo se ordena `estilos.css` para que crezca sin pelear por la especificidad;
- la navegación de 8 vistas más Salir en un móvil, sin router;
- cómo funcionan los chips del formulario sin llamadas nuevas a la API;
- cómo se distinguen ingresos y gastos en los gráficos si los dos salen del tema;
- y respetar la CSP (`style-src 'self'`) y la accesibilidad que ya tenía la v1, con todo el aspecto saliendo de los tokens (sin estilos en línea en el JSX, punto 11).

## Decisión
1. **Un tono por tema.** Cada tema fija `--h` (tono) y el croma del acento en claro y en oscuro (verde 160, rosa 355, azul 260). Todos los colores salen de ahí con `oklch()`; las líneas, con `color-mix(in oklch, …)`; el modo, con `light-dark()` y `color-scheme`, como en la v1. Tokens: `--fondo`, `--superficie`, `--superficie-2`, `--texto`, `--texto-2`, `--acento`, `--sobre-acento`, `--error` (tono fijo), `--linea`, `--contorno`, `--serie-ingresos`, `--serie-gastos`, `--serie-gastos-trazo`, los dos del distintivo (ámbar fijo) y `--velo` (`oklch(0% 0 0 / 0.5)`, fijo en los dos modos, para el fondo del `dialog::backdrop`; no sale de `--texto` porque en oscuro el velo sería claro, y no entra en los pares de contraste). Valores en el plan, sección 3.1.
2. **El contraste lo comprueba un test leyendo `estilos.css`.** El test convierte OKLCH a sRGB, **recorta cada canal a sRGB** (lo que pinta el navegador) y calcula la luminancia WCAG del color recortado para cada par en uso en los 6 casos (texto ≥ 4,5:1, elementos gráficos ≥ 3:1). Comprueba también que ningún color base se sale de sRGB más de **0,06 por canal** (en rosa claro y azul claro, `--fondo`, `--superficie`, `--superficie-2` en azul y `--sobre-acento` llegan a 1,054; se mantienen los tres números por tema) y falla si no sabe leer un token. Para eso los tokens siguen una gramática fija (plan, 3.1). Vitest lee el CSS con `?raw` gracias a `test.css.include: [/estilos\.css/]` en `vite.config.ts`. Regla de uso: el acento nunca es texto sobre `--superficie-2` (4,58:1 en verde claro, demasiado cerca del límite). `--error` sí puede serlo (de 5,08 a 6,39:1 en los 6 casos; el par entra en el test).
3. **Tipografía del sistema:** `ui-rounded` con `system-ui` de alternativa, 0 KB. Escala de 0,75 a 3,25 rem; los campos nunca bajan de 1 rem.
4. **Espaciado, radios y sombra** en tokens (`--e1` a `--e8`, `--radio`, `--radio-s`, `--pildora`, `--alto-toque` de 44 px). En oscuro la sombra casi no se ve: la elevación la dan la luminosidad de las superficies (19 %, 25 % y 31 %) y un contorno de 1 px (`--contorno`) dibujado como primer anillo de la sombra.
5. **`estilos.css` en capas:** `@layer tokens, base, componentes, pantallas, ajustes;`, nada fuera de una capa y sin `!important`. La capa `base` da estilo a los elementos sin clase, para que las vistas no maquetadas hereden el diseño con solo añadir la clase `tarjeta` a sus bloques. Todas las reglas de `@media (forced-colors: active)` van en la capa `ajustes`, también las de los componentes (chips e interruptor). En `base`, `form` es una rejilla de una columna `minmax(0, 1fr)`, y ninguna rejilla de formulario lleva `1fr` o `auto` a secas como única pista: con `1fr` (que vale `minmax(auto, 1fr)`) la columna no baja del ancho propio de su contenido, y el importe grande habría ensanchado la página en el móvil.
6. **Accesibilidad:**
   - `prefers-contrast: more` iguala `--texto-2` y las líneas al texto;
   - en `forced-colors`, toda superficie tiene un borde (transparente fuera de ese modo), lo elegido lleva un **borde** `3px solid Highlight` (sin `outline`, con el relleno compensado para que el texto no se mueva), el foco (`:focus-visible` en chips, interruptor, barra y baldosas de la hoja) lleva `outline` `CanvasText` hacia fuera (son propiedades distintas: no se pisan cuando un elemento está elegido y enfocado a la vez), y los gráficos pasan a lleno frente a hueco;
   - un gráfico que repite un dato ya escrito en texto es decorativo (`aria-hidden="true"`): el anillo de la tasa no tiene `role` ni `aria-label`, porque la etiqueta y la cifra ya lo dicen;
   - animaciones solo con `prefers-reduced-motion: no-preference`;
   - nada de `opacity` para atenuar texto;
   - 44 px en todo lo que se pulsa.
7. **Navegación:** barra flotante abajo con Inicio, Resumen, Tickets y Más. "Más" abre un **`<dialog>` modal** con Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir, en una rejilla de 3 columnas `minmax(0, 1fr)`. El `<dialog>` no lleva relleno: lo lleva su único hijo, `.hoja-mas-cuerpo`, para que solo un toque en el fondo lo cierre. Al abrir, el código enfoca la baldosa de la vista actual o, si no está en la hoja, la primera (sin el `autoFocus` de React, que solo actúa al montar). Al cambiar de vista, el foco va a `<main>` (con el nombre de la vista). Sin router.
8. **Barra y teclado:** en pantallas táctiles, la barra se oculta mientras un campo de texto tiene el foco, con `:has()` y sin JavaScript.
9. **Formulario rápido:** importe grande, tipo como interruptor, categoría y método como chips (radios nativos), y el resto (fecha, fijo o variable, etiquetas y nota) en un `<details>` cuyo `open` es estado de React: empieza abierto solo al venir de un ticket, se abre cuando lo pide un evento (la fecha cambia a otra distinta de hoy o llega un error en un campo de dentro; el del importe no cuenta) y después la persona puede cerrarlo. No se deriva de la fecha. Los 4 chips de categoría son las más usadas del tipo en la lista del mes que Inicio **ya carga**, mostradas en el orden del catálogo y calculadas una vez por carga. Sin datos, las cuatro primeras del catálogo. "Otras…" abre el `<select>` con el resto. Con 5 categorías o menos (ingresos), todas son chips.
10. **Gráficos:** ingresos con relleno sólido del acento y gastos con relleno de luminosidad muy distinta (claro en claro, oscuro en oscuro) y trazo de `--texto-2`, más la leyenda en texto y la tabla de datos. Diferencia de luminosidad de al menos 25 puntos y ratio de al menos 2,5:1 entre las dos series, comprobados por el test.
11. **Ningún atributo `style`** en el JSX: regla de ESLint y test. No es por la CSP: React aplica `style={{}}` por CSSOM (`element.style`) y `style-src 'self'` lo permite; la CSP solo bloquea el atributo `style` del HTML y `setAttribute('style')`. Se prohíbe porque un estilo en línea se salta los tokens, el tema, el modo oscuro, `forced-colors` y el test de contraste, que solo lee `estilos.css`. Los SVG usan atributos de presentación.

## Alternativas descartadas
- **Paletas escritas a mano por tema y modo** (como el acento de la v1): seis paletas de unos 12 colores que mantener a mano, con el contraste revisado a ojo. Un tono y fórmulas dan lo mismo con tres números por tema.
- **Medir el contraste en un navegador real** (Playwright): más fiel al redondeo, pero añade una dependencia grande y un navegador al CI. El cálculo exacto desde los tokens basta, con un margen de 0,5 en todos los pares en uso.
- **Fuente propia en `woff2`** (una redondeada libre en el bucket, compatible con `font-src 'self'`): mismo carácter en Android, a cambio de decenas de KB y un `@font-face`. Se deja para después de ver staging en un Android (decisión por defecto, reversible).
- **"Hoy puedes gastar" en Inicio** (de la dirección C): una lectura más de la proyección en cada carga de Inicio. Se queda en Resumen (decisión por defecto, reversible).
- **Hoja "Más" con `popover`:** cierra al tocar fuera y con Escape sin código, pero no mueve el foco ni vuelve inerte el fondo (con Tab se sale a la página de detrás), su anuncio en los lectores de pantalla varía y jsdom no lo implementa. `<dialog>` ya se usa y se prueba en la app.
- **Barra con `interactive-widget=resizes-visual`:** es el comportamiento por defecto de Chrome, pero no de todos los navegadores de Android. **Con `visualViewport`:** JavaScript que reposiciona la barra, con parpadeos y difícil de probar.
- **Chips fijos por tipo** (siempre las cuatro primeras del catálogo): más simples y estables, pero obligan a abrir "Otras…" a quien gasta sobre todo en otras categorías. **Chips ordenados por frecuencia:** cambian de sitio bajo el pulgar. **Recordar los chips del mes anterior:** otra lectura o `localStorage`, que solo se permite para el tema (ADR 0013).
- **Mantener la paleta azul y naranja de los gráficos** de la v1: validada para daltonismo, pero ajena al tema, que es justo lo que pide la v2. Se sustituye la distinción por tono por luminosidad, trazo y leyenda.
- **Un archivo CSS por capa con `@import … layer()`:** más ordenado, pero depende de cómo Vite 8 resuelve `@import` con capas. Un solo archivo con bloques `@layer` es seguro y basta.
- **Bajar el croma para que todo quepa en sRGB** (exigir cada canal entre −0,001 y 1,001): un número más por tema, o fórmulas por tono, para ganar diferencias invisibles. Se calcula sobre el color recortado y se acota el recorte a 0,06 por canal.
- **Velo del `dialog::backdrop` derivado de `--texto`:** en oscuro el texto es claro y el velo aclararía el fondo en lugar de oscurecerlo. Se usa un token fijo, `--velo`.
- **Las otras dos maquetas:** A, "Libreta" (más contraste y menos esfuerzo, pero desplegables para todo) y C, "Cuadro" (densa, pestañas arriba lejos del pulgar). El usuario eligió B.

## Consecuencias
- **Se reescriben** `estilos.css` casi entero, la navegación de `App.tsx`, `FormularioRapido` y `ListaDelMes`, y sus tests (los de los `<select>` del formulario, la navegación y las fechas de la lista). Los nombres accesibles se conservan siempre que se puede ("Importe (€)", "Gasto", "Ingreso", "Plantillas", "Salir"), para que el resto de tests siga valiendo.
- Piezas nuevas: `dominio/categoriasFrecuentes.ts`, `navegacion/HojaMas.tsx`, `navegacion/Icono.tsx`, `informes/AnilloTasa.tsx` (prop `puntosBasicos`, la tasa en puntos básicos del ADR 0017; el SVG es decorativo y la tasa va en texto), `tituloDelDia` en `fechas.ts` y `src/pruebas/color.ts` (cálculo de color de los tests). Las barras del gráfico por categoría pasan a `.barra-grafico`, y `.barra` queda para la navegación. Sin dependencias de npm nuevas.
- Un cambio de un token que baje el contraste de cualquier par en uso, en cualquiera de los seis casos, rompe un test.
- `ui-rounded` solo existe en Apple: en Android y Windows se ve la letra del sistema.
- Mínimo de navegador: Safari 17.5, Chrome 123 y Firefox 120 (por `light-dark()`, que ya usaba la v1); `:has()` es Baseline desde 12/2023.
- Sin cambios en AWS, la CSP, las cabeceras ni la API. Volver a `v1.0.0` es seguro (ensayado el 17/12/2026: `v2.0.0` → `v1.0.0` → `v2.0.0`, ver `docs/estado.md`): misma API y misma clave y valores del tema en `localStorage`.
- Los chips el día 1 de cada mes vuelven a las cuatro primeras del catálogo hasta que haya movimientos.
- El contraste se calcula sobre el color recortado canal a canal. Si un navegador redujera el croma en su lugar (CSS Color 4 lo permite), el color pintado diferiría muy poco, con un recorte de 0,06 como máximo.

## Correcciones tras la tanda 1 (15/12/2026)
Aprobadas por el usuario el 15/12/2026 y aplicadas arriba y en el plan (sección 14):
1. La prohibición de `style` en el JSX se justifica por los tokens, no por la CSP (Contexto y punto 11).
2. Los tests leen `estilos.css` con `?raw` y `test.css.include` en `vite.config.ts` (punto 2).
3. Contraste sobre el color recortado a sRGB, con un recorte admitido de hasta 0,06 por canal; los tres números por tema no cambian (punto 2 y alternativas).
4. Token `--velo` para el `dialog::backdrop` (punto 1 y alternativas).
5. El par prohibido `acento` sobre `superficie-2` en verde claro da 4,58:1, no 4,50 (punto 2).

## Correcciones tras las tandas 4 a 7 (16/12/2026)
Aprobadas por el usuario el 16/12/2026. Aplicadas arriba y en el plan (sección 14.2) para que el texto describa el código. No cambian ninguna decisión:
1. El `open` del `<details>` del formulario es estado de React que abren los eventos (ticket, fecha distinta de hoy, error en un campo de dentro) y la persona puede cerrar; no se deriva de la fecha (punto 9).
2. Todas las reglas de `forced-colors` van en la capa `ajustes`, también las de chips e interruptor (punto 5).
3. `--error` sobre `--superficie-2` se admite como texto y lo comprueba el test (punto 2).
4. Piezas con su ruta real: `navegacion/HojaMas.tsx` y `navegacion/Icono.tsx` (no `comun/`), `AnilloTasa` con la tasa en puntos básicos, `tituloDelDia` y `.barra-grafico` (Consecuencias).

## Correcciones tras la primera revisión (17/12/2026)
Aprobadas por el usuario el 16/12/2026. Salen de la primera pasada del `revisor` (16/12/2026) y se aplican arriba y en el plan (sección 14.3); el implementador las llevó al código el 17/12/2026. No cambian ninguna decisión: corrigen un error y afinan la accesibilidad.
1. `form` con `grid-template-columns: minmax(0, 1fr)` en `base` y ninguna rejilla de formulario con `1fr` o `auto` a secas como única pista (también `.filtros`). Era el bloqueante: el importe de 52 px no encogía por debajo de unos 500 px y ensanchaba la página en el móvil (punto 5).
2. Hoja "Más": `<dialog>` sin relleno con un único hijo `.hoja-mas-cuerpo`, rejilla `repeat(3, minmax(0, 1fr))` con `overflow-wrap: anywhere`, y foco al abrir puesto por el código en la baldosa actual o en la primera, sin `autoFocus` (punto 7).
3. Alto contraste: lo elegido (`Highlight`) y el foco (`CanvasText`) se distinguen (punto 6). Primero con dos `outline` de offset distinto; la segunda revisión lo cambió a borde para lo elegido (ver abajo).
4. Anillo de la tasa decorativo (`aria-hidden="true"`, sin `role` ni `aria-label`) y "Sin ingresos este mes" con `.cifra-valor-menor` (punto 6 y Consecuencias).
5. La guarda de `deploy-frontend.sh` detecta la marca de staging con comillas dobles, simples o sin comillas (detalle en el plan, 5.2; la decisión del distintivo es la enmienda al ADR 0033 y no cambia).
6. El plan describe el código: Registrar es un botón de su ancho junto a Cancelar, y la capa `base` no estiliza títulos, `table` ni `meter` (plan, 3.3 y 4.4).

## Correcciones tras la segunda revisión (17/12/2026)
Aprobadas por el usuario el 17/12/2026. Salen de la segunda pasada del `revisor` (`Veredicto: SIN BLOQUEANTES`), están en el código y se recogen en el plan (sección 14.4). No cambian ninguna decisión.
1. Alto contraste: lo elegido lleva **borde** `3px solid Highlight` en lugar de `outline`, con el relleno compensado, y el foco conserva el `outline` `CanvasText`. Con dos `outline`, el del foco tapaba al de lo elegido en la baldosa actual de la hoja; con propiedades distintas no se pisan (punto 6).
2. `minmax(0, 1fr)` también en `form details[open]` y `.nuevo-presupuesto` (punto 5).
3. La guarda de `deploy-frontend.sh` no distingue mayúsculas, ve la marca pegada al atributo anterior y falla cerrada si no puede leer `index.html` (detalle en el plan, 5.2).
