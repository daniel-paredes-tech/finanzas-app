# Mejora 03: interfaz v2 (plan)

- **Estado:** propuesto, pendiente de la aprobación del usuario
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

**Gramática obligatoria de los tokens** (la necesita el test de contraste, que lee `estilos.css` como texto):
- Los parámetros de cada tema, en una regla con este selector exacto: `:root, .muestra-verde { --h: 160; --ca-claro: 0.10; --ca-oscuro: 0.12; }`, `:root[data-tema="rosa"], .muestra-rosa { ... }` y `:root[data-tema="azul"], .muestra-azul { ... }`.
- Cada color base, en una línea: `--nombre: light-dark(oklch(L% C H), oklch(L% C H));`, donde `C` es un número o `var(--ca-claro)` / `var(--ca-oscuro)`, y `H` un número o `var(--h)`. Un color fijo puede ir sin `light-dark()`.
- Las mezclas, solo como `color-mix(in oklch, var(--a) P%, var(--b))` o con `transparent`.
- Los alias, como `var(--otro)`.
- Si el test no sabe leer un token de los que comprueba, **falla**: así la gramática no se puede romper sin que se note.

**Reglas de uso** (las vigila el `revisor`; el test comprueba los pares):
- El acento **nunca es texto sobre `--superficie-2`** (verde claro: 4,50:1, en el límite). Un chip elegido lleva el acento de **fondo** y `--sobre-acento` encima.
- El color de una serie nunca es color de texto.
- Nada de `opacity` sobre texto para "atenuar": se usa `--texto-2`. Excepción: `button:disabled` (WCAG exime los controles desactivados).
- Todos los colores base dentro de la gama sRGB (si no, el navegador los recorta y el contraste calculado deja de valer). Por eso el verde claro y el azul oscuro llevan croma 0,10.

### 3.2 Tipografía, espaciado, radios y sombras
- **Letra:** `--letra: ui-rounded, "SF Pro Rounded", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` (D2). Cifras con `font-variant-numeric: tabular-nums`.
- **Escala:** `--t-xs: 0.75rem` (solo rótulos de la barra, con icono al lado), `--t-s: 0.875rem`, `--t-m: 1rem`, `--t-l: 1.25rem`, `--t-xl: 1.6rem` (título), `--t-importe: 3.25rem`. Pesos 400, 700 y 800. **Los campos nunca bajan de 1rem** (con menos, Safari en iPhone hace zoom al enfocar).
- **Espaciado:** `--e1: 0.25rem`, `--e2: 0.5rem`, `--e3: 0.75rem`, `--e4: 1rem`, `--e5: 1.25rem`, `--e6: 1.5rem`, `--e8: 2rem`.
- **Radios:** `--radio: 1.25rem` (tarjetas), `--radio-s: 0.875rem` (baldosas, campos), `--pildora: 999px` (botones, chips).
- **Toque:** `--alto-toque: 2.75rem` (44 px), el mínimo de todo lo que se pulsa.
- **Sombra:** `light-dark()` solo admite colores, así que la sombra se compone con un color que cambia de modo:
  - `--color-sombra: light-dark(oklch(30% 0.08 var(--h) / 0.18), oklch(0% 0 0 / 0.5))`
  - `--sombra: 0 0 0 1px var(--contorno), 0 6px 20px var(--color-sombra)`

### 3.3 Estructura de `estilos.css`
Un solo archivo (Vite lo empaqueta en un CSS con hash; `style-src 'self'` lo admite). Primera línea: `@layer tokens, base, componentes, pantallas, ajustes;`. **Nada fuera de una capa** (un estilo sin capa gana a todos y rompería el orden).

