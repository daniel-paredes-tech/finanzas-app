// Comprobaciones de `estilos.css` para los ajustes finales (mejora 03, tanda 8; plan 3.1, 3.3 y
// 3.4): alto contraste (`forced-colors`), movimiento, foco visible y el aviso de la proyección.
// Funciones puras que se prueban con CSS de ejemplo en `estilosAjustes.test.ts`.
import { type Declaracion, declaraciones, normalizarEspacios, quitarComentarios } from "./cssTexto";
import { partesDeSelector } from "./cssLista";
import { CAPAS, contieneClase } from "./estructuraCss";

/** Todas las declaraciones del CSS, sin comentarios. */
function reglas(css: string): Declaracion[] {
  return declaraciones(quitarComentarios(css));
}

const selectorDe = (d: Declaracion) => d.contexto[d.contexto.length - 1] ?? "";
const textoDeRegla = (d: Declaracion) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`;

/** Cualquier `@media` que mencione `forced-colors` (también combinado con otra condición). */
export const mencionaForcedColors = (preludio: string): boolean => /^@media\b.*\bforced-colors\b/.test(preludio);

/** Exactamente `@media (forced-colors: active)`, con cualquier espaciado. */
export const esForcedColorsActivo = (preludio: string): boolean =>
  /^@media \(\s*forced-colors\s*:\s*active\s*\)$/.test(normalizarEspacios(preludio));

/** Plan 3.3: todo el alto contraste vive en la capa `ajustes`, dentro de `@media (forced-colors: active)`. */
export const enAltoContraste = (contexto: readonly string[]): boolean =>
  contexto[0] === "@layer ajustes" && contexto.some(esForcedColorsActivo);

const esMovimientoSinPreferencia = (preludio: string): boolean =>
  /^@media \(\s*prefers-reduced-motion\s*:\s*no-preference\s*\)$/.test(normalizarEspacios(preludio));

// --- forced-colors ------------------------------------------------------------------------------

/** Las declaraciones dentro de un `@media` de `forced-colors` que no están en la capa `ajustes`. */
export function forcedColorsFueraDeAjustes(css: string): string[] {
  return reglas(css)
    .filter((d) => d.contexto.some(mencionaForcedColors) && d.contexto[0] !== "@layer ajustes")
    .map(textoDeRegla);
}

/**
 * Las capas en las que una clase declara algo, sin contar lo que está en `ajustes` dentro de
 * `@media (forced-colors: active)` (que es donde deben ir sus reglas de alto contraste).
 */
export function capasDeClaseSinAltoContraste(css: string, clase: string): string[] {
  const capas = reglas(css)
    .filter((d) => partesDeSelector(selectorDe(d)).some((s) => contieneClase(s, clase)))
    .filter((d) => !enAltoContraste(d.contexto))
    .map((d) => d.contexto[0] ?? "");
  return [...new Set(capas)];
}

/** Las partes de selector que reciben `propiedad` (con un valor que cumple `valor`) en alto contraste. */
function partesEnAltoContraste(css: string, propiedades: readonly string[], valor: (v: string) => boolean): string[] {
  return reglas(css)
    .filter((d) => enAltoContraste(d.contexto) && propiedades.includes(d.propiedad) && valor(d.valor))
    .flatMap((d) => partesDeSelector(selectorDe(d)).map((s) => normalizarEspacios(s)));
}

/** `true` si en alto contraste el selector exacto lleva borde de `CanvasText` (`border` o `border-color`). */
export function bordeCanvasTextEn(css: string, selector: string): boolean {
  return partesEnAltoContraste(css, ["border", "border-color"], (v) => /\bCanvasText\b/.test(v)).includes(selector);
}

/** `true` si en alto contraste algún selector que cumple `quien` lleva `outline: 3px solid Highlight`. */
export function contornoHighlightEn(css: string, quien: (selector: string) => boolean): boolean {
  return partesEnAltoContraste(css, ["outline"], (v) => normalizarEspacios(v) === "3px solid Highlight").some(quien);
}

/** `true` si la clase recibe `propiedad: valor` en alto contraste. */
export function valorEnAltoContraste(css: string, clase: string, propiedad: string, valor: string): boolean {
  return reglas(css).some(
    (d) =>
      enAltoContraste(d.contexto) &&
      d.propiedad === propiedad &&
      d.valor === valor &&
      partesDeSelector(selectorDe(d)).some((s) => contieneClase(s, clase)),
  );
}

/** `true` si la clase declara `forced-color-adjust: none` (en cualquier capa). */
export function conservaSuColor(css: string, clase: string): boolean {
  return reglas(css).some(
    (d) =>
      d.propiedad === "forced-color-adjust" &&
      d.valor === "none" &&
      partesDeSelector(selectorDe(d)).some((s) => contieneClase(s, clase)),
  );
}

/** Plan 3.4: toda superficie lleva siempre `border: ... transparent` fuera de cualquier `@media`. */
export function conBordeTransparente(css: string, selector: string): boolean {
  return reglas(css).some(
    (d) =>
      d.propiedad === "border" &&
      /^\d*\.?\d+px solid transparent$/.test(d.valor) &&
      !d.contexto.some((c) => c.startsWith("@media")) &&
      partesDeSelector(selectorDe(d)).map(normalizarEspacios).includes(selector),
  );
}

/**
 * Toda parte de selector con `border: <ancho>px solid transparent` (una superficie que solo se ve
 * en alto contraste) debe tener su `border-color: CanvasText` en `ajustes`. Devuelve las que no.
 * Solo cuentan los bordes de verdad transparentes: un `color-mix(..., transparent)` (el borde de
 * `input`, `select` y `textarea`) lleva un color y el navegador lo fuerza solo en forced-colors.
 */
export function superficiesSinBordeEnAltoContraste(css: string): string[] {
  const conBorde = partesEnAltoContraste(css, ["border", "border-color"], (v) => /\bCanvasText\b/.test(v));
  const faltan = reglas(css)
    .filter((d) => d.propiedad === "border" && /^\d*\.?\d+px solid transparent$/.test(d.valor))
    .filter((d) => !d.contexto.some((c) => c.startsWith("@media")))
    .flatMap((d) => partesDeSelector(selectorDe(d)).map(normalizarEspacios))
    .filter((parte) => !conBorde.includes(parte));
  return [...new Set(faltan)];
}

// --- foco frente a elegido en alto contraste ------------------------------------------------------

const ESTILOS_DE_BORDE = new Set(["none", "hidden", "solid", "dashed", "dotted", "double", "groove", "ridge", "inset", "outset"]);
const GROSORES_CON_NOMBRE = new Map([
  ["thin", 1],
  ["medium", 3],
  ["thick", 5],
]);

/** Un grosor en px (`0`, `3px`, `thin`...), o `null` si no es un grosor. */
function grosorEnPx(valor: string): number | null {
  if (valor === "0") return 0;
  const m = /^(\d*\.?\d+)px$/.exec(valor);
  if (m?.[1] !== undefined) return Number(m[1]);
  return GROSORES_CON_NOMBRE.get(valor) ?? null;
}

/** El borde que resulta, solo con lo declarado en alto contraste: cada campo es `null` si no se declara. */
interface BordeEnAltoContraste {
  declarado: boolean;
  grosor: number | null;
  estilo: string | null;
  color: string | null;
}

/**
 * Lo que las reglas de alto contraste dejan en el borde de la parte de selector exacta `selector`
 * (`border`, `border-width`, `border-style` y `border-color`, en orden de archivo, la última gana).
 * `border` reinicia los tres campos: lo que no nombra vuelve a su valor inicial (grosor medium = 3px,
 * estilo none, color currentcolor). Las propiedades sueltas solo tocan su campo: lo de otras capas
 * (`.barra button { border: 0 }` está en `componentes`) NO cuenta, porque el borde de lo elegido ha
 * de declarar su grosor y su estilo, no solo el color.
 */
function bordeEnAltoContraste(css: string, selector: string): BordeEnAltoContraste {
  const borde: BordeEnAltoContraste = { declarado: false, grosor: null, estilo: null, color: null };
  for (const d of reglas(css)) {
    if (!enAltoContraste(d.contexto)) continue;
    if (!partesDeSelector(selectorDe(d)).map(normalizarEspacios).includes(selector)) continue;
    const valor = normalizarEspacios(d.valor);
    if (d.propiedad === "border") {
      borde.declarado = true;
      borde.grosor = 3;
      borde.estilo = "none";
      borde.color = "currentcolor";
      const resto: string[] = [];
      for (const ficha of valor.split(" ")) {
        if (ESTILOS_DE_BORDE.has(ficha)) borde.estilo = ficha;
        else if (grosorEnPx(ficha) !== null) borde.grosor = grosorEnPx(ficha);
        else resto.push(ficha);
      }
      if (resto.length > 0) borde.color = resto.join(" ");
    } else if (d.propiedad === "border-width") {
      borde.declarado = true;
      borde.grosor = grosorEnPx(valor);
    } else if (d.propiedad === "border-style") {
      borde.declarado = true;
      borde.estilo = valor;
    } else if (d.propiedad === "border-color") {
      borde.declarado = true;
      borde.color = valor;
    }
  }
  return borde;
}

const PROPIEDADES_DE_CONTORNO = ["outline", "outline-color", "outline-style", "outline-width"];

/**
 * En alto contraste los fondos se fuerzan, así que "lo elegido" (chip, interruptor, destino) y "el
 * foco" se distinguen solo por el trazo. Cada uno usa una propiedad distinta, para que el foco
 * (que se declara con `outline`) no pise a lo elegido cuando coinciden en el mismo elemento (la
 * baldosa actual de la hoja recibe el foco al abrirse):
 *  - cada selector de `focos` lleva `outline: <2px o más> solid CanvasText` en `ajustes`, dentro de
 *    `@media (forced-colors: active)`;
 *  - cada selector de `elegidos` lleva un BORDE `Highlight` en el mismo sitio, con grosor de 2px o
 *    más y estilo visible declarados (`border`, o `border-width`, `border-style` y `border-color`:
 *    un `border-color` a secas no basta si la regla de otra capa dejó `border: 0`);
 *  - lo elegido no declara `outline` (ni `outline-color`, `-style` o `-width`) en alto contraste.
 * Devuelve lo que falla.
 */
export function problemasDeFocoFrenteAElegido(css: string, focos: readonly string[], elegidos: readonly string[]): string[] {
  const contornos = reglas(css).filter((d) => enAltoContraste(d.contexto) && d.propiedad === "outline");
  const partes = (d: Declaracion) => partesDeSelector(selectorDe(d)).map(normalizarEspacios);

  const problemas: string[] = [];
  for (const foco of focos) {
    const contorno = contornos.filter((d) => partes(d).includes(foco)).at(-1);
    const m = /^(\d*\.?\d+)px solid CanvasText$/.exec(contorno?.valor ?? "");
    if (contorno === undefined) problemas.push(`${foco}: falta \`outline: 3px solid CanvasText\` en alto contraste`);
    else if (m?.[1] === undefined) problemas.push(`${foco}: el contorno debe ser \`Npx solid CanvasText\` y es \`${contorno.valor}\``);
    else if (Number(m[1]) < 2) problemas.push(`${foco}: contorno demasiado fino (${m[1]}px): al menos 2px`);
  }
  for (const elegido of elegidos) {
    const borde = bordeEnAltoContraste(css, elegido);
    if (!borde.declarado) {
      problemas.push(`${elegido} (elegido): falta \`border: 3px solid Highlight\` en alto contraste`);
    } else {
      if (borde.color !== "Highlight") problemas.push(`${elegido} (elegido): el borde debe ser Highlight y es \`${borde.color ?? "sin color"}\``);
      if (borde.grosor === null) problemas.push(`${elegido} (elegido): el borde no declara grosor`);
      else if (borde.grosor < 2) problemas.push(`${elegido} (elegido): borde demasiado fino (${String(borde.grosor)}px): al menos 2px`);
      if (borde.estilo === null) problemas.push(`${elegido} (elegido): el borde no declara estilo`);
      else if (borde.estilo === "none" || borde.estilo === "hidden") problemas.push(`${elegido} (elegido): el borde no se ve (estilo ${borde.estilo})`);
    }
    const conContorno = reglas(css).filter(
      (d) => enAltoContraste(d.contexto) && PROPIEDADES_DE_CONTORNO.includes(d.propiedad) && partes(d).includes(elegido),
    );
    if (conContorno.length > 0) problemas.push(`${elegido} (elegido): declara \`outline\` en alto contraste: el foco lo pisaría; lo elegido va por borde`);
  }
  return problemas;
}

