# Mejora 03: interfaz v2 (plan)

- **Estado:** terminado; mejora cerrada el 17/12/2026 (sección 12). Aprobado por el usuario el 15/12/2026; corregido tras la tanda 1 el 15/12/2026, tras las tandas 4 a 7 el 16/12/2026 y tras la primera y la segunda pasada del `revisor` el 17/12/2026 (sección 14)
- **Fecha:** 15/12/2026
- **Rama:** `mejoras/03-interfaz`
- **Dirección elegida:** B · Hucha ([`maquetas/b-hucha.html`](maquetas/b-hucha.html)), elegida por el usuario el 15/12/2026
- **ADRs:** [0034, sistema de diseño de la v2](../decisiones/0034-sistema-de-diseno-de-la-v2.md) (nuevo); enmiendas al [0013](../decisiones/0013-frontend.md) (el tema es una paleta completa) y al [0033](../decisiones/0033-staging-de-la-web-contra-produccion.md) (distintivo de staging)

## 1. Objetivo
1. Pasar toda la web a la dirección B: fondo teñido por el tema, tarjetas, chips para el pulgar, barra flotante con "Más" e importe grande.
2. **Un tono por tema** (`--h`) del que sale toda la paleta, en claro y en oscuro, con contraste WCAG AA comprobado por tests en los seis casos (3 temas × 2 modos).
3. **Distintivo de staging** solo en staging, activado por `VITE_ENTORNO=staging` en el build, sin que cambie el JavaScript ni el CSS publicado (staging y producción sirven **los mismos assets**).
4. Publicar como `v2.0.0` y ensayar de verdad la vuelta atrás a `v1.0.0` y de nuevo a `v2.0.0`.

Sin cambios en la API, en los contratos, en AWS ni en la CSP. Etiqueta de la mejora: `Etapa=v2-03` (no se crea ningún recurso).

## 2. Decisiones

### 2.1 Tomadas por el usuario (15/12/2026)
- **D1. Dirección B · Hucha.** Chips para las 4 categorías más usadas y un chip "Otras…" que abre el `<select>` de siempre. Lo habitual nunca exige abrir un desplegable.

### 2.2 Decisiones por defecto, reversibles (las tomó el hilo principal; el usuario puede cambiarlas)
- **D2. Fuente del sistema, 0 KB:** `ui-rounded` (SF Pro Rounded en iPhone y Mac) con `system-ui` de alternativa (Roboto en Android, Segoe UI en Windows). Descartada por ahora una redondeada libre en `woff2` alojada en el bucket (`font-src 'self'` ya lo permite): se decidirá viendo staging en un Android. Revertir = añadir un `@font-face` en la capa `base` y un archivo en `frontend/public/fuentes/`; nada más cambia.
- **D3. Sin "Hoy puedes gastar" en Inicio.** Sigue en Resumen. Es propio de la dirección C y costaría una lectura más de `/v1/informes/proyeccion` en cada carga de Inicio. Revertir = un componente en `PantallaRegistro` y su llamada.

### 2.3 Decisiones de diseño del arquitecto (detalle y alternativas en el ADR 0034)
- **D4. Tokens:** paleta derivada de `--h` con `oklch()`, `light-dark()` y `color-mix()`; contraste calculado por un test **desde el propio `estilos.css`** (sección 3.1).
- **D5. `estilos.css` en cinco capas** `@layer tokens, base, componentes, pantallas, ajustes` (sección 3.3).
- **D6. Hoja "Más" con `<dialog>` modal** (`showModal()`), no con `popover` (sección 4.2).
- **D7. Barra flotante y teclado:** se oculta con CSS mientras un campo de texto tiene el foco, solo en pantallas táctiles (`:has()` + `pointer: coarse`), sin JavaScript (sección 4.3).
- **D8. Chips de categoría calculados en el cliente** con la lista del mes que `PantallaRegistro` **ya carga**, mostrados en el orden del catálogo, calculados una vez por carga (sección 4.4).
- **D9. Gráficos:** ingresos con relleno sólido del acento; gastos con relleno claro (u oscuro) y **trazo** de `--texto-2`. Se distinguen por luminosidad y por "lleno frente a hueco", no solo por el tono (sección 4.6).
- **D10. Distintivo de staging marcado en `index.html`, no en el bundle:** un plugin de Vite añade `data-entorno="staging"` a `<html>` solo con `VITE_ENTORNO=staging`; la app lo lee del DOM al arrancar. Los assets con hash son idénticos en los dos entornos (sección 5).

## 3. Sistema de diseño

### 3.1 Tokens de color
Cada tema fija **tres números**: el tono `--h` y el croma del acento en claro y en oscuro. Todo lo demás se deriva. El modo lo sigue decidiendo el sistema (`color-scheme: light dark` + `light-dark()`), como en la v1.

| Tema | `--h` | `--ca-claro` | `--ca-oscuro` |
|---|---|---|---|
| verde (por defecto) | 160 | 0.10 | 0.12 |
| rosa | 355 | 0.16 | 0.12 |
| azul | 260 | 0.16 | 0.10 |

| Token | Claro | Oscuro | Uso |
|---|---|---|---|
| `--fondo` | `oklch(95.5% 0.03 var(--h))` | `oklch(19% 0.03 var(--h))` | fondo de la página |
| `--superficie` | `oklch(99.5% 0.006 var(--h))` | `oklch(25% 0.035 var(--h))` | tarjetas, barra, hoja, campos |
| `--superficie-2` | `oklch(92% 0.045 var(--h))` | `oklch(31% 0.04 var(--h))` | chips, baldosas, botón secundario, pista del anillo |
| `--texto` | `oklch(25% 0.04 var(--h))` | `oklch(96% 0.015 var(--h))` | texto |
| `--texto-2` | `oklch(44% 0.05 var(--h))` | `oklch(79% 0.035 var(--h))` | texto secundario (sustituye a `--texto-secundario` y a `opacity`) |
| `--acento` | `oklch(50% var(--ca-claro) var(--h))` | `oklch(78% var(--ca-oscuro) var(--h))` | botón principal, chip elegido, ingresos, enlaces, foco |
| `--sobre-acento` | `oklch(99.5% 0.006 var(--h))` | `oklch(20% 0.04 var(--h))` | texto encima del acento (sustituye a `color: var(--fondo)`) |
| `--error` | `oklch(50% 0.17 27)` | `oklch(78% 0.12 27)` | errores (tono fijo, no depende del tema) |
| `--linea` | `color-mix(in oklch, var(--texto) 12%, var(--superficie))` | igual | separadores (decorativo) |
| `--contorno` | `transparent` | `color-mix(in oklch, var(--texto) 14%, transparent)` | borde de las superficies en oscuro (sección 3.4) |
| `--serie-ingresos` | `var(--acento)` | igual | relleno de ingresos |
| `--serie-gastos` | `oklch(80% 0.03 var(--h))` | `oklch(45% 0.03 var(--h))` | relleno de gastos |
| `--serie-gastos-trazo` | `var(--texto-2)` | igual | borde de las barras de gastos |
| `--distintivo-fondo` | `oklch(84% 0.16 85)` | igual | ámbar fijo, ajeno al tema |
| `--distintivo-texto` | `oklch(24% 0.05 60)` | igual | texto del distintivo (unos 10:1) |
| `--velo` | `oklch(0% 0 0 / 0.5)` | igual | fondo del `dialog::backdrop` (sección 4.2). Fijo: no sale de `--texto`, porque en oscuro el velo sería claro. No entra en los pares de contraste |

**Gramática obligatoria de los tokens** (la necesita el test de contraste, que lee `estilos.css` como texto):
- Los parámetros de cada tema, en una regla con este selector exacto: `:root, .muestra-verde { --h: 160; --ca-claro: 0.10; --ca-oscuro: 0.12; }`, `:root[data-tema="rosa"], .muestra-rosa { ... }` y `:root[data-tema="azul"], .muestra-azul { ... }`.
- Cada color base, en una línea: `--nombre: light-dark(oklch(L% C H), oklch(L% C H));`, donde `C` es un número o `var(--ca-claro)` / `var(--ca-oscuro)`, y `H` un número o `var(--h)`. Un color fijo puede ir sin `light-dark()`.
- Las mezclas, solo como `color-mix(in oklch, var(--a) P%, var(--b))` o con `transparent`.
- Los alias, como `var(--otro)`.
- Un color con transparencia (`oklch(L% C H / A)`), solo en `--velo` y `--color-sombra`, que no entran en los pares de contraste.
- Si el test no sabe leer un token de los que comprueba, **falla**: así la gramática no se puede romper sin que se note.

**Reglas de uso** (las vigila el `revisor`; el test comprueba los pares):
- El acento **nunca es texto sobre `--superficie-2`** (verde claro: 4,58:1, demasiado cerca del límite). Un chip elegido lleva el acento de **fondo** y `--sobre-acento` encima.
- `--error` **sí** puede ser texto sobre `--superficie-2` (de 5,08 a 6,39:1 en los 6 casos; par comprobado en A3). Lo usa el aviso de la tarjeta "Hoy puedes gastar" (sección 4.6).
- El color de una serie nunca es color de texto.
- Nada de `opacity` sobre texto para "atenuar": se usa `--texto-2`. Excepción: `button:disabled` (WCAG exime los controles desactivados).
- **Gama sRGB:** el navegador recorta a sRGB cada canal que se sale, así que el contraste se calcula **sobre el color recortado**, que es lo que se pinta. Se admite un recorte de **hasta 0,06 por canal**: con los tres números de la tabla, en rosa claro y azul claro, `--fondo`, `--superficie`, `--superficie-2` (en azul) y `--sobre-acento` se salen en un canal hasta 1,054, y el cambio de color es inapreciable. Se mantienen los tres números por tema (decisión del 15/12/2026) en vez de bajar el croma. Un recorte mayor indicaría que el token ya no es el color que se diseñó, y rompe el test (A6). El verde claro y el azul oscuro siguen con croma de acento 0,10.

### 3.2 Tipografía, espaciado, radios y sombras
- **Letra:** `--letra: ui-rounded, "SF Pro Rounded", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` (D2). Cifras con `font-variant-numeric: tabular-nums`.
- **Escala:** `--t-xs: 0.75rem` (solo rótulos de la barra, con icono al lado), `--t-s: 0.875rem`, `--t-m: 1rem`, `--t-l: 1.25rem`, `--t-xl: 1.6rem` (título), `--t-importe: 3.25rem`. Pesos 400, 700 y 800. **Los campos nunca bajan de 1rem** (con menos, Safari en iPhone hace zoom al enfocar).
- **Espaciado:** `--e1: 0.25rem`, `--e2: 0.5rem`, `--e3: 0.75rem`, `--e4: 1rem`, `--e5: 1.25rem`, `--e6: 1.5rem`, `--e8: 2rem`.
- **Radios:** `--radio: 1.25rem` (tarjetas), `--radio-s: 0.875rem` (baldosas, campos), `--pildora: 999px` (botones, chips).
- **Toque:** `--alto-toque: 2.75rem` (44 px), el mínimo de todo lo que se pulsa.
- **Sombra:** `light-dark()` solo admite colores, así que la sombra se compone con un color que cambia de modo:
  - `--color-sombra: light-dark(oklch(30% 0.08 var(--h) / 0.18), oklch(0% 0 0 / 0.5))`
  - `--sombra: 0 0 0 1px var(--contorno), 0 6px 20px var(--color-sombra)`