| Capa | Contenido |
|---|---|
| `tokens` | `:root { color-scheme: light dark }`, parámetros de los tres temas, los tokens de la sección 3.1 y 3.2 y `@media (prefers-contrast: more)` sobre los tokens |
| `base` | elementos sin clase: `body`, `#raiz`, títulos, `input`, `select`, `textarea`, `button` (principal: píldora del acento), `fieldset`, `legend`, `details`/`summary`, `dialog`, `table`, `meter`, `:focus-visible`, `.error`, `.ayuda` |
| `componentes` | `.tarjeta`, `.secundario`, `.enlace`, `.chips`, `.interruptor`, `.importe-grande`, `.barra`, `.hoja-mas`, `.distintivo`, `.movimientos`, `.aviso-registro`, `.leyenda` y series, `.anillo`, `.muestra` |
| `pantallas` | lo propio de una vista: `.rejilla-plantillas`, `.cifras`, `.presupuestos`, `.lista-tickets`, `.ejemplo-csv`, `.filtros`, `.tabla-datos`, gráficos de Resumen |
| `ajustes` | `@media (forced-colors: active)`, `@media (prefers-reduced-motion: no-preference)` (las únicas animaciones), la barra con el teclado (D7) |

Sin `!important` (con capas, invierte el orden y confunde).

### 3.4 Oscuro, alto contraste y movimiento
- **Sombra en oscuro:** casi no se ve. La elevación la dan dos cosas: **luminosidad** (fondo 19 % < superficie 25 % < superficie-2 31 %) y un **contorno de 1 px** (`--contorno`, el 14 % del texto) dibujado como primer anillo de `--sombra`, sin cambiar el tamaño de nada. En claro, `--contorno` es transparente.
- **`prefers-contrast: more`** (iOS y macOS, "Aumentar contraste"): `--texto-2: var(--texto)`, `--linea: var(--texto)`, `--contorno: var(--texto)` y `--serie-gastos-trazo: var(--texto)`.
- **`forced-colors: active`** (alto contraste de Windows): el navegador quita las sombras y fuerza los colores.
  - Toda superficie (`.tarjeta`, `.barra`, `.hoja-mas`, `.movimientos`, chips, interruptor) lleva siempre `border: 1px solid transparent`, que en este modo se pinta del color del texto. En `ajustes`, además, `border-color: CanvasText` explícito.
  - Chip, interruptor y destino elegidos: `outline: 3px solid Highlight`.
  - Gráficos: ingresos `fill: CanvasText`; gastos `fill: Canvas` con `stroke: CanvasText` (lleno frente a hueco); anillo `stroke: CanvasText`.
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
- **Marcado:** botón "Más" con `aria-haspopup="dialog"`, `aria-expanded` y `aria-controls`; `<dialog class="hoja-mas" aria-labelledby=…>` con un título visible pequeño, "Más secciones", y una lista de 6 baldosas: **Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir**. La vista actual lleva `aria-current="page"`.
- **Comportamiento:**
  - abrir con `showModal()`: el navegador lleva el foco dentro (al destino actual, con `autoFocus`, o al primero), vuelve **inerte** todo lo de detrás (también la barra) y lo anuncia como diálogo;
  - `Escape` lo cierra (nativo); el componente escucha el evento `close` para poner `aria-expanded="false"`;
  - un toque en el fondo (el `click` cuyo `target` es el propio `<dialog>`) lo cierra;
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
  - El `<summary>` dice lo que hay dentro sin abrirlo: "Hoy · Variable" o "12/12 · Fijo · 2 etiquetas".
  - `open` controlado por React. Se abre solo si: viene de un ticket (la persona debe revisar la fecha leída), un campo de dentro tiene un error (400 o validación local), o la fecha no es hoy.
- **Registrar:** botón principal de ancho completo. Mientras envía, desactivado y con "Registrando…", como hoy. El envío idempotente (`useEnvioIdempotente`) no cambia.

### 4.5 Tarjetas, lista, plantillas y aviso
- **`.tarjeta`:** superficie, `--radio`, `--sombra`, borde transparente. Se aplica como clase a la `<section>` o `<form>` que ya existe; no se añaden envoltorios.
- **Plantillas en Inicio:** la rejilla actual con aspecto de baldosa (`--superficie-2`); el botón y su lógica de doble toque no cambian.
- **Lista del mes agrupada por día:** un `<h3 class="dia">` por día ("Hoy, 15/12", "Ayer, 14/12" y luego la fecha) y una `<ul class="movimientos">` por grupo. Cada movimiento: inicial de la categoría en círculo (`aria-hidden`), categoría, importe con signo, detalle y Borrar. El `aria-label` de Borrar sigue llevando la fecha. Los filtros y el diálogo de borrado no cambian.
- **Aviso de registro:** píldora de superficie con "Deshacer" como `.enlace`; sigue siendo la región `role="status"` de hoy.
- **Distintivo de staging:** sección 5.