// --- tamaño de la letra --------------------------------------------------------------------------

/**
 * El `font-size` que gana para un elemento que lleva todas las `clases` (reglas de una sola clase,
 * fuera de `@media`): la de la capa posterior y, a igualdad de capa, la última del archivo.
 */
export function tamanoDeLetraQueGana(css: string, clases: readonly string[]): string | null {
  const nombres = new Set(clases.map((c) => `.${c}`));
  const candidatas = reglas(css)
    .map((d, orden) => ({ d, orden }))
    .filter(({ d }) => d.propiedad === "font-size" && !d.contexto.some((c) => c.startsWith("@media")))
    .filter(({ d }) => partesDeSelector(selectorDe(d)).some((p) => nombres.has(normalizarEspacios(p))))
    .map(({ d, orden }) => ({ d, orden, capa: (CAPAS as readonly string[]).indexOf((d.contexto[0] ?? "").replace("@layer ", "")) }));
  candidatas.sort((a, b) => a.capa - b.capa || a.orden - b.orden);
  return candidatas.at(-1)?.d.valor ?? null;
}

// --- movimiento ---------------------------------------------------------------------------------

/** Los `@keyframes` (por nombre) que no están dentro de `@media (prefers-reduced-motion: no-preference)`. */
export function keyframesFueraDeMovimiento(css: string): string[] {
  const nombres = reglas(css)
    .map((d) => d.contexto)
    .filter((contexto) => contexto.some((c) => c.startsWith("@keyframes")))
    .filter((contexto) => !contexto.some(esMovimientoSinPreferencia))
    .map((contexto) => contexto.find((c) => c.startsWith("@keyframes")) ?? "");
  return [...new Set(nombres)];
}