- **Rejillas que no ensanchan la página** (corrección del `revisor`, sección 14.3): una pista `1fr` vale `minmax(auto, 1fr)`, y su mínimo `auto` es el ancho propio del contenido. El `.importe-grande` de 3,25 rem (52 px) mide unos 500 px de ancho propio, así que dentro de `form { display: grid }` sin columnas declaradas la columna no bajaba de ahí y la página se salía del móvil. Reglas:
  - `form` lleva en `base` `grid-template-columns: minmax(0, 1fr)`, y también `form details[open]` (en `base`) y `.nuevo-presupuesto` (sección 14.4);
  - **ninguna rejilla de formulario lleva `1fr` o `auto` a secas como única pista**, ni dentro de un `@media`: cada pista flexible es `minmax(0, 1fr)` (o con un mínimo fijo o `min(…, 100%)`). `auto` solo vale junto a una pista `minmax(0, 1fr)` que absorba el resto, como en `.filtros` en pantallas anchas (`auto minmax(0, 1fr) auto minmax(0, 1fr) auto`); en el móvil, `.filtros` lleva `minmax(0, 1fr)`;
  - lo mismo en las rejillas con `<svg>` (`.barras li`, ya corregido en la v1) y en la de la hoja "Más" (sección 4.2).

### 3.3 Estructura de `estilos.css`
Un solo archivo (Vite lo empaqueta en un CSS con hash; `style-src 'self'` lo admite). Primera línea: `@layer tokens, base, componentes, pantallas, ajustes;`. **Nada fuera de una capa** (un estilo sin capa gana a todos y rompería el orden).

| Capa | Contenido |
|---|---|
| `tokens` | `:root { color-scheme: light dark }`, parámetros de los tres temas, los tokens de la sección 3.1 y 3.2 y `@media (prefers-contrast: more)` sobre los tokens |
| `base` | elementos sin clase: `:root` (letra, color y fondo), `*` (`box-sizing`), `body`, `#raiz`, `form` (rejilla de una columna `minmax(0, 1fr)`, sección 3.2), `input`, `select`, `textarea`, `button` (principal: el acento de fondo), `button:disabled`, `:focus-visible`, `fieldset`, `legend`, `form details[open]`, `summary`, `[aria-invalid="true"]`, `dialog` (con `dialog h1`, `dialog:modal` y `dialog::backdrop`), `.error`, `.ayuda` |
| `componentes` | `.tarjeta`, `.marca`, `.cabecera`, `.distintivo`, `main` (hueco de la barra y foco por programa), `.barra` (solo la barra de navegación), `.hoja-mas` y `.hoja-mas-cuerpo`, `.clave-totp`, `.opcion`, `.importe-grande`, `.chips`, `.interruptor`, `.acciones`, `.secundario`, `.enlace`, `.campo-contrasena`, `.avisos`, `.aviso`, `.nota-truncado`, `.movimientos` (con `.inicial`), `.dia`, `.leyenda` y series, `.anillo`, `.muestra` |
| `pantallas` | lo propio de una vista: `.rejilla-plantillas` y `.boton-plantilla`, `.filtros`, `.en-pausa`, `.lista-tickets`, `.presupuestos` (con su `meter`, solo el ancho), las listas planas dentro de `.tarjeta`, `.formulario-limite`, `.nuevo-presupuesto`, `.temas`, `.ejemplo-csv`, y de Resumen `.informe.recargando`, `.cifra-principal`, `.cifra-valor` y `.cifra-valor-menor`, `.cifras`, `.proyeccion`, `.barras` y `.barra-grafico`, `.grafico` y sus piezas, `.tabla-datos` (con su `table`) |
| `ajustes` | **todas** las reglas de `@media (forced-colors: active)` (también las de `.chips` e `.interruptor`), `@media (prefers-reduced-motion: no-preference)` (las únicas animaciones), la barra con el teclado (D7) |

**Lo que `base` no estiliza:** los títulos (`h1` a `h3`) conservan el estilo del navegador, salvo `dialog h1` en `base`, `.cabecera h1`, `.tarjeta h2` y `.hoja-mas h2` en `componentes`; `table` solo tiene estilo dentro de `.tabla-datos` y `meter` solo dentro de `.presupuestos`, los dos en `pantallas`. La tabla de arriba describe el código (corrección del `revisor`, sección 14.3); la versión anterior ponía en `base` títulos, `table` y `meter`, que nunca estuvieron ahí.

`.barra` es solo la barra de navegación. Las barras del gráfico por categoría (`BarrasOrdenadas`) usan `.barra-grafico` (separadas en la tanda 3), para que una regla de la barra flotante nunca toque un `<rect>`.

Sin `!important` (con capas, invierte el orden y confunde).

### 3.4 Oscuro, alto contraste y movimiento
- **Sombra en oscuro:** casi no se ve. La elevación la dan dos cosas: **luminosidad** (fondo 19 % < superficie 25 % < superficie-2 31 %) y un **contorno de 1 px** (`--contorno`, el 14 % del texto) dibujado como primer anillo de `--sombra`, sin cambiar el tamaño de nada. En claro, `--contorno` es transparente.
- **`prefers-contrast: more`** (iOS y macOS, "Aumentar contraste"): `--texto-2: var(--texto)`, `--linea: var(--texto)`, `--contorno: var(--texto)` y `--serie-gastos-trazo: var(--texto)`.
- **`forced-colors: active`** (alto contraste de Windows): el navegador quita las sombras y fuerza los colores. Todas estas reglas van en la capa `ajustes` (sección 3.3), incluidas las de los chips y el interruptor.
  - Toda superficie (`.tarjeta`, `.barra`, `.hoja-mas`, `.movimientos`, `.avisos` con aviso, chips, interruptor) lleva siempre `border: 1px solid transparent`, que en este modo se pinta del color del texto. En `ajustes`, además, `border-color: CanvasText` explícito.
  - **Lo elegido** (chip, interruptor, destino de la barra, "Más" activo y baldosa actual de la hoja): **borde** `border: 3px solid Highlight`, sin `outline`. Grosor y estilo explícitos, porque los botones de la barra y de la hoja heredan `border: 0` de la regla `button` de la capa `base` y un `border-color` a secas no pintaría nada. El relleno horizontal se compensa (`calc(<relleno> - 2px)` en chips e interruptor, que ya tenían 1 px de borde; `calc(<relleno> - 3px)` en la barra y la hoja) para que el texto no se mueva.
  - **El foco** (`:focus-visible` en chips e interruptor, con `label:has(input:focus-visible)`, en los botones de la barra y en las baldosas de la hoja): `outline: 3px solid CanvasText` con `outline-offset: 2px`, hacia fuera. Se declara después de lo elegido, dentro del mismo bloque de `ajustes`.
  - Así, en este modo, elegido y foco no se confunden ni se pisan: son **propiedades distintas** (borde frente a `outline`), con distinto color de sistema y en distinta posición, y un elemento elegido y enfocado a la vez enseña los dos. Antes los dos eran un `outline` de 3 px en el mismo sitio y, con el foco del acento forzado por el navegador, un chip elegido y uno enfocado se veían iguales (primera revisión, sección 14.3); la primera corrección, con dos `outline` de distinto offset, hacía que el foco tapara lo elegido en la baldosa actual de la hoja (segunda revisión, sección 14.4).
  - Gráficos: ingresos (y `.barra-grafico`) `fill: CanvasText`; gastos `fill: Canvas` con `stroke: CanvasText` (lleno frente a hueco); anillo `stroke: CanvasText`.
  - El distintivo y las muestras del tema conservan su color (`forced-color-adjust: none`) y llevan borde `CanvasText`: son información.
- **Movimiento:** transiciones de color y la apertura de la hoja **solo** dentro de `@media (prefers-reduced-motion: no-preference)`.

## 4. Componentes

### 4.1 Barra flotante y cabecera
- **Cabecera** (`App.tsx`): `<header class="cabecera">` con `<h1>finanzas-app</h1>` y, en staging, el distintivo. El `<h1>` no cambia por vista (así no hay dos títulos iguales en Plantillas y su `<h2>`).
- **Barra:** `<nav class="barra" aria-label="Principal">` con 4 botones de icono y texto: **Inicio, Resumen, Tickets y Más**. El destino actual lleva `aria-current="page"`.
  - Iconos SVG en el JSX con `aria-hidden="true"` y atributos de presentación (`stroke`, `fill`), que **no** son estilos en línea.
  - `position: fixed`, centrada en la columna de 40rem, `bottom: max(var(--e4), env(safe-area-inset-bottom))`.
  - `<main>` lleva `padding-block-end` igual al alto de la barra más un margen, y la raíz `scroll-padding-block-end` igual, para que un campo enfocado no quede debajo.
- **Cambio de vista y foco:** `<main tabIndex={-1} aria-label={nombre de la vista}>`. Al cambiar de vista, el foco va a `<main>`, y el lector de pantalla anuncia "Plantillas, principal". Sin router (ADR 0013).
- En pantallas anchas, la misma barra (no hay segundo diseño).

### 4.2 Hoja "Más": `<dialog>` modal (D6)
- **Piezas:** `frontend/src/navegacion/HojaMas.tsx` (el `<dialog>`, con el patrón de `DialogoConfirmacion`: el destino elegido viaja en `returnValue` con `dialog.close(id)`) y `frontend/src/navegacion/Icono.tsx` (los 4 iconos de la barra).
- **Marcado:** botón "Más" con `aria-haspopup="dialog"`, `aria-expanded` y `aria-controls`; `<dialog class="hoja-mas" aria-labelledby=…>` con **un único hijo**, `<div class="hoja-mas-cuerpo">`, y dentro un título visible pequeño, "Más secciones", y una lista de 6 baldosas: **Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir**. La vista actual lleva `aria-current="page"`.
- **Estilo:**
  - el `<dialog>` lleva `padding: 0` y el relleno lo lleva `.hoja-mas-cuerpo`. Así todo lo que se ve de la hoja es el cuerpo, y el único `click` cuyo `target` es el propio `<dialog>` es el del fondo (`::backdrop`). Con el relleno en el `<dialog>`, un toque en el margen interior de la hoja la cerraba por error;
  - la lista es una rejilla `repeat(3, minmax(0, 1fr))` y las baldosas llevan `overflow-wrap: anywhere`: con `repeat(3, 1fr)`, "Presupuestos" en negrita no encogía y la hoja desbordaba a 360 px de ancho (sección 3.2).