### 4.6 Resumen y gráficos (D9)
- **Tasa de ahorro en un anillo** (`informes/AnilloTasa.tsx`): SVG con pista (`--superficie-2`) y arco (`--acento`, `stroke-linecap: round`). El arco se calcula con el **atributo** `strokeDasharray` (no con `style`). La cifra va en texto, y el SVG lleva `role="img"` con `aria-label` "Tasa de ahorro: 23,4 %".
  - Tasa negativa: arco vacío y la cifra con su signo.
  - Sin ingresos (tasa nula): arco vacío y "Sin ingresos este mes".
  - Por encima del 100 % no puede pasar (la tasa es como mucho 100 %); se recorta a 0..100 por si acaso.
- **Ingresos, gastos, fijos y variables:** el `<dl class="cifras">` de hoy en mini tarjetas.
- **"Hoy puedes gastar"** (`ProyeccionDelMes`): tarjeta con `--superficie-2` y sin sombra.
- **Ingresos frente a gastos** (`GraficoIngresosGastos`):
  - ingresos: relleno `--serie-ingresos`, sin trazo;
  - gastos: relleno `--serie-gastos` y trazo de 1,5 px `--serie-gastos-trazo`;
  - la leyenda dibuja las dos muestras igual (relleno y trazo) y dice "Ingresos" y "Gastos" en texto, como hoy; la tabla de datos se queda.
  - Así se distinguen: por **luminosidad** (los gastos son mucho más claros en claro y mucho más oscuros en oscuro), por **lleno frente a hueco** y por la **leyenda en texto**. En escala de grises y en alto contraste sigue funcionando.
- **Tasa por mes** (`GraficoTasa`) y **barras por categoría** (`BarrasOrdenadas`): una sola serie, el acento.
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
9. **Prohibido `style=`** en el JSX (la CSP lo bloquearía): ver la regla de ESLint del paso 0.

## 5. Distintivo de staging (D10)

### 5.1 El problema
`VITE_ENTORNO` llega al build. Si el código de la app leyera `import.meta.env.VITE_ENTORNO`, Vite incrustaría el valor en el JavaScript y **el asset de staging sería distinto del de producción**. Se perdería la garantía de la mejora 02 (se publica en producción exactamente lo que se probó en staging, `index-TmK6WfrG.js` en los dos).

### 5.2 La solución
1. **Build:** un plugin de Vite, `finanzas-entorno`, con `transformIndexHtml`, llama a una función pura `marcarEntornoEnHtml(html, entorno)`:
   - con `VITE_ENTORNO=staging`, añade `data-entorno="staging"` a `<html lang="es">`;
   - sin la variable, vacía o `produccion`: devuelve el HTML **sin tocar un byte**;
   - con cualquier otro valor (`Staging`, `dev`, `staging `...): **el build falla** con un mensaje claro.
   
   Así solo cambia `index.html` (que ya se sube aparte, con `no-cache`); el JS y el CSS con hash son idénticos.
