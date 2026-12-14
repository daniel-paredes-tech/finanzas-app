# Maquetas de la interfaz v2 (mejora 03, paso 1)

Tres direcciones visuales para elegir **una** antes de escribir el plan `docs/v2/03-interfaz.md` y los ADRs. Fecha: 15/12/2026.

| Archivo | Dirección |
|---|---|
| [`a-libreta.html`](a-libreta.html) | A · **Libreta**: sobria y editorial |
| [`b-hucha.html`](b-hucha.html) | B · **Hucha**: cálida y redondeada |
| [`c-cuadro.html`](c-cuadro.html) | C · **Cuadro**: baldosas densas con cifras grandes |

**Cómo verlas:** doble clic (no cargan nada de fuera). Arriba hay conmutadores de **claro y oscuro**, **verde, rosa y azul**, **staging** y **más contraste** (simula `prefers-contrast: more`). Dentro del teléfono (390 × 844 px), la barra de navegación cambia entre **Inicio** y **Resumen**; las demás vistas muestran un aviso de "no maquetada". A la derecha, una tabla **mide el contraste en vivo** con los colores que pinta tu navegador.

Notas:
- La app tiene **8 vistas más el botón Salir** (`App.tsx`). Las "9 vistas" del encargo son esas 8 más Salir.
- Todos los datos son inventados (plantillas "Café", "Metro"; etiqueta `#ejemplo`).
- El CSS va en línea **solo en las maquetas**. En la app irá en `estilos.css` (CSP `style-src 'self'`), sin atributos `style` y con los iconos como SVG en el marcado (sus atributos de presentación no son estilos en línea).

---

## 1. Lo común a las tres: un tono por tema y toda la paleta derivada

Cada tema define **un tono** (`--h`) y el croma del acento; todo lo demás se deriva con `oklch()` (mismo tono, distinta luminosidad y croma) y `color-mix()` (líneas y rellenos de gráficos, nunca colores con texto encima). El modo sigue saliendo de `color-scheme: light dark` + `light-dark()`, como hoy.

```css
:root                   { --h: 160; --ca-claro: .10; --ca-oscuro: .12; } /* verde */
:root[data-tema="rosa"] { --h: 355; --ca-claro: .16; --ca-oscuro: .12; }
:root[data-tema="azul"] { --h: 260; --ca-claro: .16; --ca-oscuro: .10; }

--acento:       light-dark(oklch(50% var(--ca-claro) var(--h)), oklch(78% var(--ca-oscuro) var(--h)));
--fondo:        light-dark(oklch(<L claro> <C bajo> var(--h)),  oklch(<L oscuro> <C bajo> var(--h)));
--linea:        color-mix(in oklch, var(--texto) 12-16%, var(--superficie o fondo));
--serie-gastos: color-mix(in oklch, var(--texto-2) 60-75%, var(--superficie o fondo));
```

- **El acento es el mismo en las tres direcciones** (lo que cambia es cuánto tiñe el resto). Se ha elegido dentro de la gama sRGB: el verde con croma 0,12 en claro y el azul con 0,12 en oscuro se salían, por eso llevan 0,10.
- **Tokens:** `--fondo`, `--superficie`, `--superficie-2` (B y C), `--texto`, `--texto-2` (sustituye a `--texto-secundario`), `--acento`, `--sobre-acento` (sustituye al `color: var(--fondo)` de los botones), `--error`, `--linea`, `--serie-ingresos` (= acento) y `--serie-gastos`.
- **Distintivo de staging** (las tres): ámbar fijo `oklch(84% .16 85)` con texto `oklch(24% .05 60)`, **independiente del tema** para que no se confunda con él, y con el texto "Staging · datos reales" (ADR 0033: staging usa la API y los datos de producción). Contraste ≈ 10:1. Solo se pinta con `VITE_ENTORNO=staging`; además, el `<title>` podría empezar por "[staging]".
- **Accesibilidad:** botones y filas tocables de 44 px o más; foco de 3 px con el acento; `prefers-contrast: more` iguala `--texto-2` a `--texto` y refuerza las líneas; `forced-colors` pone bordes donde había fondos y conserva el color del distintivo; las animaciones solo existen dentro de `prefers-reduced-motion: no-preference`.
- **Soporte de navegador:** `oklch()`, `color-mix()` y `light-dark()` ya los usa la app hoy (Safari 17.5+, Chrome 123+, Firefox 120+). Lo nuevo es `:has()` (radios con aspecto de botón), Baseline desde 12/2023.
- **Los colores de los gráficos cambian:** hoy son una paleta validada para daltonismo (comentario de `estilos.css`, línea 332). En v2, ingresos = acento y gastos = neutro teñido. Se distinguen por **luminosidad**, no solo por tono, y la leyenda y la tabla siguen; el `tester` debe comprobarlo en los seis casos.