- **Comportamiento:**
  - abrir con `showModal()`: vuelve **inerte** todo lo de detrás (también la barra) y lo anuncia como diálogo;
  - **foco al abrir:** justo después de `showModal()`, el componente enfoca la baldosa con `aria-current="page"` si la hay y, si no, la primera (Presupuestos). No se usa el `autoFocus` de React: la hoja está siempre montada y React no escribe el atributo `autofocus` en el DOM (lo aplica con `focus()` solo al montar), así que al reabrirla el navegador no sabía a qué baldosa ir;
  - con la hoja abierta, `Tab` y `Mayús+Tab` no salen de ella (el fondo es inerte);
  - `Escape` lo cierra (nativo); el componente escucha el evento `close` para poner `aria-expanded="false"`;
  - un toque en el fondo (el `click` cuyo `target` es el propio `<dialog>`) lo cierra; uno en el cuerpo, el título o entre baldosas, no;
  - el fondo de detrás (`dialog::backdrop`) se oscurece con `background: var(--velo)`, igual en claro y en oscuro;
  - al cerrar, el navegador devuelve el foco a "Más"; si se ha elegido un destino, después se lleva a `<main>`;
  - si la vista actual está en la hoja, el botón "Más" se ve activo (clase `activo`) y su nombre accesible pasa a "Más (ahora: Plantillas)". No lleva `aria-current`: no es la página.
- **Por qué no `popover`:** un `popover="auto"` no mueve el foco ni vuelve inerte el fondo, así que con `Tab` se sale de la hoja a la página de detrás; su anuncio en los lectores de pantalla varía según el navegador; y jsdom no lo implementa, así que no se podría probar su estado. `<dialog>` ya se usa en la app (`DialogoConfirmacion`) y `src/pruebas/preparacion.ts` ya lo simula en los tests. A cambio, el `<dialog>` modal no tiene "toque fuera para cerrar" nativo en todos los navegadores (`closedby="any"` aún no está en Safari): se hace con el `click` en el fondo.
- Ni `popover` ni `<dialog>` tocan la CSP.

### 4.3 La barra y el teclado de Android (D7)
En Android, según el navegador, la ventana se encoge al abrir el teclado y una barra `fixed` abajo sube y tapa el campo del importe.
- **Elegido:** ocultar la barra mientras un campo de texto tiene el foco, solo en pantallas táctiles, en la capa `ajustes`:
  ```css
  @media (pointer: coarse) {
    body:has(:is(input:not([type="radio"], [type="checkbox"], [type="button"], [type="submit"]), textarea, select):focus) .barra { display: none; }
  }
  ```
  Sin JavaScript, igual en Chrome, Firefox y Safari, y no depende de cómo cada navegador redimensiona la ventana. Al salir del campo, la barra vuelve.
- **Descartado `interactive-widget=resizes-visual`** en el `<meta name="viewport">`: es ya el comportamiento por defecto de Chrome, pero no lo respetan todos los navegadores (Firefox para Android redimensiona el contenido), así que no resuelve el caso que preocupa.
- **Descartado `visualViewport`:** JavaScript que escucha `resize` y mueve la barra; más código, parpadeos al animar el teclado y difícil de probar.
- `:has()` es Baseline desde 12/2023 (Safari 15.4, Chrome 105, Firefox 121). En un navegador sin `:has()`, la barra simplemente no se oculta.

### 4.4 Formulario rápido con chips (D1 y D8)
- **Importe grande** (`.importe-grande`): campo centrado de `--t-importe`, `inputmode="decimal"`. **La etiqueta accesible sigue siendo "Importe (€)"** (los tests la usan y WCAG 2.5.3 pide que el nombre contenga lo visible).
- **Tipo:** interruptor `fieldset.interruptor` con dos radios, "Gasto" e "Ingreso" (mismos nombres que hoy). El aspecto de botón sale de `label:has(input:checked)`.
- **Categoría:** `fieldset.chips` con leyenda "Categoría" y radios con forma de chip.
  - **Cuáles:** las 4 categorías del tipo **con más movimientos en la lista del mes** que `PantallaRegistro` ya carga (`listarMes(mesActual)`, la misma llamada que da el último método usado). **Ninguna llamada nueva.**
  - **En qué orden:** el del catálogo (`CATEGORIAS_GASTO`), no el de frecuencia. Así un chip no salta de sitio cuando cambia el recuento y la memoria del pulgar se conserva.
  - **Cuándo:** una vez por carga de Inicio. No se recalcula tras registrar (nada se mueve bajo el dedo).
  - **Empates:** gana el que va antes en el catálogo.
  - **Primer mes, o principio de cada mes, o un tipo sin movimientos:** se completan hasta 4 con el orden del catálogo, sin repetir. Con la lista vacía salen Alimentación, Restaurantes, Transporte y Ocio, que son también las primeras del catálogo. Se acepta que, el día 1, los chips vuelvan a ser esos cuatro (recordar los del mes anterior exigiría otra lectura o `localStorage`, que solo se permite para el tema).
  - **"Otras…":** un radio más. Al elegirlo aparece, justo debajo, el `<select>` "Otra categoría" con **las categorías del tipo que no están en los chips** (8 de gasto). Si la categoría actual no está en los chips (viene de una plantilla o de un ticket), "Otras…" sale marcado y el `<select>` muestra esa categoría.
  - **Si el tipo tiene 5 categorías o menos** (los ingresos tienen 5), todas son chips y no hay "Otras…".
  - **Por defecto:** el primer chip (Alimentación con la lista vacía, como hoy).
  - Pieza nueva: `frontend/src/dominio/categoriasFrecuentes.ts` (función pura). `PantallaRegistro` pasa el resultado a `FormularioRapido` como `categoriasFrecuentes: { GASTO: Categoria[]; INGRESO: Categoria[] }`.
- **Método:** `fieldset.chips` con la leyenda de siempre ("Método de pago" o "Cómo lo recibes") y los 4 métodos como chips, en el orden del catálogo. Se mantienen las reglas de la v1: el último usado del mes, transferencia en los ingresos y un método elegido a mano se respeta al cambiar de tipo.
- **El resto en `<details>`:** fecha, fijo o variable, etiquetas y nota.
  - El `<summary>` dice lo que hay dentro sin abrirlo: "Hoy · Variable" o "12/12 · Fijo · 2 etiquetas" (en un ingreso no sale fijo o variable).
  - `open` es **estado de React** (`abierto`), no se deriva de la fecha. Empieza en `true` solo si viene de un ticket (la persona debe revisar la fecha leída). Después se pone a `true` cuando lo pide un **evento**:
    - la persona cambia la fecha a una distinta de hoy;
    - llega un error (400 o validación local) en un campo de dentro: fecha, fijo o variable, etiquetas o nota. Un error en el importe, la categoría o el método **no** lo abre (esos campos están fuera).
  - Después la persona puede cerrarlo (el evento `toggle` copia `open` al estado). Volver a poner la fecha de hoy no lo cierra.
- **Registrar:** botón principal **de su ancho**, dentro de `.acciones` (flex con salto de línea), junto a "Cancelar" (`.secundario`) cuando el formulario viene de una plantilla o de un ticket. No se estira a todo el ancho (corrección del plan, sección 14.3; la versión anterior decía "de ancho completo", que el código nunca hizo). Mientras envía, desactivado y con "Registrando…", como hoy. El envío idempotente (`useEnvioIdempotente`) no cambia.

### 4.5 Tarjetas, lista, plantillas y aviso
- **`.tarjeta`:** superficie, `--radio`, `--sombra`, borde transparente. Se aplica como clase a la `<section>` o `<form>` que ya existe; no se añaden envoltorios.
- **Plantillas en Inicio:** la rejilla actual con aspecto de baldosa (`--superficie-2`); el botón y su lógica de doble toque no cambian.
- **Lista del mes agrupada por día:** un `<h3 class="dia">` por día y una `<ul class="movimientos">` por grupo, en el orden de la API dentro de cada día. Cada movimiento: inicial de la categoría en círculo (`.inicial`, `aria-hidden`), categoría, importe con signo (los ingresos con el acento: la lista va sobre `--superficie`), detalle y Borrar, sin la fecha en la fila. El `aria-label` de Borrar sigue llevando la fecha. Los filtros y el diálogo de borrado no cambian.
  - **Títulos de día:** `tituloDelDia(fecha, hoy)` en `frontend/src/fechas.ts`. Formato `dd/mm` con dos cifras: "Hoy, 16/12", "Ayer, 15/12" y luego "05/12". "Ayer" se calcula con **aritmética de calendario** (día − 1 en hora local), no restando 24 h, para que el cambio de hora, el cambio de mes y el de año no lo rompan.
  - `ListaDelMes` recibe la fecha de hoy como prop `hoy: Date` (la pasa `App`), igual que otras pantallas, para que los tests la fijen.
- **Aviso de registro** (`registro/AvisoRegistro.tsx`): se mantiene la región de la v1, `<div role="region" aria-label="Avisos" class="avisos">` con un `<p aria-live="polite">` dentro (no `role="status"`). La región existe siempre, vacía, porque un lector de pantalla solo anuncia cambios en una región `aria-live` que ya estaba en la página. La píldora (superficie, `--pildora`, `--sombra`, borde transparente) se pinta con `.avisos:has(.acciones)`, para que la región vacía no se vea. "Deshacer" es un `.enlace`.
- **Distintivo de staging:** sección 5.

### 4.6 Resumen y gráficos (D9)
- **Tasa de ahorro en un anillo** (`informes/AnilloTasa.tsx`):
  - **Contrato:** `<AnilloTasa puntosBasicos={number | null} />`. La API da la tasa en **puntos básicos** enteros (ADR 0017: 2340 = 23,4 %), y `PantallaResumen` pasa tal cual `tasaAhorroPuntosBasicos`. El texto sale de `formatearTasa`, como en el resto de Resumen.
  - **El SVG es decorativo:** `aria-hidden="true"`, sin `role` ni `aria-label`. El dato ya lo dan en texto la etiqueta "Tasa de ahorro" (`<p class="cifra-etiqueta">` de `PantallaResumen`) y la cifra; con `role="img"` y su `aria-label`, el lector de pantalla decía la tasa dos veces (corrección del `revisor`, sección 14.3). Dos `<circle>`: `.anillo-pista` (`--superficie-2`, siempre) y `.anillo-arco` (`--acento`, `stroke-linecap: round`).
  - El arco lleva los **atributos** `pathLength="100"` y `stroke-dasharray="<porcentaje> 100"` (2340 → `"23.4 100"`), nunca `style`.
  - **La cifra va al lado del anillo, no dentro:** un `<p class="cifra-valor">` hermano del SVG dentro de `.anillo`, con el texto de `formatearTasa` ("23,4 %").
  - Tasa 0 o negativa: **sin `.anillo-arco`** (con `stroke-linecap: round`, un trazo de largo 0 pinta un punto), y la cifra con su signo.
  - Sin ingresos (`null`): sin arco y "Sin ingresos este mes" en texto (sin cifra inventada). Es una frase, no una cifra: el `<p>` lleva además `.cifra-valor-menor`, con un tamaño de letra menor que el de `.cifra-valor` (en `pantallas`, declarada después para que gane), porque a 3 rem no cabe al lado del anillo en el móvil.
  - Por encima de 10000 (100 %) no debería pasar; se recorta a 0..100 por si acaso (15000 → arco lleno, `"100 100"`).