2. **Arranque:** `main.tsx`, junto a `aplicarTema`, lee `entornoDelDocumento(document.documentElement)`: `"staging"` solo si el atributo vale exactamente `staging`; cualquier otra cosa, producción. Si es staging, pone el título "[staging] finanzas-app" y pasa `entorno="staging"` a `<App>`.
3. **Pintado:** `App` muestra en la cabecera `<p class="distintivo" role="note">Staging · datos reales</p>` solo con `entorno="staging"` (el texto recuerda el ADR 0033: staging usa los datos de producción). Ámbar fijo, ajeno al tema.
4. **Dónde se fija la variable:**
   - `cd-staging.yml`, job `construir`, paso `npm run build`: `VITE_ENTORNO: staging` como **literal** en su `env:` (no hace falta ninguna variable nueva en GitHub).
   - `cd-produccion.yml` y `ci.yml`: no la nombran. Si falta, es producción.
   - `scripts/deploy-frontend.sh`, cuando construye en local: la fija él según el destino (`export VITE_ENTORNO=staging` si `WEB_BUCKET` encaja con `^finanzas-web-staging-`; si no, `unset VITE_ENTORNO`), para que una variable olvidada en la terminal no marque producción.
   - **Guarda nueva** en `deploy-frontend.sh`: si el destino es producción (modo local, o `WEB_BUCKET` con `^finanzas-web-[0-9a-f]{8}$`) y el `index.html` que va a subir contiene `data-entorno="staging"`, sale con código 2 **antes de subir nada** (con `WEB_DIST`, antes de cualquier llamada a AWS; si construye, tras el build y antes de subir).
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
| `frontend/src/entorno/entorno.ts` (nuevo) | implementador | `entornoDesdeVariable`, `marcarEntornoEnHtml`, `entornoDelDocumento`, `tituloDe` |
| `frontend/src/comun/HojaMas.tsx` (nuevo) | implementador | el `<dialog>` de la sección 4.2 |
| `frontend/src/comun/Icono.tsx` (nuevo) | implementador | los 4 iconos SVG de la barra |
| `frontend/src/dominio/categoriasFrecuentes.ts` (nuevo) | implementador | sección 4.4 |
| `frontend/src/registro/FormularioRapido.tsx` y `PantallaRegistro.tsx` | implementador | chips, "Otras…", `<details>`, importe grande |
| `frontend/src/lista/ListaDelMes.tsx` | implementador | agrupada por día |
| `frontend/src/informes/AnilloTasa.tsx` (nuevo), `PantallaResumen.tsx`, `GraficoIngresosGastos.tsx` | implementador | sección 4.6 |
| Las 6 vistas y `SelectorTema.tsx` | implementador | clases de la sección 4.7 y texto de ayuda |
| `frontend/vite.config.ts` | **hilo principal** | registrar el plugin `finanzas-entorno` (usa `marcarEntornoEnHtml`) |
| `frontend/eslint.config.js` | **hilo principal** | prohibir el atributo JSX `style` (`no-restricted-syntax` con `JSXAttribute[name.name='style']`) |
| `.github/workflows/cd-staging.yml` | implementador | `VITE_ENTORNO: staging` en el `env:` del build |
| `scripts/deploy-frontend.sh` | implementador | `VITE_ENTORNO` según el destino y la guarda de producción |
| tests (sección 8) | tester | incluido `src/pruebas/color.ts` (cálculo de color) |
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

**A. Contraste desde los tokens** (`frontend/src/tema/contraste.test.ts`, con `import css from "../estilos.css?raw"` y `src/pruebas/color.ts`)
1. `color.ts` convierte OKLCH → OKLab → sRGB lineal → luminancia WCAG, y mezcla `color-mix(in oklch, …)` (interpolando L, C y el tono por el camino corto). Sus propios casos: blanco 1,0; negro 0,0; `oklch(62.8% 0.2577 29.23)` ≈ `#ff0000`; ratio negro/blanco 21:1.
2. Lee los parámetros de los tres temas y los tokens con la gramática de la sección 3.1. Un token de la lista que no sepa leer, **falla**.
3. Para cada uno de los **6 casos** (verde, rosa y azul × claro y oscuro), texto **≥ 4,5:1**:
   `texto` sobre `fondo`, `superficie` y `superficie-2`; `texto-2` sobre `fondo`, `superficie` y `superficie-2`; `acento` sobre `fondo` y `superficie`; `sobre-acento` sobre `acento`; `error` sobre `fondo` y `superficie`; `distintivo-texto` sobre `distintivo-fondo`.
4. Elementos no textuales **≥ 3:1** (WCAG 1.4.11): `acento` (foco, chip elegido, botón) sobre `fondo` y `superficie`; `serie-ingresos` sobre `superficie`; `serie-gastos-trazo` sobre `superficie`.
5. Las dos series se distinguen sin el tono: diferencia de luminosidad OKLCH de `serie-ingresos` y `serie-gastos` **≥ 25 puntos** y ratio entre ellas **≥ 2,5:1**, en los 6 casos.
6. Todos los colores base, dentro de la gama sRGB (cada canal entre −0,001 y 1,001 antes de recortar).
7. El par prohibido `acento` sobre `superficie-2` se calcula y se **imprime** en el nombre del test, sin exigir 4,5 (documenta la regla de la sección 3.1).
8. Con `prefers-contrast: more`, `texto-2` es igual a `texto` (se lee el bloque `@media`).

