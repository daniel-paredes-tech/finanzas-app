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
- y respetar la CSP (`style-src 'self'`, sin estilos en línea) y la accesibilidad que ya tenía la v1.

## Decisión
1. **Un tono por tema.** Cada tema fija `--h` (tono) y el croma del acento en claro y en oscuro (verde 160, rosa 355, azul 260). Todos los colores salen de ahí con `oklch()`; las líneas, con `color-mix(in oklch, …)`; el modo, con `light-dark()` y `color-scheme`, como en la v1. Tokens: `--fondo`, `--superficie`, `--superficie-2`, `--texto`, `--texto-2`, `--acento`, `--sobre-acento`, `--error` (tono fijo), `--linea`, `--contorno`, `--serie-ingresos`, `--serie-gastos`, `--serie-gastos-trazo` y los dos del distintivo (ámbar fijo). Valores en el plan, sección 3.1.
2. **El contraste lo comprueba un test leyendo `estilos.css`.** El test convierte OKLCH a sRGB y calcula la luminancia WCAG para cada par en uso en los 6 casos (texto ≥ 4,5:1, elementos gráficos ≥ 3:1), comprueba que todos los colores caen dentro de sRGB y falla si no sabe leer un token. Para eso los tokens siguen una gramática fija (plan, 3.1). Regla de uso: el acento nunca es texto sobre `--superficie-2` (4,50:1 en verde claro).
3. **Tipografía del sistema:** `ui-rounded` con `system-ui` de alternativa, 0 KB. Escala de 0,75 a 3,25 rem; los campos nunca bajan de 1 rem.
4. **Espaciado, radios y sombra** en tokens (`--e1` a `--e8`, `--radio`, `--radio-s`, `--pildora`, `--alto-toque` de 44 px). En oscuro la sombra casi no se ve: la elevación la dan la luminosidad de las superficies (19 %, 25 % y 31 %) y un contorno de 1 px (`--contorno`) dibujado como primer anillo de la sombra.
5. **`estilos.css` en capas:** `@layer tokens, base, componentes, pantallas, ajustes;`, nada fuera de una capa y sin `!important`. La capa `base` da estilo a los elementos sin clase, para que las vistas no maquetadas hereden el diseño con solo añadir la clase `tarjeta` a sus bloques.
6. **Accesibilidad:**
   - `prefers-contrast: more` iguala `--texto-2` y las líneas al texto;
   - en `forced-colors`, toda superficie tiene un borde (transparente fuera de ese modo), lo elegido lleva `outline` `Highlight` y los gráficos pasan a lleno frente a hueco;
   - animaciones solo con `prefers-reduced-motion: no-preference`;
   - nada de `opacity` para atenuar texto;
   - 44 px en todo lo que se pulsa.
7. **Navegación:** barra flotante abajo con Inicio, Resumen, Tickets y Más. "Más" abre un **`<dialog>` modal** con Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir. Al cambiar de vista, el foco va a `<main>` (con el nombre de la vista). Sin router.
8. **Barra y teclado:** en pantallas táctiles, la barra se oculta mientras un campo de texto tiene el foco, con `:has()` y sin JavaScript.
9. **Formulario rápido:** importe grande, tipo como interruptor, categoría y método como chips (radios nativos), y el resto (fecha, fijo o variable, etiquetas y nota) en un `<details>` que se abre solo con un error dentro, al venir de un ticket o con una fecha que no es hoy. Los 4 chips de categoría son las más usadas del tipo en la lista del mes que Inicio **ya carga**, mostradas en el orden del catálogo y calculadas una vez por carga. Sin datos, las cuatro primeras del catálogo. "Otras…" abre el `<select>` con el resto. Con 5 categorías o menos (ingresos), todas son chips.
10. **Gráficos:** ingresos con relleno sólido del acento y gastos con relleno de luminosidad muy distinta (claro en claro, oscuro en oscuro) y trazo de `--texto-2`, más la leyenda en texto y la tabla de datos. Diferencia de luminosidad de al menos 25 puntos y ratio de al menos 2,5:1 entre las dos series, comprobados por el test.
11. **Ningún atributo `style`** en el JSX (la CSP lo bloquearía): regla de ESLint y test. Los SVG usan atributos de presentación.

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
- **Las otras dos maquetas:** A, "Libreta" (más contraste y menos esfuerzo, pero desplegables para todo) y C, "Cuadro" (densa, pestañas arriba lejos del pulgar). El usuario eligió B.

## Consecuencias
- **Se reescriben** `estilos.css` casi entero, la navegación de `App.tsx`, `FormularioRapido` y `ListaDelMes`, y sus tests (los de los `<select>` del formulario, la navegación y las fechas de la lista). Los nombres accesibles se conservan siempre que se puede ("Importe (€)", "Gasto", "Ingreso", "Plantillas", "Salir"), para que el resto de tests siga valiendo.
- Piezas nuevas: `dominio/categoriasFrecuentes.ts`, `comun/HojaMas.tsx`, `comun/Icono.tsx`, `informes/AnilloTasa.tsx` y `src/pruebas/color.ts` (cálculo de color de los tests). Sin dependencias de npm nuevas.
- Un cambio de un token que baje el contraste de cualquier par en uso, en cualquiera de los seis casos, rompe un test.
- `ui-rounded` solo existe en Apple: en Android y Windows se ve la letra del sistema.
- Mínimo de navegador: Safari 17.5, Chrome 123 y Firefox 120 (por `light-dark()`, que ya usaba la v1); `:has()` es Baseline desde 12/2023.
- Sin cambios en AWS, la CSP, las cabeceras ni la API. Volver a `v1.0.0` es seguro: misma API y misma clave y valores del tema en `localStorage`.
- Los chips el día 1 de cada mes vuelven a las cuatro primeras del catálogo hasta que haya movimientos.