- **Ingresos, gastos, fijos y variables:** el `<dl class="cifras">` de hoy en mini tarjetas.
- **"Hoy puedes gastar"** (`ProyeccionDelMes`): tarjeta con `--superficie-2` y sin sombra (`.tarjeta.proyeccion`). El aviso "⚠ ... has comprometido más de lo que has ingresado" va en `--error` (par `error` sobre `superficie-2`, sección 3.1).
- **Ingresos frente a gastos** (`GraficoIngresosGastos`):
  - ingresos: relleno `--serie-ingresos`, sin trazo;
  - gastos: relleno `--serie-gastos` y trazo de 1,5 px `--serie-gastos-trazo`;
  - la leyenda dibuja las dos muestras igual (relleno y trazo) y dice "Ingresos" y "Gastos" en texto, como hoy; la tabla de datos se queda.
  - Así se distinguen: por **luminosidad** (los gastos son mucho más claros en claro y mucho más oscuros en oscuro), por **lleno frente a hueco** y por la **leyenda en texto**. En escala de grises y en alto contraste sigue funcionando.
- **Tasa por mes** (`GraficoTasa`) y **barras por categoría** (`BarrasOrdenadas`, `<rect class="barra-grafico">`): una sola serie, el acento.
- Se retira la paleta azul y naranja de la v1 (y su comentario).

### 4.7 Las 6 vistas sin maquetar (Presupuestos, Plantillas, Recurrentes, Tickets, Importar y Mi cuenta)
Heredan el estilo sobre todo desde la capa `base`, con cambios mínimos de marcado:
1. **Cada bloque lógico** (`<section>` o `<form>` que ya existen) recibe la clase `tarjeta`. No se añaden `<div>`.
2. **Botones:** el principal, sin clase (píldora del acento); el secundario y el destructivo, `.secundario` (superficie-2, con su texto); los de bajo peso, `.enlace`. Los nombres accesibles no cambian.
3. **Formularios:** se quedan con sus `<select>` y radios nativos (no son el registro rápido). La capa `base` les da superficie, `--radio-s`, 44 px y letra de 1rem.
4. **Listas** (`.presupuestos`, `.lista-tickets` y la de recurrentes): el aspecto de `.movimientos` (una tarjeta con separadores `--linea`).
5. **Texto secundario:** `.ayuda` con `color: var(--texto-2)`, sin `opacity`.
6. **Recurrente en pausa:** hoy se atenúa con `opacity: 0.7`, lo que baja el contraste del texto. Pasa a `--texto-2` y una marca en texto "En pausa" junto al nombre (si la fila no lo dice ya).
7. **`<meter>`:** solo el ancho, como hoy (sus colores los pone el navegador).
8. **Muestras del tema** (Mi cuenta): sección 6.
9. **Prohibido `style=`** en el JSX: un estilo en línea se salta los tokens, el tema, el modo oscuro, `forced-colors` y el test de contraste, que solo lee `estilos.css`. No es por la CSP: React aplica `style={{}}` por CSSOM (`element.style`), y `style-src 'self'` lo permite. Ver la regla de ESLint del paso 0.

## 5. Distintivo de staging (D10)

### 5.1 El problema
`VITE_ENTORNO` llega al build. Si el código de la app leyera `import.meta.env.VITE_ENTORNO`, Vite incrustaría el valor en el JavaScript y **el asset de staging sería distinto del de producción**. Se perdería la garantía de la mejora 02 (se publica en producción exactamente lo que se probó en staging, `index-TmK6WfrG.js` en los dos).

### 5.2 La solución
1. **Build:** el plugin de Vite `finanzas-entorno` (`frontend/src/pluginEntorno.ts`, función `pluginEntorno()`) usa las funciones puras de `frontend/src/entorno.ts`:
   - en `configResolved` lee `VITE_ENTORNO` de **`config.env`** (la configuración resuelta, que incluye las `VITE_*` del proceso) y la traduce con `entornoDesdeVariable`. No usa `process.env`: la web no tiene `@types/node`, y así el valor tampoco pasa por el entorno del bundle;
   - en `transformIndexHtml` llama a `marcarEntornoEnHtml(html, entorno)`:
     - con `VITE_ENTORNO=staging`, añade `data-entorno="staging"` a la etiqueta `<html>` (una sola vez);
     - sin la variable, vacía o `produccion`: devuelve el HTML **sin tocar un byte**;
     - con cualquier otro valor (`Staging`, `dev`, `staging `...): `entornoDesdeVariable` lanza y **el build falla** con un mensaje que nombra la variable.
   - El hilo principal lo registró en `frontend/vite.config.ts` (`plugins: [react(), pluginEntorno()]`).
   
   Así solo cambia `index.html` (que ya se sube aparte, con `no-cache`); el JS y el CSS con hash son idénticos. `entorno.ts` es puro y no toca el DOM al importarse, porque lo carga también el plugin desde Node.
2. **Arranque:** `main.tsx`, junto a `aplicarTema`, lee `entornoDelDocumento(document.documentElement)`: `"staging"` solo si el atributo vale exactamente `staging`; cualquier otra cosa, producción. Si es staging, pone el título "[staging] finanzas-app" y pasa `entorno="staging"` a `<App>`.
3. **Pintado:** `App` muestra en la cabecera `<p class="distintivo" role="note">Staging · datos reales</p>` solo con `entorno="staging"` (el texto recuerda el ADR 0033: staging usa los datos de producción). Ámbar fijo, ajeno al tema.
4. **Dónde se fija la variable:**
   - `cd-staging.yml`, job `construir`, paso `npm run build`: `VITE_ENTORNO: staging` como **literal** en su `env:` (no hace falta ninguna variable nueva en GitHub).
   - `cd-produccion.yml` y `ci.yml`: no la nombran. Si falta, es producción.
   - `scripts/deploy-frontend.sh`, cuando construye en local: la fija él según el destino (`export VITE_ENTORNO=staging` si `WEB_BUCKET` encaja con `^finanzas-web-staging-`; si no, `unset VITE_ENTORNO`), para que una variable olvidada en la terminal no marque producción.
   - **Guarda nueva** en `deploy-frontend.sh`: si el destino **no es staging** (modo local sin `WEB_BUCKET`, que es producción, o cualquier `WEB_BUCKET` que no encaje con `^finanzas-web-staging-`, no solo el de producción; es lo seguro) y el `index.html` que va a subir lleva la marca de staging, sale con código 2 **antes de subir nada** (con `WEB_DIST`, antes de cualquier llamada a AWS; si construye, tras el build y antes de subir).
     - **La marca se detecta escrita de cualquier forma válida en HTML:** `data-entorno="staging"`, `data-entorno='staging'` o `data-entorno=staging` sin comillas (también con espacios junto al `=` o seguida de un salto de línea o de `>`). Hoy el plugin la escribe con comillas dobles, pero un minificador de HTML puede quitarlas, y la guarda no debe depender de cómo se formatea el `index.html`. Otro valor (`data-entorno=produccion`) no la dispara (corrección del `revisor`, sección 14.3; antes solo buscaba el texto literal con comillas dobles).
     - **No distingue mayúsculas** (`grep -i`, como los nombres de atributo HTML): `DATA-ENTORNO="STAGING"` también la dispara, que es lo seguro.
     - **Ve la marca pegada al atributo anterior**, tras sus comillas (`lang="es"data-entorno=staging`), porque un minificador puede quitar también los espacios.
     - **Falla cerrada:** si no puede leer el `index.html` (no existe, no tiene permiso o `grep` acaba con error), sale con error y no sube nada, porque no puede saber si lleva la marca (sección 14.4).
   - Los nombres de variables del script siguen fijos desde `v1.0.0` (solo se añade comportamiento). Volver atrás ejecuta el script de la etiqueta antigua, que no conoce el distintivo: correcto, porque la v1 no lo tiene.
5. **Prohibido** `import.meta.env.VITE_ENTORNO` en `src/` (lo vigila un test).
6. En desarrollo: `VITE_ENTORNO=staging npm run dev` enseña el distintivo.

## 6. Selector de tema (Mi cuenta y `src/tema/tema.ts`)
- **`tema.ts`:** la lógica no cambia. Misma clave `finanzas-app.tema`, mismos valores `verde`, `rosa` y `azul`, mismo `data-tema` en `<html>`, aplicado en `main.tsx` antes de pintar (sin script en línea, por la CSP). **Mantener clave y valores es lo que permite volver a `v1.0.0`** sin perder la preferencia. Solo cambia el comentario: ahora el tema mueve `--h` y con él toda la paleta.
- **Muestras:** hoy llevan sus colores escritos a mano (`.muestra-verde { background: light-dark(#0b6e4f, …) }`) y se separarían de los tokens. En la v2, `.muestra-verde`, `.muestra-rosa` y `.muestra-azul` comparten regla con los parámetros de su tema (sección 3.1), y `.muestra` **vuelve a declarar** `--acento` con la misma expresión: un custom property se resuelve en el elemento que lo declara, así que la muestra calcula el acento con su propio `--h`. Una sola fuente de verdad.
- **`SelectorTema.tsx`:** sin cambios de marcado; la ayuda pasa a "Tiñe toda la app. Se guarda en este dispositivo." Sus tests siguen valiendo.
- Sin selector de modo claro u oscuro (fuera de alcance: sigue al sistema).

## 7. Archivos afectados