**B. Estructura del CSS** (`frontend/src/estilos.test.ts`, con `?raw`)
1. La primera regla es `@layer tokens, base, componentes, pantallas, ajustes;`.
2. Fuera de los bloques `@layer` no hay ninguna regla (solo comentarios).
3. Ningún `!important`.
4. No queda ningún color hexadecimal ni `rgb(` fuera de `tokens` (los colores salen de los tokens). Excepciones: `transparent` y las palabras clave del sistema (`CanvasText`, `Canvas`, `Highlight`, `GrayText`).
5. Toda `transition` y `animation` está dentro de `@media (prefers-reduced-motion: no-preference)`.
6. Existe la regla de la barra con el teclado: `@media (pointer: coarse)` con `:has(` y `.barra`.
7. Ningún `.tsx` de `src/` contiene `style={` (con `import.meta.glob("../**/*.tsx", { query: "?raw" })`). Refuerza la regla de ESLint.

**C. Navegación accesible** (`App.test.tsx`)
1. `nav` "Principal" con exactamente 4 botones, en orden: Inicio, Resumen, Tickets y Más. Al entrar, Inicio con `aria-current="page"`.
2. "Más" con `aria-haspopup="dialog"` y `aria-expanded="false"`. Al pulsarlo: `dialog` "Más secciones" abierto, `aria-expanded="true"` y 6 botones en orden: Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir.
3. Elegir Plantillas: el diálogo se cierra, se ve el título "Plantillas", el foco está en `main` con nombre "Plantillas", ningún botón de la barra tiene `aria-current`, "Más" tiene la clase `activo` y el nombre "Más (ahora: Plantillas)". Al reabrir, Plantillas tiene `aria-current="page"`.
4. Cerrar con el evento `close` (lo que hace `Escape`): `aria-expanded="false"` y la vista no cambia.
5. Un `click` cuyo destino es el propio `<dialog>` lo cierra; uno en un botón de dentro, no sin navegar.
6. Salir desde la hoja: vuelve "Entrar".
7. Parametrizado: las 8 vistas se alcanzan, y su contenido aparece (por el título de cada pantalla).
8. Volver a Inicio desde la barra: `aria-current` pasa a Inicio y "Más" pierde `activo`.

**D. Chips** (`dominio/categoriasFrecuentes.test.ts` y `PantallaRegistro.test.tsx`)
1. Función pura:
   - lista vacía, GASTO → `ALIMENTACION, RESTAURANTES, TRANSPORTE, OCIO`;
   - las 4 más usadas salen **en el orden del catálogo** (p. ej., 5 de SALUD, 3 de VIVIENDA, 2 de OCIO y 1 de ROPA → `VIVIENDA, OCIO, SALUD, ROPA`);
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
   - `<details>`: cerrado por defecto con el resumen "Hoy · Variable"; abierto si viene de un ticket; se abre al recibir un error en la fecha o en las etiquetas; abierto si la fecha no es hoy;
   - los chips no cambian tras registrar un movimiento de otra categoría (calculados una vez por carga);
   - **sin llamadas extra:** la API falsa registra las peticiones, y al cargar Inicio hay las mismas que en la v1 (plantillas y lista del mes en `PantallaRegistro`, y la lista de `ListaDelMes`).

**E. Distintivo de staging**
1. `entorno.test.ts`:
   - `entornoDesdeVariable`: `undefined`, `""` y `"produccion"` → producción; `"staging"` → staging; `"Staging"`, `" staging"`, `"staging "`, `"dev"` → lanza error;
   - `marcarEntornoEnHtml`: producción devuelve el mismo texto (`===`); staging añade `data-entorno="staging"` una sola vez a `<html lang="es">`; un HTML sin `<html` lanza; uno ya marcado no se duplica;
   - `entornoDelDocumento`: `"staging"` → staging; sin atributo, `""`, `"STAGING"` y `"produccion"` → producción;
   - `tituloDe`: staging → "[staging] finanzas-app"; producción → "finanzas-app".