// --- foco visible -------------------------------------------------------------------------------

/**
 * Plan 3.2 y regla de foco: en `base` existe `:focus-visible` con un `outline` visible (estilo no
 * `none`, de al menos 2px) cuyo color sale de un token (`var(--acento)`). Devuelve lo que falla.
 */
export function problemasDelFocoVisible(css: string): string[] {
  const reglaDeFoco = reglas(css).filter(
    (d) => d.propiedad === "outline" && d.contexto.length === 2 && d.contexto[0] === "@layer base" && d.contexto[1] === ":focus-visible",
  );
  const ultima = reglaDeFoco[reglaDeFoco.length - 1];
  if (ultima === undefined) return ["falta `:focus-visible { outline: ... }` en la capa base"];
  const m = /^(\d*\.?\d+)px (solid|dashed|dotted|double) var\(--[\w-]+\)$/.exec(ultima.valor);
  if (m?.[1] === undefined) return [`outline ilegible o sin token de color: ${ultima.valor}`];
  return Number(m[1]) >= 2 ? [] : [`outline demasiado fino (${m[1]}px): al menos 2px`];
}

/** Los selectores de las reglas que quitan el `outline` (`none`, `0`, `hidden`, estilo `none`, ancho 0). */
export function selectoresQueQuitanElOutline(css: string): string[] {
  return reglas(css)
    .filter(
      (d) =>
        (d.propiedad === "outline" && /^(none|hidden|0(px|rem)?)(\s|$)/.test(d.valor)) ||
        (d.propiedad === "outline-style" && /^(none|hidden)$/.test(d.valor)) ||
        (d.propiedad === "outline-width" && /^0(px|rem)?$/.test(d.valor)),
    )
    .map((d) => normalizarEspacios(selectorDe(d)));
}