| Archivo | Quién | Qué |
|---|---|---|
| `frontend/src/estilos.css` | implementador | reescrito en capas (secciones 3 y 4) |
| `frontend/src/App.tsx` | implementador | cabecera, barra, hoja "Más", foco en `<main>`, prop `entorno` |
| `frontend/src/main.tsx` | implementador | leer el entorno del documento, título y prop |
| `frontend/src/entorno.ts` (nuevo) | implementador | `entornoDesdeVariable`, `marcarEntornoEnHtml`, `entornoDelDocumento`, `tituloDe` (puro, sin DOM al importarse) |
| `frontend/src/pluginEntorno.ts` (nuevo) | implementador | el plugin `finanzas-entorno` de la sección 5.2 (`configResolved` con `config.env` y `transformIndexHtml`) |
| `frontend/src/navegacion/HojaMas.tsx` (nuevo) | implementador | el `<dialog>` de la sección 4.2 (con `.hoja-mas-cuerpo` y el foco al abrir, sección 14.3) |
| `frontend/src/navegacion/Icono.tsx` (nuevo) | implementador | los 4 iconos SVG de la barra |
| `frontend/src/dominio/categoriasFrecuentes.ts` (nuevo) | implementador | sección 4.4 |
| `frontend/src/registro/FormularioRapido.tsx` y `PantallaRegistro.tsx` | implementador | chips, "Otras…", `<details>`, importe grande |
| `frontend/src/registro/AvisoRegistro.tsx` | implementador | aviso en píldora (`.avisos`, sección 4.5); la región y el `aria-live` no cambian |
| `frontend/src/lista/ListaDelMes.tsx` y `frontend/src/fechas.ts` | implementador | agrupada por día, prop `hoy` y `tituloDelDia` (sección 4.5) |
| `frontend/src/informes/AnilloTasa.tsx` (nuevo), `PantallaResumen.tsx`, `GraficoIngresosGastos.tsx`, `ProyeccionDelMes.tsx`, `BarrasOrdenadas.tsx` | implementador | sección 4.6 (`BarrasOrdenadas`: clase `.barra-grafico`) |
| Las 6 vistas, `SelectorTema.tsx` y el comentario de `tema.ts` | implementador | clases de la sección 4.7 y texto de ayuda (sección 6) |
| `frontend/vite.config.ts` | **hilo principal** | `test.css.include: [/estilos\.css/]` para que los tests lean el CSS con `?raw` (hecho en la tanda 1, sección 8.2); registrar el plugin `finanzas-entorno` de `src/pluginEntorno.ts` (hecho en la tanda 7) |
| `frontend/eslint.config.js` | **hilo principal** | prohibir el atributo JSX `style` (`no-restricted-syntax` con `JSXAttribute[name.name='style']`) para que todo el aspecto salga de los tokens (no por la CSP, sección 4.7). Hecho en el paso 0 |
| `.github/workflows/cd-staging.yml` | implementador | `VITE_ENTORNO: staging` en el `env:` del build |
| `scripts/deploy-frontend.sh` | implementador | `VITE_ENTORNO` según el destino y la guarda que no sube un `index.html` de staging a ningún destino que no sea staging (marca con o sin comillas, secciones 5.2, 14.3 y 14.4) |
| tests (sección 8) | tester | además de los `*.test.ts(x)` de cada pieza (entre ellos `src/tarjetas.test.tsx`, `src/viteConfig.test.ts` y `src/estilosAjustes.test.ts`, y los de la sección 14.3, `src/estilosCorrecciones.test.ts` y `navegacion/HojaMas.test.tsx`), las ayudas de `src/pruebas/`: `color.ts` (cálculo de color), `tokens.ts`, `cssTexto.ts`, `estructuraCss.ts`, `cssDelPlan.ts`, `cssFormulario.ts` y `cssLista.ts` (lectura del CSS), y la simulación de `<dialog>` ampliada en `preparacion.ts` (con `preparacion.test.ts`); en el backend, `test_ci_workflows.py` y `test_ci_deploy_frontend.py` |
| `docs/uso.md`, `docs/producto.md`, `docs/estado.md`, `CHANGELOG.md` | documentador | distintivo, temas y navegación nueva |

**Sin dependencias nuevas** de npm.

## 8. Tests

### 8.1 Qué tests hay que reescribir y cuáles siguen valiendo
**Se reescriben (por el `tester`, en la tanda que toca):**
- `registro/PantallaRegistro.test.tsx`: los casos que usan `getByLabelText("Categoría")`, `"Método de pago"` y `"Cómo lo recibes"` como `<select>` (líneas 207, 253 a 280 hoy) pasan a radios: `getByRole("radio", { name: "Bizum" })` y `toBeChecked()`, dentro de `getByRole("group", { name: "Método de pago" })`.
- `App.test.tsx`: la navegación (líneas 64 a 74 hoy). Plantillas, Mi cuenta y Salir están ahora dentro de "Más".
- `lista/ListaDelMes.test.tsx`: los casos que lean la fecha dentro de cada fila (ahora va en el título del grupo). El filtro "Método de pago" sigue siendo un `<select>`: esa línea vale.

**Siguen valiendo sin cambios** (si alguno falla, es una regresión, no un test viejo): `useEnvioIdempotente`, `api/*`, `dominio/*`, `fechas`, `configuracion`, `informes/formato`, `tema.test.ts`, `SelectorTema.test.tsx`, `PantallaCuenta`, `PantallaEntrada`, `PantallaRegistro` (de autenticación), `RecuperarContrasena`, `PantallaPlantillas`, `PantallaPresupuestos`, `PantallaRecurrentes`, `PantallaTickets`, `PantallaImportar`, `PantallaResumen` (salvo lo que toque al anillo, que se añade) y `comprimirFoto`. En el formulario rápido siguen valiendo todos los casos de envío, doble toque, 409, 422, errores por campo y "Importe (€)".

### 8.2 Tests nuevos

**Cómo leen el CSS los tests.** Vitest no procesa los CSS por defecto y los sustituye por `""`, también con `?raw`. Por eso `frontend/vite.config.ts` lleva `test: { css: { include: [/estilos\.css/] } }` (lo añadió el hilo principal en la tanda 1), y los tests A y B importan el archivo con `?raw`. Solo `main.tsx` importa `estilos.css` y ningún test importa `main.tsx`, así que el resto de tests no cambia.

**A. Contraste desde los tokens** (`frontend/src/tema/contraste.test.ts`, con `import css from "../estilos.css?raw"` y `src/pruebas/color.ts`)
1. `color.ts` convierte OKLCH → OKLab → sRGB lineal → luminancia WCAG, recorta cada canal sRGB a 0..1 (lo que pinta el navegador) y mezcla `color-mix(in oklch, …)` (interpolando L, C y el tono por el camino corto). Sus propios casos: blanco 1,0; negro 0,0; `oklch(62.8% 0.2577 29.23)` ≈ `#ff0000`; ratio negro/blanco 21:1; un color fuera de gama se recorta canal a canal.
2. Lee los parámetros de los tres temas y los tokens con la gramática de la sección 3.1. Un token de la lista que no sepa leer, **falla**.
3. Para cada uno de los **6 casos** (verde, rosa y azul × claro y oscuro), texto **≥ 4,5:1**, calculado (aquí y en A4, A5 y A7) **sobre los colores recortados a sRGB**:
   `texto` sobre `fondo`, `superficie` y `superficie-2`; `texto-2` sobre `fondo`, `superficie` y `superficie-2`; `acento` sobre `fondo` y `superficie`; `sobre-acento` sobre `acento`; `error` sobre `fondo`, `superficie` y `superficie-2` (este último, de 5,08 a 6,39:1; lo usa el aviso de la proyección, añadido en la tanda 8); `distintivo-texto` sobre `distintivo-fondo`.
4. Elementos no textuales **≥ 3:1** (WCAG 1.4.11): `acento` (foco, chip elegido, botón) sobre `fondo` y `superficie`; `serie-ingresos` sobre `superficie`; `serie-gastos-trazo` sobre `superficie`.
5. Las dos series se distinguen sin el tono: diferencia de luminosidad OKLCH de `serie-ingresos` y `serie-gastos` **≥ 25 puntos** y ratio entre ellas **≥ 2,5:1**, en los 6 casos.
6. Gama sRGB: cada color base, en los 6 casos, tiene cada canal sRGB entre **−0,06 y 1,06** antes de recortar (recorte de hasta 0,06 por canal, sección 3.1). Límites: 1,054 (el peor de la tabla hoy) pasa; 1,061 o −0,061 falla. `--velo` y `--color-sombra` no se comprueban.
7. El par prohibido `acento` sobre `superficie-2` se calcula y se **imprime** en el nombre del test, sin exigir 4,5 (documenta la regla de la sección 3.1; en verde claro da 4,58:1).
8. Con `prefers-contrast: more`, `texto-2` es igual a `texto` (se lee el bloque `@media`).

**B. Estructura del CSS** (`frontend/src/estilos.test.ts`, con `?raw`)
1. La primera regla es `@layer tokens, base, componentes, pantallas, ajustes;`.
2. Fuera de los bloques `@layer` no hay ninguna regla (solo comentarios).
3. Ningún `!important`.
4. No queda ningún color hexadecimal ni `rgb(` fuera de `tokens` (los colores salen de los tokens; el `dialog::backdrop` usa `var(--velo)`). Excepciones: `transparent` y las palabras clave del sistema (`CanvasText`, `Canvas`, `Highlight`, `GrayText`).
5. Toda `transition` y `animation` está dentro de `@media (prefers-reduced-motion: no-preference)`.
6. Existe la regla de la barra con el teclado: `@media (pointer: coarse)` con `:has(` y `.barra`.
7. Ningún `.tsx` de `src/` contiene `style={` (con `import.meta.glob("../**/*.tsx", { query: "?raw" })`). Refuerza la regla de ESLint (sección 4.7: es por los tokens, no por la CSP).
8. Toda regla dentro de `@media (forced-colors: active)` está en la capa `ajustes`. `.chips`, `.interruptor` e `.importe-grande` tienen su aspecto en `componentes` y, fuera de ella, solo pueden aparecer en ese bloque de `ajustes` (el test de la tanda 4 que las exigía solo en `componentes` se relaja en la tanda 8).

**C. Navegación accesible** (`App.test.tsx`)
1. `nav` "Principal" con exactamente 4 botones, en orden: Inicio, Resumen, Tickets y Más. Al entrar, Inicio con `aria-current="page"`.
2. "Más" con `aria-haspopup="dialog"` y `aria-expanded="false"`. Al pulsarlo: `dialog` "Más secciones" abierto, `aria-expanded="true"` y 6 botones en orden: Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir.
3. Elegir Plantillas: el diálogo se cierra, se ve el título "Plantillas", el foco está en `main` con nombre "Plantillas", ningún botón de la barra tiene `aria-current`, "Más" tiene la clase `activo` y el nombre "Más (ahora: Plantillas)". Al reabrir, Plantillas tiene `aria-current="page"`.
4. Cerrar con el evento `close` (lo que hace `Escape`): `aria-expanded="false"` y la vista no cambia.
5. Un `click` cuyo destino es el propio `<dialog>` lo cierra; uno en un botón de dentro, no sin navegar. En `navegacion/HojaMas.test.tsx`: el `<dialog>` tiene un único hijo, `.hoja-mas-cuerpo`, que contiene el título y la lista; un toque en el cuerpo, en el título o en la lista no la cierra (sección 14.3).
6. Salir desde la hoja: vuelve "Entrar".
7. Parametrizado: las 8 vistas se alcanzan, y su contenido aparece (por el título de cada pantalla).
8. Volver a Inicio desde la barra: `aria-current` pasa a Inicio y "Más" pierde `activo`.
9. **Foco al abrir** (sección 14.3): desde Inicio, el foco va a Presupuestos (la primera); con una vista de la hoja abierta (Plantillas, Recurrentes...), a su baldosa, también al **reabrir** la hoja sin desmontarla.