---

## 2. Comparativa

| | **A · Libreta** | **B · Hucha** | **C · Cuadro** |
|---|---|---|---|
| **Idea** | Un libro de cuentas: papel apenas teñido, líneas finas en vez de tarjetas, rótulos en versalitas y cifras con serifa. Calma y legibilidad. | Una app de bolsillo amable: fondo claramente teñido, tarjetas blancas con sombra suave, píldoras y chips grandes para el pulgar. | Un cuadro de mando: baldosas apretadas, cifras grandes en monoespaciada, todo a la vista. Lo que importa, primero ("Hoy puedes gastar" ya en Inicio). |
| **Tipografía** | Texto: `system-ui`. Títulos y cifras: `ui-serif` (New York en iPhone y Mac; Noto Serif en Android, Georgia en Windows). **0 KB.** | `ui-rounded` (SF Pro Rounded en iPhone y Mac); en Android y Windows cae a `system-ui`, sin redondear. **0 KB**; opcional, una redondeada libre (p. ej. Nunito) en `woff2` propio con `@font-face`: **peso a medir** al subconjunto latino (decenas de KB por estilo). | Texto: `system-ui`. Cifras: `ui-monospace` (SF Mono, Roboto Mono, Menlo, Consolas) con `tabular-nums`. **0 KB.** |
| **Navegación** | Barra inferior de 5: Inicio, Resumen, Presupuestos, Tickets y **Más**. "Más" abre una hoja con Plantillas, Recurrentes, Importar, Mi cuenta y Salir. | Barra **flotante** de 4 con icono y texto: Inicio, Resumen, Tickets y **Más**. "Más" abre una hoja de baldosas 3 × 2: Presupuestos, Plantillas, Recurrentes, Importar, Mi cuenta y Salir. | **Pestañas arriba**, desplazables en horizontal, con las 8 vistas siempre presentes. Salir pasa a **Mi cuenta**. |
| **Cómo tiñe el tema** | Muy poco croma en neutros (0,012 a 0,03): el fondo es "papel" con un velo del color; el acento hace casi todo el trabajo. | Croma visible (0,03 a 0,05) en fondo y `superficie-2` (chips, baldosas, pista del anillo); la superficie de las tarjetas queda casi blanca. Es la que más "se nota" el tema. | Fondo teñido (0,018) y baldosas casi blancas (o casi negras); la baldosa destacada es el acento entero. |
| **Formulario de Inicio** | Importe grande subrayado, Gasto/Ingreso como segmentos, Categoría y Método en dos `<select>`, el resto (fecha, fijo o variable, etiquetas, nota) dentro de un `<details>`. | Importe enorme centrado, interruptor Gasto/Ingreso, **chips** de categoría (las más usadas y "Otras…") y de método, el resto en `<details>`. | Importe y Gasto/Ingreso en una fila, dos `<select>` en dos columnas, "Más campos" y Registrar; las plantillas debajo, en 2 × 2. |
| **Resumen** | Tasa en serifa enorme, ingresos y gastos como asiento contable con puntos guía, "Hoy puedes gastar" en un recuadro, barras por mes. | Anillo SVG con la tasa, cuatro mini tarjetas, "Hoy puedes gastar" en una tarjeta teñida, barras redondeadas. | Baldosa del acento con la tasa y su línea de 6 meses, seis baldosas de cifras, barras por mes. |
| **Qué cambia en `estilos.css`** | Bloque de tokens (líneas 4-27 y 336-341), muestras del tema (623-633), botones (`--sobre-acento`), cabecera y `nav` (82-109) pasan a barra inferior; lista y cifras con otra piel. Unas 250 líneas reescritas. | Todo lo de A más tarjetas, chips, anillo, barra flotante, hoja de baldosas y lista agrupada. Casi todo el archivo. | Tokens, muestras, botones, pestañas (82-109), rejilla de baldosas para Inicio y Resumen, lista densa. Unas 300 líneas. |
| **Qué cambia en el marcado** | Poco: `App.tsx` (barra y hoja "Más"), `<details>` en `FormularioRapido`, segmentos para el tipo. Los puntos guía salen con CSS (`::before` y `order`), sin marcado nuevo (la maqueta usa un `<span>` por sencillez). | Bastante: `FormularioRapido` cambia `<select>` por radios (y sus tests), `ListaDelMes` agrupa por día, componente de icono SVG, anillo en `PantallaResumen`, barra y hoja en `App.tsx`. | Medio: `App.tsx` (pestañas; Salir a `PantallaCuenta`), `PantallaRegistro` pide la proyección para las dos baldosas de arriba (una o dos lecturas más por carga), botón de borrar con icono. |
| **Riesgo de contraste** | El más holgado: mínimo **5,07:1** en lo que se usa. | Un par prohibido por regla: acento como texto sobre `superficie-2` (verde **4,50:1**, en el límite). Resto ≥ 5,00:1. | Un par prohibido por regla: acento como texto sobre el fondo (verde **4,71:1**, justo). Resto ≥ 5,62:1. |
| **Densidad en el móvil** | Media. El formulario plegado deja ver la lista sin desplazar mucho. | Baja: lo más cómodo para el pulgar, pero hay que desplazar más para ver la lista. | Alta: rótulos de 12,8 px; cabe mucho, pero puede cansar y las pestañas quedan lejos del pulgar. |
| **Esfuerzo** | **Medio** (sobre todo CSS; tests casi intactos). | **Alto** (CSS casi entero, componentes nuevos, tests del formulario y de la lista reescritos). | **Medio** (CSS y una llamada nueva en Inicio, con sus tests). |
| **Otros riesgos** | La serifa del sistema no es la misma en cada plataforma; puede verse "menos app". | `ui-rounded` solo existe en Apple: en Android pierde parte del carácter (salvo con la fuente propia). La barra flotante tapa contenido y, en Android, puede subir con el teclado al escribir el importe. Las sombras casi no se ven en oscuro (ahí trabaja el cambio de luminosidad). | Las pestañas desplazables esconden Importar y Cuenta a la derecha; el difuminado del borde atenúa el texto que queda debajo. Monoespaciada ancha en cifras de 7 dígitos. |