2. `App.test.tsx`: con `entorno="staging"`, se ve "Staging · datos reales" (`role="note"`); sin la prop, no existe en el DOM.
3. Ningún archivo de `src/` contiene `import.meta.env.VITE_ENTORNO` (con `import.meta.glob`).
4. `vite.config.ts` (se importa en el test) tiene un plugin llamado `finanzas-entorno`. **En rojo hasta que el hilo principal lo registre.**
5. `backend/tests/contratos/test_ci_workflows.py`:
   - en `cd-staging.yml`, el paso `npm run build` del job `construir` tiene `VITE_ENTORNO: staging` (literal, no `vars.`);
   - `cd-produccion.yml` y `ci.yml` no contienen `VITE_ENTORNO`.
6. `backend/tests/contratos/test_ci_deploy_frontend.py` (con el `aws` y el `npm` falsos de hoy):
   - `WEB_DIST` con `data-entorno="staging"` en `index.html` y `WEB_BUCKET=finanzas-web-79d2d087`: código 2 y **ninguna** llamada a `aws`;
   - el mismo `WEB_DIST` hacia `finanzas-web-staging-1a2b3c4d`: se sube;
   - modo local con `VITE_ENTORNO=staging` en el entorno: el `npm` falso **no** la recibe;
   - `WEB_BUCKET` de staging sin `WEB_DIST`: el `npm` falso recibe `VITE_ENTORNO=staging`.

**F. Gráficos y anillo** (`informes/*.test.tsx`)
1. `GraficoIngresosGastos`: las barras de gastos llevan la clase `serie-gastos` y las de ingresos `serie-ingresos`; la leyenda tiene los textos "Ingresos" y "Gastos" y sus muestras usan las mismas clases que las barras.
2. El CSS (test B) da a `.serie-gastos` un `stroke` y a `.serie-ingresos` ninguno; y en `forced-colors`, `.serie-gastos` con `fill: Canvas` y `stroke: CanvasText`.
3. `AnilloTasa`: 23,4 → `aria-label` "Tasa de ahorro: 23,4 %" y un `stroke-dasharray` proporcional; negativa → arco 0 y la cifra con signo; nula → "Sin ingresos este mes"; 150 → arco lleno (recortado).

**G. Lista agrupada** (`ListaDelMes.test.tsx`): 3 movimientos en 2 días dan 2 títulos `h3` y 2 listas; "Hoy" y "Ayer" según la fecha de hoy inyectada; el `aria-label` de Borrar sigue con la fecha.

### 8.3 Orden de trabajo de tester e implementador
El hook `exigir-verde` no deja al implementador terminar con tests en rojo. Por eso **tester e implementador se alternan por tandas** (sección 9): el tester escribe los tests de la tanda N, el implementador los pone en verde, y se pasa a la N+1. Los de las tandas siguientes no se escriben antes.

## 9. Pasos de implementación
0. **Hilo principal:** regla de ESLint contra el atributo `style` en JSX (comprobar que hoy no salta en ningún archivo).
1. **Tokens y capas** (sin tocar el marcado). `estilos.css` reorganizado en las 5 capas con los tokens de la sección 3; los selectores de hoy se conservan y pasan a los tokens nuevos (`--suave` → `--superficie-2`, `--texto-secundario` → `--texto-2`, `color: var(--fondo)` → `--sobre-acento`). Tests A y B (salvo B6). La web ya se tiñe con el tema, con la disposición de la v1.
2. **Base, tarjetas y las 6 vistas** (sección 4.7): clases `tarjeta`, `.ayuda` sin `opacity`, recurrente en pausa, listas. Tests: los de hoy siguen en verde, y uno para la marca "En pausa".
3. **Navegación:** barra, `HojaMas`, `Icono`, foco en `<main>` y cabecera. Test C, y B6 (teclado).
4. **Formulario con chips:** `categoriasFrecuentes`, chips, "Otras…", interruptor, `<details>` e importe grande. Test D y los reescritos de `PantallaRegistro`.
5. **Inicio:** baldosas de plantillas, aviso en píldora y lista agrupada por día. Test G y los reescritos de `ListaDelMes`.
6. **Resumen y Mi cuenta:** anillo, cifras, gráficos con relleno y trazo, muestras derivadas. Test F.
7. **Distintivo:** `entorno.ts`, `main.tsx`, prop de `App`, `cd-staging.yml` y `deploy-frontend.sh`. Tests E1 a E3, E5 y E6. Después, el **hilo principal** registra el plugin en `vite.config.ts` y E4 pasa a verde.
8. **Ajustes finales:** `forced-colors`, `prefers-contrast`, movimiento; repaso de 44 px y del foco en todas las vistas. `make lint test contratos` en verde.