**D. Chips** (`dominio/categoriasFrecuentes.test.ts` y `PantallaRegistro.test.tsx`)
1. Función pura:
   - lista vacía, GASTO → `ALIMENTACION, RESTAURANTES, TRANSPORTE, OCIO`;
   - las 4 más usadas salen **en el orden del catálogo** (p. ej., 5 de SALUD, 3 de VIVIENDA, 2 de OCIO y 1 de ROPA → `OCIO, VIVIENDA, SALUD, ROPA`: en `CATEGORIAS_GASTO` OCIO va 4.ª, VIVIENDA 5.ª, SALUD 7.ª y ROPA 8.ª);
   - empate: gana la que va antes en el catálogo;
   - solo 2 usadas → esas 2 más las primeras del catálogo que falten, sin repetir, en el orden del catálogo;
   - los ingresos no cuentan para GASTO, ni al revés;
   - una categoría desconocida se ignora;
   - INGRESO → las 5 de ingreso.
2. Formulario:
   - GASTO con la lista vacía: 4 radios de categoría más "Otras…", y Alimentación marcada;
   - con una lista del mes de la API falsa: los chips calculados;
   - "Otras…": aparece el `<select>` "Otra categoría" con las 8 restantes; elegir Salud y registrar envía `SALUD`;
   - sin "Otras…" marcado, no hay `<select>` de categoría;
   - cambiar a Ingreso: 5 radios, sin "Otras…", Nómina marcada y Transferencia en "Cómo lo recibes";
   - plantilla sin importe con categoría SALUD (no está en los chips): "Otras…" marcado y el `<select>` en Salud;
   - método: 4 radios; el último usado del mes, marcado; uno elegido a mano se mantiene al cambiar de tipo (los casos de hoy, reescritos);
   - `<details>`: cerrado por defecto con el resumen "Hoy · Variable"; abierto si viene de un ticket; se abre al recibir un error en un campo de dentro (fecha, etiquetas...), y **no** con un error en el importe; se abre al cambiar la fecha a otra que no es hoy; la persona puede cerrarlo después;
   - los chips no cambian tras registrar un movimiento de otra categoría (calculados una vez por carga);
   - **sin llamadas extra:** la API falsa registra las peticiones, y al cargar Inicio hay las mismas que en la v1 (plantillas y lista del mes en `PantallaRegistro`, y la lista de `ListaDelMes`).

**E. Distintivo de staging**
1. `src/entorno.test.ts`:
   - `entornoDesdeVariable`: `undefined`, `""` y `"produccion"` → producción; `"staging"` → staging; `"Staging"`, `" staging"`, `"staging "`, `"dev"` → lanza error;
   - `marcarEntornoEnHtml`: producción devuelve el mismo texto (`===`); staging añade `data-entorno="staging"` una sola vez a `<html lang="es">`; un HTML sin `<html` lanza; uno ya marcado no se duplica;
   - `entornoDelDocumento`: `"staging"` → staging; sin atributo, `""`, `"STAGING"` y `"produccion"` → producción;
   - `tituloDe`: staging → "[staging] finanzas-app"; producción → "finanzas-app".
2. `App.test.tsx`: con `entorno="staging"`, se ve "Staging · datos reales" (`role="note"`); sin la prop, no existe en el DOM.
3. Ningún archivo de `src/` contiene `import.meta.env.VITE_ENTORNO` (con `import.meta.glob`).
4. `src/viteConfig.test.ts` (aparte de `entorno.test.ts`, para que el implementador no dependa de él): `vite.config.ts` tiene exactamente un plugin llamado `finanzas-entorno` con `transformIndexHtml`; y, con `build()` en memoria y la configuración real, con `VITE_ENTORNO=staging` el `<html>` lleva el atributo una sola vez, sin la variable, vacía o `produccion` el HTML es el de staging sin el atributo, los assets con hash son idénticos en nombre y contenido, y `Staging`, `dev` y `staging ` hacen fallar el build con un mensaje que nombra la variable. Las mismas comprobaciones pasan con un plugin de referencia (autoprueba). **Estuvo en rojo hasta que el hilo principal registró el plugin (tanda 7).**
5. `backend/tests/contratos/test_ci_workflows.py`:
   - en `cd-staging.yml`, el paso `npm run build` del job `construir` tiene `VITE_ENTORNO: staging` (literal, no `vars.`);
   - `cd-produccion.yml` y `ci.yml` no contienen `VITE_ENTORNO`.
6. `backend/tests/contratos/test_ci_deploy_frontend.py` (con el `aws` y el `npm` falsos de hoy):
   - `WEB_DIST` con `data-entorno="staging"` en `index.html` y `WEB_BUCKET=finanzas-web-79d2d087`: código 2 y **ninguna** llamada a `aws`;
   - el mismo `WEB_DIST` hacia `finanzas-web-staging-1a2b3c4d`: se sube;
   - modo local con `VITE_ENTORNO=staging` en el entorno: el `npm` falso **no** la recibe;
   - `WEB_BUCKET` de staging sin `WEB_DIST`: el `npm` falso recibe `VITE_ENTORNO=staging`;
   - (sección 14.3) la guarda, con `WEB_DIST` y tras construir, ve también la marca con comillas simples, sin comillas, sin comillas al final de la etiqueta y seguida de un salto de línea; `data-entorno=produccion` no la dispara.

**F. Gráficos y anillo** (`informes/*.test.tsx`)
1. `GraficoIngresosGastos`: las barras de gastos llevan la clase `serie-gastos` y las de ingresos `serie-ingresos`; la leyenda tiene los textos "Ingresos" y "Gastos" y sus muestras usan las mismas clases que las barras.
2. El CSS (test B) da a `.serie-gastos` un `stroke` y a `.serie-ingresos` ninguno; y en `forced-colors`, `.serie-gastos` con `fill: Canvas` y `stroke: CanvasText`.
3. `AnilloTasa` (`informes/AnilloTasa.test.tsx`, prop `puntosBasicos`, sección 4.6):
   - en todos los casos, el SVG lleva `aria-hidden="true"` y no tiene `role` ni `aria-label` (sección 14.3); el dato solo se dice una vez, en texto;
   - 2340 → la cifra "23,4 %" en texto fuera del SVG y el arco con `pathLength="100"` y `stroke-dasharray="23.4 100"` (atributo, sin `style`); también 5750, 1000, 150 (1,5 %, no 150 %) y 10000;
   - 0 y negativa (−2500) → sin `.anillo-arco` (ni siquiera un punto) y la cifra con signo;
   - `null` → "Sin ingresos este mes" con la clase `cifra-valor-menor`, sin arco y sin cifra inventada; una cifra (también 0 % y negativa) **no** lleva `cifra-valor-menor`;
   - 15000 (y 1000000) → arco lleno, `"100 100"` (recortado);
   - 1 punto básico → sigue habiendo arco (0,01).

**G. Lista agrupada** (`ListaDelMes.test.tsx`): 3 movimientos en 2 días dan 2 títulos `h3` y 2 listas; "Hoy, dd/mm" y "Ayer, dd/mm" según la prop `hoy`; el resto, `dd/mm` con dos cifras ("05/12"); "Ayer" correcto al cruzar el cambio de mes (también hacia un febrero de 28 días) y tras el cambio de hora de marzo; orden de la API dentro de cada día; sin fecha en la fila; el `aria-label` de Borrar sigue con la fecha. La batería pasa con `TZ` `Europe/Madrid`, `UTC` y `America/New_York`.

**H. Correcciones de la primera revisión** (`frontend/src/estilosCorrecciones.test.ts`, con `?raw`; sección 14.3)
1. El `form` de `base` declara `grid-template-columns: minmax(0, 1fr)`, y ninguna rejilla de formulario (tampoco `.filtros`, también dentro de `@media`) tiene una pista `1fr` o `auto` a secas que pueda ensanchar la página. Mutación: un `1fr` añadido salta.
2. `.hoja-mas ul`: 3 columnas con `minmax(0, …)`; las baldosas (`.hoja-mas button` o su `li`) con `overflow-wrap: anywhere` (o `break-word`).
3. `.hoja-mas` con `padding: 0` y `.hoja-mas-cuerpo` con un relleno distinto de 0.
4. En `forced-colors`: lo elegido (chips, interruptor, barra y baldosa actual de la hoja) con un **borde** `Highlight` de 2 px o más, con grosor y estilo declarados, y **sin** `outline`; los focos de esos mismos elementos con `outline` `CanvasText`. Vale en cualquier orden, porque son propiedades distintas. Mutaciones: lo elegido vuelve a `outline: 3px solid Highlight`, el borde pasa a `CanvasText`, a 1 px o a `none`, o el foco pasa a `Highlight`, y el test falla (sección 14.4; antes exigía dos `outline` con offset distinto).
5. `.cifra-valor-menor` declara un `font-size` menor que el de `.cifra-valor`, teniendo en cuenta la capa y el orden.

### 8.3 Orden de trabajo de tester e implementador
El hook `exigir-verde` no deja al implementador terminar con tests en rojo. Por eso **tester e implementador se alternan por tandas** (sección 9): el tester escribe los tests de la tanda N, el implementador los pone en verde, y se pasa a la N+1. Los de las tandas siguientes no se escriben antes.

## 9. Pasos de implementación
0. **Hilo principal:** regla de ESLint contra el atributo `style` en JSX (comprobar que hoy no salta en ningún archivo) y `test.css.include` en `vite.config.ts` (sección 8.2). Hechos los dos.
1. **Tokens y capas** (hecha, 15/12/2026; sin tocar el marcado). `estilos.css` reorganizado en las 5 capas con los tokens de la sección 3; los selectores de hoy se conservan y pasan a los tokens nuevos (`--suave` → `--superficie-2`, `--texto-secundario` → `--texto-2`, `color: var(--fondo)` → `--sobre-acento`). Tests A y B (salvo B6). La web ya se tiñe con el tema, con la disposición de la v1.
2. **Base, tarjetas y las 6 vistas** (hecha, 15/12/2026; sección 4.7): clases `tarjeta`, `.ayuda` sin `opacity`, recurrente en pausa, listas. Tests: los de hoy siguen en verde, uno para la marca "En pausa" y `src/tarjetas.test.tsx`.
3. **Navegación** (hecha, 15/12/2026): barra, `navegacion/HojaMas.tsx`, `navegacion/Icono.tsx`, foco en `<main>` y cabecera; las barras del gráfico pasan a `.barra-grafico` (`.barra` queda para la navegación) y las listas dentro de una `.tarjeta` van planas. Test C, B6 (teclado), `BarrasOrdenadas.test.tsx` y la simulación de `<dialog>` ampliada en `pruebas/preparacion.ts`.
4. **Formulario con chips** (hecha, 16/12/2026): `dominio/categoriasFrecuentes.ts`, chips, "Otras…", interruptor, `<details>` con `open` como estado (sección 4.4) e importe grande. Test D y los reescritos de `PantallaRegistro`.
5. **Inicio** (hecha, 16/12/2026): baldosas de plantillas, aviso en píldora (`.avisos:has(.acciones)`, sin cambiar la región) y lista agrupada por día (`tituloDelDia` en `fechas.ts`, prop `hoy` en `ListaDelMes`). Test G y los reescritos de `ListaDelMes`.
6. **Resumen y Mi cuenta** (hecha, 16/12/2026): `informes/AnilloTasa.tsx` (prop `puntosBasicos`), cifras, proyección, gráficos con relleno y trazo, muestras derivadas. Test F.
7. **Distintivo** (hecha, 16/12/2026): `src/entorno.ts`, `src/pluginEntorno.ts`, `main.tsx`, prop de `App`, `cd-staging.yml` y `deploy-frontend.sh`. Tests E1 a E3, E5 y E6. Después, el **hilo principal** registró el plugin en `vite.config.ts` y E4 (`src/viteConfig.test.ts`) pasó a verde.
8. **Ajustes finales** (hecha, 16/12/2026): todas las reglas de `forced-colors` en `ajustes` (también las de `.chips` e `.interruptor`, que la tanda 4 dejó en `componentes`; se relaja su test, B8); el par `error` sobre `superficie-2` en A3 y el aviso de la proyección de vuelta a `--error`; `prefers-contrast`, movimiento; repaso de 44 px y del foco en todas las vistas. `make lint test contratos` en verde.