// --- aviso de la proyección ---------------------------------------------------------------------

/**
 * El color que gana para `.aviso` dentro de `.proyeccion`: entre las reglas `.aviso` y
 * `.proyeccion .aviso` (o `.tarjeta.proyeccion .aviso`), la de la capa posterior y, a igualdad de
 * capa, la última del archivo. `null` si ninguna lo declara.
 */
export function colorDelAvisoEnProyeccion(css: string): string | null {
  const candidatas = reglas(css)
    .map((d, orden) => ({ d, orden }))
    .filter(({ d }) => d.propiedad === "color")
    .filter(({ d }) =>
      partesDeSelector(selectorDe(d)).some((s) => {
        const compuestos = normalizarEspacios(s).split(" ");
        const ultimo = compuestos[compuestos.length - 1] ?? "";
        if (!contieneClase(ultimo, "aviso") || ultimo.replace(/\.aviso(?![\w-])/, "") !== "") return false;
        return compuestos.length === 1 || compuestos.slice(0, -1).every((c) => contieneClase(c, "proyeccion"));
      }),
    )
    .map(({ d, orden }) => ({ d, capa: CAPAS.indexOf((d.contexto[0] ?? "").replace("@layer ", "") as (typeof CAPAS)[number]), orden }));
  candidatas.sort((a, b) => a.capa - b.capa || a.orden - b.orden);
  return candidatas[candidatas.length - 1]?.d.valor ?? null;
}