Cada tanda termina con `make lint-frontend test-frontend` en verde (y `make contratos` en la 7). Commits agrupados al final (los hace el usuario).

## 10. AWS, CSP y cabeceras
- **Ningún recurso nuevo ni cambiado.** Ni buckets, ni distribuciones, ni roles, ni CORS.
- **La CSP no cambia** (`infra/cloudfront/cabeceras-seguridad.json`):
  - `@layer`, `:has()`, `oklch()`, `color-mix()`, `light-dark()`, `<dialog>` y `popover` son CSS y HTML; la CSP no los regula;
  - los iconos y el anillo son SVG en el JSX con atributos de presentación (`stroke`, `strokeDasharray`), que no son estilos en línea;
  - el atributo `data-entorno` de `index.html` no es un script ni un estilo;
  - lo único que la CSP bloquearía es un atributo `style`, que se prohíbe con ESLint y con un test;
  - sin fuente propia (D2), `font-src 'self'` ni se usa; si se añadiera, valdría tal cual.
- **Trusted Types:** sin cambios (no hay `innerHTML`).
- **Sin variables nuevas en GitHub:** `VITE_ENTORNO` es un literal del workflow.

## 11. Prueba de extremo a extremo

**Parte A, antes de fusionar** (despliegue local a staging, con `finanzas-admin`):
1. `WEB_BUCKET=<staging> WEB_DISTRIBUCION=<staging> scripts/deploy-frontend.sh` (el script fija `VITE_ENTORNO=staging`). `curl` del `index.html` de staging: tiene `data-entorno="staging"`. Cabeceras iguales a las de producción.
2. **En el móvil** (iPhone y, si se puede, un Android) y **en el ordenador**, con la cuenta del propietario y solo lecturas (lo que se cree para probar, se borra; ADR 0033):
   - distintivo "Staging · datos reales" visible y título "[staging] finanzas-app";
   - los tres temas (verde, rosa, azul), cada uno en claro y en oscuro: Inicio, Resumen y las 6 vistas;
   - alto contraste: "Aumentar contraste" en iOS o macOS (`prefers-contrast: more`) y, si hay un Windows a mano, alto contraste (`forced-colors`): bordes visibles, chip elegido con contorno y gráficos lleno frente a hueco;
   - "Reducir movimiento": la hoja aparece sin animación;
   - navegación solo con teclado en el ordenador: Tab por la barra, "Más", Escape devuelve el foco a "Más", y elegir un destino lleva el foco a `<main>`;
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

## 13. Riesgos y fuera de alcance
**Riesgos:**
- **`ui-rounded` solo existe en Apple:** en Android y Windows la letra es la del sistema y la app pierde algo de carácter (D2, reversible).
- **Navegadores antiguos:** `oklch()`, `color-mix()` y `light-dark()` piden Safari 17.5, Chrome 123 o Firefox 120. La v1 ya usa `light-dark()`, así que el mínimo no cambia.
- **Reescribir los tests del formulario** puede esconder una regresión en el envío idempotente. Mitigación: los casos de envío, doble toque, 409 y 422 se conservan tal cual, y `useEnvioIdempotente` tiene sus propios tests.
- **Un error dentro de un `<details>` cerrado** no se vería. Mitigación: se abre solo con un error dentro (test D).
- **jsdom no pinta CSS:** la barra con el teclado, las sombras y el alto contraste solo se comprueban en la E2E.
- **El contraste se calcula, no se mide:** el test usa la fórmula exacta; el navegador redondea a 8 bits y puede diferir en una o dos centésimas. Ningún par en uso está a menos de 0,5 del mínimo, salvo el prohibido.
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