Cada tanda termina con `make lint-frontend test-frontend` en verde (y `make contratos` en la 7). Commits agrupados al final (los hace el usuario).

## 10. AWS, CSP y cabeceras
- **Ningún recurso nuevo ni cambiado.** Ni buckets, ni distribuciones, ni roles, ni CORS.
- **La CSP no cambia** (`infra/cloudfront/cabeceras-seguridad.json`):
  - `@layer`, `:has()`, `oklch()`, `color-mix()`, `light-dark()`, `<dialog>` y `popover` son CSS y HTML; la CSP no los regula;
  - los iconos y el anillo son SVG en el JSX con atributos de presentación (`stroke`, `stroke-dasharray`, `pathLength`), que no son estilos en línea;
  - el atributo `data-entorno` de `index.html` no es un script ni un estilo;
  - la CSP bloquearía un atributo `style` escrito en el HTML o puesto con `setAttribute('style')`, pero **no** el `style={{}}` de React, que se aplica por CSSOM (`element.style`) y `style-src 'self'` permite. Aun así se prohíbe con ESLint y con un test, por los tokens (sección 4.7), no por la CSP;
  - sin fuente propia (D2), `font-src 'self'` ni se usa; si se añadiera, valdría tal cual.
- **Trusted Types:** sin cambios (no hay `innerHTML`).
- **Sin variables nuevas en GitHub:** `VITE_ENTORNO` es un literal del workflow.

## 11. Prueba de extremo a extremo

**Parte A, antes de fusionar** (despliegue local a staging, con `finanzas-admin`):
1. `WEB_BUCKET=<staging> WEB_DISTRIBUCION=<staging> scripts/deploy-frontend.sh` (el script fija `VITE_ENTORNO=staging`). `curl` del `index.html` de staging: tiene `data-entorno="staging"`. Cabeceras iguales a las de producción.
2. **En el móvil** (iPhone y, si se puede, un Android) y **en el ordenador**, con la cuenta del propietario y solo lecturas (lo que se cree para probar, se borra; ADR 0033):
   - distintivo "Staging · datos reales" visible y título "[staging] finanzas-app";
   - los tres temas (verde, rosa, azul), cada uno en claro y en oscuro: Inicio, Resumen y las 6 vistas;
   - alto contraste: "Aumentar contraste" en iOS o macOS (`prefers-contrast: more`) y, si hay un Windows a mano, alto contraste (`forced-colors`): bordes visibles, chip elegido con borde `Highlight` y gráficos lleno frente a hueco;
   - "Reducir movimiento": la hoja aparece sin animación;
   - navegación solo con teclado en el ordenador: Tab por la barra, "Más" (el foco cae en la baldosa de la vista actual, o en Presupuestos desde Inicio, Resumen o Tickets), Escape devuelve el foco a "Más", y elegir un destino lleva el foco a `<main>`;
   - **Tab con la hoja abierta:** recorrer las 6 baldosas con `Tab` y `Mayús+Tab` varias vueltas; el foco no sale nunca a la barra, la cabecera ni la página de detrás (sección 14.3);
   - **360 px de ancho** (un móvil Android pequeño, o el modo responsive del navegador a 360 × 740): **sin desplazamiento horizontal** en Inicio (con el importe grande, los chips y la lista) ni con la hoja "Más" abierta (las 6 baldosas caben en 3 columnas y ninguna palabra desborda). Se comprueba arrastrando a un lado y, en el ordenador, con `document.documentElement.scrollWidth <= innerWidth` en la consola (sección 14.3);
   - un toque en el margen interior de la hoja, o en su título, no la cierra; uno en el fondo oscurecido, sí;
   - en alto contraste de Windows (si lo hay): un chip elegido y otro enfocado se distinguen (borde `Highlight` en lo elegido frente a contorno `CanvasText` hacia fuera en el foco, sección 14.4), y uno elegido y enfocado a la vez enseña los dos;
   - con el lector de pantalla en Resumen, la tasa de ahorro se oye una sola vez;
   - VoiceOver en el iPhone: barra "Principal", la hoja se anuncia como diálogo y los chips como botones de opción;
   - **Android:** al tocar el importe, la barra desaparece y no tapa el campo; al salir, vuelve;
   - registrar un movimiento real de prueba con un chip y "Otras…", comprobarlo en la lista agrupada y borrarlo.
3. Consola del navegador sin infracciones de la CSP.

**Parte B, después de fusionar:**
1. La fusión dispara `cd-staging`: en verde y staging con el distintivo (sale ahora del workflow, no del script).
2. **Etiqueta `v2.0.0`** (el usuario, sobre el commit de fusión): `cd-produccion` en verde. Comprobar:
   - producción sirve **los mismos nombres de assets** (JS y CSS) que staging;
   - el `index.html` de producción **no** tiene `data-entorno` y la web no enseña distintivo;
   - `diff` de los dos `index.html`: solo cambia el atributo.
3. **Vuelta atrás:** Actions → `cd-produccion` → *Run workflow* → *Use workflow from* → `v1.0.0` (**lo lanza el usuario**). Producción vuelve a servir `index-TmK6WfrG.js` (build determinista) y la interfaz de la v1, con el tema que se eligió en la v2 (misma clave y valores).
4. **De nuevo a `v2.0.0`:** *Run workflow* desde la etiqueta `v2.0.0`. Mismos assets que en el paso 2.
5. Plan B sin GitHub, como en la mejora 02 (sección 9.6 de `02-cicd.md`).

## 12. Terminado cuando
- `make lint test contratos` en verde, con los tests de la sección 8.
- Partes A y B de la sección 11 superadas, con la evidencia en `docs/estado.md`.
- `v2.0.0` en producción, con la vuelta atrás a `v1.0.0` y el regreso a `v2.0.0` ensayados.
- ADR 0034 y las enmiendas del 0013 y del 0033 aceptados.
- `revisor` con `Veredicto: SIN BLOQUEANTES` (que mire sobre todo contraste, foco, `forced-colors`, la regla de "acento sobre superficie-2" y que no haya `style=`).
- `docs/uso.md` con el distintivo y cómo ver staging.

**Todos se cumplieron el 17/12/2026** (evidencia en `docs/estado.md`, con las invalidaciones de CloudFront `I5I49RW4PJOWY4K8PIW04IBV63`, `I67558H9X7W3YSZSGZWPF4FQXX`, `I5DL1863HGKIGASGWXP1YGIGWD` e `I1ZHCRGG6MQ97D5H16SJD2FIIV`):
- E2E, parte A, superada;
- parte B: `cd-staging` en verde y la `v2.0.0` en producción con los mismos assets que staging, byte a byte;
- ensayo de vuelta atrás `v2.0.0` → `v1.0.0` (vuelve `index-TmK6WfrG.js`, idéntico al del 14/12/2026) → `v2.0.0`, lanzado por el usuario con *Run workflow*;
- pasada final del `revisor` (17/12/2026) con `Veredicto: SIN BLOQUEANTES`.

## 13. Riesgos y fuera de alcance
**Riesgos:**
- **`ui-rounded` solo existe en Apple:** en Android y Windows la letra es la del sistema y la app pierde algo de carácter (D2, reversible).
- **Navegadores antiguos:** `oklch()`, `color-mix()` y `light-dark()` piden Safari 17.5, Chrome 123 o Firefox 120. La v1 ya usa `light-dark()`, así que el mínimo no cambia.
- **Reescribir los tests del formulario** puede esconder una regresión en el envío idempotente. Mitigación: los casos de envío, doble toque, 409 y 422 se conservan tal cual, y `useEnvioIdempotente` tiene sus propios tests.
- **Un error dentro de un `<details>` cerrado** no se vería. Mitigación: un error en un campo de dentro lo abre (test D).
- **jsdom no pinta CSS:** la barra con el teclado, las sombras y el alto contraste solo se comprueban en la E2E.
- **El contraste se calcula, no se mide:** el test usa la fórmula exacta sobre el color recortado a sRGB; el navegador redondea a 8 bits y puede diferir en una o dos centésimas. Ningún par en uso está a menos de 0,5 del mínimo, salvo el prohibido.
- **Recorte de gama:** si un navegador no recortara canal a canal (CSS Color 4 permite reducir el croma en su lugar), el color pintado variaría muy poco con un recorte de 0,06 como máximo, pero no sería exactamente el calculado. Se acepta.
- **Chips el día 1:** vuelven a los cuatro primeros del catálogo hasta que haya movimientos del mes.
- **Mismo asset en los dos entornos:** depende de que nadie lea `import.meta.env.VITE_ENTORNO` en `src/` (test E3).
- **Staging escribe datos reales** (ADR 0033): la E2E, con lecturas y borrando lo que se cree.

**Fuera de alcance:**
- fuente propia en `woff2` (D2) y "Hoy puedes gastar" en Inicio (D3);
- selector de modo claro u oscuro en la app;
- `<meta name="theme-color">` por tema;
- router, PWA y editar movimientos;
- iconos en las baldosas de la hoja "Más" (solo texto, como en la maqueta);
- validar la paleta de los gráficos para daltonismo con una herramienta (se cubre con luminosidad, trazo, leyenda y tabla).

## 14. Correcciones

### 14.1 Tras la tanda 1 (15/12/2026)
Aprobadas por el usuario el 15/12/2026. Ya están aplicadas en las secciones citadas y en el ADR 0034.
1. **`style` en JSX: la razón no es la CSP.** React aplica `style={{}}` por CSSOM y `style-src 'self'` lo permite; la CSP solo bloquea el atributo `style` del HTML y `setAttribute('style')`. La prohibición se mantiene porque un estilo en línea se salta los tokens, el tema, el modo oscuro, `forced-colors` y el test de contraste. Secciones 4.7, 7, 8.2 (B7) y 10.
2. **Leer el CSS en los tests:** `test.css.include: [/estilos\.css/]` en `vite.config.ts` (sin él, `?raw` devolvía `""`). Secciones 7, 8.2 y 9 (paso 0).
3. **Gama sRGB:** se mantienen los tres números por tema; el contraste se calcula sobre el color recortado a sRGB y A6 admite un recorte de hasta 0,06 por canal (el peor hoy, 1,054). Secciones 3.1, 8.2 (A1, A3, A6) y 13.
4. **Token `--velo`** (`oklch(0% 0 0 / 0.5)`, fijo en los dos modos) para el `dialog::backdrop`, que usaba `rgb(0 0 0 / 0.5)` y rompía B4. Secciones 3.1 (tabla y gramática), 4.2 y 8.2 (B4).
5. **Par prohibido `acento` sobre `superficie-2` en verde claro: 4,58:1**, no 4,50 (cálculo del tester). La regla de no usarlo como texto se mantiene. Secciones 3.1 y 8.2 (A7).