---

## 3. Contraste

**Cómo se ha calculado.** Los acentos y el rojo de error, de forma **exacta**: OKLCH → OKLab → sRGB lineal → luminancia relativa WCAG. Los neutros teñidos (croma ≤ 0,05), con **Y ≈ L³**, que es exacto en los grises (OKLab está hecho así) y se desvía menos de un 2 % con croma ≤ 0,03 (comprobado a mano con el fondo de B en verde: 0,920 frente a 0,913). Ratio = (Y₁ + 0,05) / (Y₂ + 0,05). La tabla de cada maqueta mide lo mismo en tu navegador: puede diferir en una o dos centésimas por el redondeo a 8 bits.

Luminancia de los acentos: claro, verde 0,134, rosa 0,110, azul 0,121; oscuro, verde 0,502, rosa 0,447, azul 0,473. Error: 0,110 en claro y 0,450 en oscuro.

Los pares neutros no dependen del tema (mismo L en los tres), así que llevan un solo valor por modo. Los del acento llevan tres: **verde / rosa / azul**.

### A · Libreta

| Par | Claro | Oscuro |
|---|---|---|
| Texto / fondo | 17,34 | 16,04 |
| Texto / superficie | 16,12 | 14,52 |
| Secundario / fondo | 6,83 | 8,90 |
| Secundario / superficie | 6,35 | 8,06 |
| Acento (ingresos) / fondo | 5,46 / 6,29 / 5,88 | 10,04 / 9,05 / 9,53 |
| Acento / superficie | 5,07 / 5,85 / 5,46 | 9,09 / 8,19 / 8,63 |
| Botón: texto / acento | 5,54 / 6,38 / 5,96 | 9,88 / 8,90 / 9,37 |
| Error / fondo | 6,27 | 9,11 |

### B · Hucha