### 14.2 Tras las tandas 4 a 8 (16/12/2026)
Aprobadas por el usuario el 16/12/2026.
Errores y desviaciones del plan que salieron al implementar (detalle de cada tanda en `docs/estado.md`). Aplicados el 16/12/2026 en las secciones citadas y en el ADR 0034, para que el plan describa el código. Ninguno cambia una decisión: corrigen ejemplos, nombres y detalles.
1. **Ejemplo de D1 mal ordenado** (tanda 4). En `CATEGORIAS_GASTO` OCIO va 4.ª y VIVIENDA 5.ª, así que 5 de SALUD, 3 de VIVIENDA, 2 de OCIO y 1 de ROPA dan `OCIO, VIVIENDA, SALUD, ROPA`, no `VIVIENDA, OCIO, SALUD, ROPA`. El tester copió el ejemplo y hubo que corregir el test. Sección 8.2 (D1).
2. **`open` del `<details>` es estado, no se deriva** (tanda 4). Empieza abierto solo si viene de un ticket; se pone a `true` cuando lo pide un evento (la fecha cambia a otra distinta de hoy, o llega un error en un campo de dentro; el importe no cuenta), y la persona puede cerrarlo después. El plan decía "abierto si la fecha no es hoy", que lo habría dejado imposible de cerrar. Secciones 4.4, 8.2 (D2) y 13; ADR 0034, punto 9.
3. **Aviso de registro** (tanda 5). No es `role="status"`: se mantiene la región de la v1, `role="region"` con `aria-label="Avisos"` y un `<p aria-live="polite">` dentro. La clase es `.avisos`, no `.aviso-registro`, y la píldora se pinta con `.avisos:has(.acciones)` para que la región vacía no se vea. Secciones 3.3, 3.4 y 4.5.
4. **Títulos de día** (tanda 5). Formato `dd/mm` con dos cifras ("05/12"), "Ayer" con aritmética de calendario (`tituloDelDia` en `fechas.ts`) y prop `hoy: Date` en `ListaDelMes`. Secciones 4.5, 7, 8.2 (G) y 9.
5. **Anillo en puntos básicos** (tanda 6). La API da la tasa en puntos básicos (ADR 0017). Contrato: prop `puntosBasicos: number | null`; arco con los atributos `pathLength="100"` y `stroke-dasharray="<porcentaje> 100"`; sin arco con tasa 0 o negativa (con `stroke-linecap: round` pintaría un punto); la cifra al lado del anillo, no dentro. Los ejemplos de F3 pasan de "23,4" y "150" a 2340 (23,4 %) y 15000 (recortado). Secciones 4.6 y 8.2 (F3).
6. **Módulos del distintivo** (tanda 7). Son `frontend/src/entorno.ts` y `frontend/src/pluginEntorno.ts`, no `src/entorno/entorno.ts`. El plugin lee `VITE_ENTORNO` en `configResolved` con `config.env`, porque la web no tiene `@types/node`. Lo registró el hilo principal en `vite.config.ts`. E4 vive en `src/viteConfig.test.ts` y hace un build real en memoria. Secciones 5.2, 7, 8.2 (E1 y E4) y 9.
7. **`forced-colors` y error sobre `superficie-2`** (tanda 8, hecha). Todas las reglas de `forced-colors` van en `ajustes`, también las de `.chips` e `.interruptor`, que estaban en `componentes` por un test de la tanda 4 (se relaja: B8). El par `error` sobre `superficie-2` (de 5,08 a 6,39:1) entra en los pares de texto de A3, y el aviso de la proyección vuelve a `--error` (el implementador lo había pasado a `--texto` por no estar comprobado). Secciones 3.1, 3.3, 3.4, 4.6, 8.2 (A3 y B8) y 9; ADR 0034, puntos 2 y 5.
8. **Archivos y pasos al día** (tandas 1 a 7). `HojaMas.tsx` e `Icono.tsx` están en `navegacion/`, no en `comun/`; se añaden a la tabla `AvisoRegistro.tsx`, `fechas.ts`, `ProyeccionDelMes.tsx`, `BarrasOrdenadas.tsx`, el comentario de `tema.ts` y las ayudas de test de `src/pruebas/`; las barras del gráfico usan `.barra-grafico` (`.barra` es solo la navegación); los pasos 1 a 7 llevan su fecha de cierre. Secciones 3.3, 4.2, 4.6, 7 y 9; ADR 0034, Consecuencias.

### 14.3 Tras la primera revisión (17/12/2026)
Aprobadas por el usuario el 16/12/2026.
Salen de la primera pasada del `revisor` (16/12/2026, `Veredicto: 1 BLOQUEANTES`; detalle en `docs/estado.md`). Se escriben en el plan y en el ADR 0034 el 17/12/2026, y el implementador las aplicó en el código el mismo día (la segunda pasada del `revisor`, `SIN BLOQUEANTES`, las comprobó). Ninguna cambia una decisión de la sección 2: la 1 corrige un error, de la 2 a la 5 afinan la accesibilidad y la robustez, y la 6 alinea el plan con el código.
1. **Rejillas de `form` (el bloqueante).** `form { grid-template-columns: minmax(0, 1fr) }` en `base`, y `.filtros` sin pistas que ensanchen (`minmax(0, 1fr)` en el móvil; `auto minmax(0, 1fr) auto minmax(0, 1fr) auto` desde 36 rem). Motivo: el `.importe-grande` de 52 px no encogía por debajo de su ancho propio (unos 500 px) y habría ensanchado la página en el móvil. Regla de uso nueva: ninguna rejilla de formulario con `1fr` o `auto` a secas como única pista. Secciones 3.2, 3.3 y 8.2 (H1); ADR 0034, punto 5.
2. **Hoja "Más".**
   - `<dialog class="hoja-mas">` con `padding: 0` y un único hijo, `.hoja-mas-cuerpo`, que lleva el relleno: un toque en el relleno ya no la cierra; solo un toque en el fondo.
   - Rejilla `repeat(3, minmax(0, 1fr))` y baldosas con `overflow-wrap: anywhere`: a 360 px desbordaba.
   - Foco al abrir: tras `showModal()`, el código enfoca la baldosa con `aria-current="page"` si la hay y, si no, la primera. Se quita `autoFocus`, que React no escribe como atributo y solo aplica al montar, y la hoja está siempre montada.
   - Secciones 4.2, 7 y 8.2 (C5, C9, H2 y H3); ADR 0034, punto 7.
3. **Alto contraste: elegido frente a foco.** Lo elegido lleva `outline: 3px solid Highlight` con un `outline-offset` propio, hacia dentro. El foco (`:focus-visible` en chips, interruptor, barra y baldosas de la hoja) lleva `outline: 3px solid CanvasText` con otro offset, hacia fuera, y se declara después para que gane. Secciones 3.4 y 8.2 (H4); ADR 0034, punto 6. **Sustituida por la 14.4, punto 1:** lo elegido pasa a borde.
4. **Anillo decorativo.** El SVG lleva `aria-hidden="true"`, sin `role` ni `aria-label`: la etiqueta "Tasa de ahorro" y la cifra en texto ya dan el dato, y así el lector no lo dice dos veces. "Sin ingresos este mes" lleva además `.cifra-valor-menor`. Secciones 3.3, 4.6 y 8.2 (F3 y H5).
5. **Guarda de `deploy-frontend.sh`.** Detecta la marca con comillas dobles, simples o sin comillas, por si algún día se minifica el HTML. Secciones 5.2, 7 y 8.2 (E6).
6. **El plan describe el código.**
   - Registrar: el botón es de su ancho, dentro de `.acciones` (flex), junto a Cancelar; no "de ancho completo". Sección 4.4.
   - Capa `base`: no estiliza los títulos, `table` ni `meter`; la tabla de capas pasa a listar lo que hay de verdad en cada una (también `.marca`, `.cabecera`, `.acciones`, `.campo-contrasena`, `.aviso` y `.nota-truncado` en `componentes`, y `.boton-plantilla`, `.en-pausa`, `.temas` y las cifras de Resumen en `pantallas`). Sección 3.3.
7. **E2E.** Se añaden la comprobación a 360 px de ancho (sin desplazamiento horizontal en Inicio ni con la hoja "Más" abierta), `Tab` con la hoja abierta (el foco no sale de ella), el toque en el relleno de la hoja, elegido frente a foco en alto contraste y la tasa leída una sola vez. Sección 11, parte A.
8. **Menores, solo en el código** (sin cambio en el plan): `superficiesSinBordeEnAltoContraste` (ayuda de test) limitado a `solid transparent`. La regla de alto contraste de los campos (`input`, `select`, `textarea`) **se mantiene**: sobra pero es inocua, y se borró el test que exigía quitarla (segunda pasada del revisor, 17/12/2026). También el comentario desfasado de E2 en `App.test.tsx`; el formato de `PantallaRegistro.tsx`.

### 14.4 Tras la segunda revisión (17/12/2026)
Aprobadas por el usuario el 17/12/2026.
Salen de la segunda pasada del `revisor` (17/12/2026, `Veredicto: SIN BLOQUEANTES`; detalle en `docs/estado.md`) y ya están en el código. Ninguna cambia una decisión de la sección 2.
1. **Alto contraste: lo elegido lleva borde.** En `forced-colors`, lo elegido lleva **borde** `border: 3px solid Highlight`, con el relleno horizontal compensado para que el texto no se mueva, y el foco conserva el `outline: 3px solid CanvasText`. Al ser propiedades distintas no se pisan cuando un elemento está elegido y enfocado a la vez (con dos `outline`, el del foco tapaba al de lo elegido en la baldosa actual de la hoja). Sustituye a la 14.3, punto 3. Secciones 3.4 y 8.2 (H4); ADR 0034, punto 6.
2. **Más rejillas con `minmax(0, 1fr)`:** también `form details[open]` (en `base`) y `.nuevo-presupuesto`, que con la columna `auto` implícita no dejaban encoger su contenido en el móvil. Sección 3.2.
3. **Guarda de `deploy-frontend.sh`, más robusta:** no distingue mayúsculas, ve la marca pegada al atributo anterior (tras sus comillas, sin espacio) y falla cerrada si no puede leer `index.html`. Sección 5.2.