| Par | Claro | Oscuro |
|---|---|---|
| Texto / fondo | 14,03 | 16,44 |
| Texto / superficie | 15,77 | 14,24 |
| Texto / superficie 2 | 12,63 | 11,71 |
| Secundario / fondo | 6,81 | 9,55 |
| Secundario / superficie 2 | 6,13 | 6,81 |
| Acento (ingresos) / superficie | 5,62 / 6,47 / 6,05 | 8,40 / 7,57 / 7,98 |
| Acento (enlaces) / fondo | 5,00 / 5,76 / 5,38 | 9,70 / 8,74 / 9,21 |
| Botón y chip: texto / acento | 5,62 / 6,47 / 6,05 | 9,51 / 8,56 / 9,02 |
| Error / superficie | 6,45 | 7,62 |
| *(no se usa)* Acento / superficie 2 | **4,50** / 5,18 / 4,84 | 6,91 / 6,23 / 6,56 |

### C · Cuadro

| Par | Claro | Oscuro |
|---|---|---|
| Texto / fondo | 15,80 | 18,44 |
| Texto / baldosa | 18,85 | 16,60 |
| Secundario / baldosa | 8,34 | 8,14 |
| Secundario / campo (superficie 2) | 7,64 | 6,98 |
| Acento (ingresos) / baldosa | 5,62 / 6,47 / 6,05 | 9,51 / 8,56 / 9,02 |
| Botón y baldosa destacada: texto / acento | 5,62 / 6,47 / 6,05 | 10,04 / 9,05 / 9,53 |
| Error / baldosa | 6,45 | 8,62 |
| *(no se usa)* Acento / fondo | **4,71** / 5,42 / 5,07 | 10,57 / 9,52 / 10,03 |

### Pares por debajo de 4,5:1 o al límite

- **Ninguno de los pares que se usan baja de 4,5:1** en ningún tema ni modo. El mínimo real es **5,00:1** (B, enlace en verde claro sobre el fondo) y el siguiente **5,07:1** (A, ingresos en verde claro sobre la superficie).
- **B, acento sobre `superficie-2` en verde claro: 4,50:1**, justo en el límite y, con el croma real del neutro, podría quedar por debajo. Por eso es una **regla de la dirección B**: el acento nunca es texto sobre `superficie-2` (los chips seleccionados llevan el acento de **fondo** y `--sobre-acento` encima).
- **C, acento sobre el fondo en verde claro: 4,71:1**, pasa pero sin margen. **Regla de C**: el acento como texto solo dentro de baldosas.
- El verde claro es siempre el acento más justo (luminancia 0,134). Si se quiere más margen en cualquier dirección, bajar su luminosidad de 50 % a 48 % lo sube unas tres décimas en todos sus pares.
- Fuera de la tabla: el distintivo de staging ≈ 10:1 en los dos modos; la línea de la tasa sobre la baldosa del acento (C) y las barras son elementos gráficos (WCAG 1.4.11 pide 3:1) y van por encima.

---

## 4. Recomendación

**B · Hucha**, con dos ajustes: chips solo para las **4 categorías más usadas** más "Otras…" (que abre el `<select>` de hoy, con las de su tipo: 12 de gasto o 5 de ingreso), y **sin fuente propia** al principio (`ui-rounded` en Apple y la del sistema en el resto). Es la única de las tres pensada de verdad para el pulgar: el registro en 5 segundos queda en importe, un chip y Registrar, sin abrir ningún desplegable, y es también la que más deja ver el tema en toda la app. Además, todos sus pares en uso pasan de 5:1. A cambio, es la de más esfuerzo: los tests del formulario y de la lista hay que reescribirlos. Si se prefiere bajar ese riesgo, **A** es la alternativa segura: más margen de contraste, casi sin tocar el marcado ni los tests.

Idea que vale para cualquiera: la baldosa **"Hoy puedes gastar"** de C en Inicio (una lectura más de `/v1/informes/proyeccion` por carga).

### DECISIONES DEL USUARIO pendientes

1. **Dirección:** A, B o C (o B con algo de otra).
2. **Fuente** (sobre todo si eliges B):
   - Solo del sistema (0 KB).
   - O una redondeada libre en `woff2` propio, con el mismo carácter en Android a cambio de unas decenas de KB y un `@font-face` en `estilos.css`, compatible con `font-src 'self'`.
   - **Recomiendo** empezar sin ella y decidirlo viendo staging en un Android.
3. **"Hoy puedes gastar" en Inicio:** sí (una llamada más por carga) o no (se queda en Resumen).
