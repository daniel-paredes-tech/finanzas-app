// Comprobaciones de `estilos.css` para las rejillas y el relleno de la hoja (mejora 03, ronda de
// correcciones tras el revisor). Funciones puras que se prueban con CSS de ejemplo en
// `estilosCorrecciones.test.ts`.
//
// El problema de fondo: una pista `auto` o `1fr` a secas tiene un mínimo igual al ancho propio de su
// contenido (`min-content`), así que un hijo ancho (el importe de 52 px, un `<svg>` al 100 %, una
// palabra larga) ensancha la rejilla y, con ella, la página del móvil. `minmax(0, 1fr)` deja que la
// pista encoja por debajo de ese ancho.
import { partesDeSelector, ultimoCompuesto } from "./cssLista";
import { type Declaracion, declaraciones, normalizarEspacios, quitarComentarios } from "./cssTexto";
import { contieneClase } from "./estructuraCss";

function reglas(css: string): Declaracion[] {
  return declaraciones(quitarComentarios(css));
}

const selectorDe = (d: Declaracion) => d.contexto[d.contexto.length - 1] ?? "";
const textoDeRegla = (d: Declaracion) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`;

/** Parte `a minmax(1fr, 2px) repeat(2, b c)` por los espacios de primer nivel (no los de dentro de paréntesis). */
function separarPistas(valor: string): string[] {
  const pistas: string[] = [];
  let profundidad = 0;
  let inicio = 0;
  for (let i = 0; i < valor.length; i++) {
    const c = valor[i];
    if (c === "(") profundidad++;
    else if (c === ")") profundidad--;
    else if (c === " " && profundidad === 0) {
      pistas.push(valor.slice(inicio, i));
      inicio = i + 1;
    }
  }
  pistas.push(valor.slice(inicio));
  return pistas.filter((p) => p !== "");
}

/** Los dos argumentos de `minmax(min, max)`, o `null` si la pista no es un `minmax()`. */
function argumentosDeMinmax(pista: string): [string, string] | null {
  const m = /^minmax\((.*)\)$/.exec(pista);
  if (m?.[1] === undefined) return null;
  let profundidad = 0;
  for (let i = 0; i < m[1].length; i++) {
    const c = m[1][i];
    if (c === "(") profundidad++;
    else if (c === ")") profundidad--;
    else if (c === "," && profundidad === 0) return [m[1].slice(0, i).trim(), m[1].slice(i + 1).trim()];
  }
  return null;
}

/**
 * Las pistas de una plantilla de columnas, con `repeat(N, ...)` desplegado (`N` entero) y con
 * `repeat(auto-fill|auto-fit, ...)` una sola vez. Los nombres de línea (`[a]`) no cuentan.
 */
export function pistasDeColumnas(valor: string): string[] {
  const resultado: string[] = [];
  for (const pista of separarPistas(normalizarEspacios(valor.replace(/\[[^\]]*\]/g, " ")))) {
    const rep = /^repeat\(\s*([^,]+?)\s*,\s*(.*)\)$/.exec(pista);
    if (rep?.[1] === undefined || rep[2] === undefined) {
      resultado.push(pista);
      continue;
    }
    const veces = /^\d+$/.test(rep[1]) ? Number(rep[1]) : 1;
    const dentro = pistasDeColumnas(rep[2]);
    for (let i = 0; i < veces; i++) resultado.push(...dentro);
  }
  return resultado;
}

/** `true` si el primer argumento de `minmax()` deja encoger la pista (`0` o `min(..., 100%)`). */
function minimoFlexible(minimo: string): boolean {
  const limpio = normalizarEspacios(minimo);
  return /^0(px|rem)?$/.test(limpio) || /^min\(.*\b100%\s*\)$/.test(limpio) || /^min\(\s*100%\s*,.*\)$/.test(limpio);
}

/**
 * Las pistas que pueden ensanchar la rejilla: una `fr` a secas (`1fr`, `2fr`) o un `minmax()` cuyo
 * mínimo es `auto`, `min-content` o `max-content`. Un `auto` a secas solo cuenta cuando es la única
 * pista (el caso de un `form` sin plantilla: una columna `auto` que no encoge); en una plantilla con
 * varias pistas, un `auto` es una columna de etiqueta o de botón que mide lo que mide su texto.
 */
export function pistasQueEnsanchan(valor: string): string[] {
  const pistas = pistasDeColumnas(valor);
  return pistas.filter((pista) => {
    if (/^\d*\.?\d+fr$/.test(pista)) return true;
    const minmax = argumentosDeMinmax(pista);
    if (minmax !== null) return /^(auto|min-content|max-content)$/.test(minmax[0]);
    return pista === "auto" && pistas.length === 1;
  });
}

/** Las pistas que NO son un `minmax()` con un mínimo flexible (para la hoja "Más", donde se exige en todas). */
export function pistasSinMinimoFlexible(valor: string): string[] {
  return pistasDeColumnas(valor).filter((pista) => {
    const minmax = argumentosDeMinmax(pista);
    return minmax === null || !minimoFlexible(minmax[0]);
  });
}

/** Un selector de formulario: la etiqueta `form` (sola o con clase) o una de las clases que se sabe que son `<form>`. */
function esDeFormulario(parte: string, clasesDeForm: readonly string[]): boolean {
  const ultimo = ultimoCompuesto(parte);
  return /^form(?![\w-])/.test(ultimo) || clasesDeForm.some((clase) => contieneClase(ultimo, clase));
}

/** Una parte de selector que cuelga de un `<form>`: empieza por `form` (`form details[open]`) o lleva una de sus clases. */
function cuelgaDeFormulario(parte: string, clasesDeForm: readonly string[]): boolean {
  const compuestos = normalizarEspacios(parte).split(" ");
  return /^form(?![\w-])/.test(compuestos[0] ?? "") || compuestos.some((c) => clasesDeForm.some((clase) => contieneClase(c, clase)));
}

/**
 * Las partes de selector de un formulario que declaran `display: grid` y NO tienen su propia
 * `grid-template-columns` (en ninguna regla de ese mismo selector): una rejilla sin columnas
 * explícitas tiene una columna `auto` implícita, que no encoge por debajo del ancho de su contenido.
 */
function rejillasImplicitasDeForm(css: string, clasesDeForm: readonly string[]): string[] {
  const todas = reglas(css);
  const partes = (d: Declaracion) => partesDeSelector(selectorDe(d)).map(normalizarEspacios);
  const conColumnas = new Set(
    todas.filter((d) => d.propiedad === "grid-template-columns" || d.propiedad === "grid-template").flatMap(partes),
  );
  const mensajes = todas
    .filter((d) => d.propiedad === "display" && /^(inline-)?grid$/.test(normalizarEspacios(d.valor)))
    .flatMap((d) =>
      partes(d)
        .filter((p) => cuelgaDeFormulario(p, clasesDeForm) && !conColumnas.has(p))
        .map((p) => `${d.contexto.slice(0, -1).concat(p).join(" > ")} { display: ${d.valor} }  (sin grid-template-columns: columna auto implícita; usa minmax(0, 1fr))`),
    );
  return [...new Set(mensajes)];
}

/**
 * Lo que puede ensanchar la rejilla de un formulario, con la regla y las pistas:
 *  - las declaraciones `grid-template-columns` de un `<form>` (selector `form`, `form.x`, `... form`
 *    o una de `clasesDeForm`) con alguna pista que ensancha (`1fr`, `auto`, `minmax(auto, ...)`);
 *  - las rejillas SIN columnas explícitas (`display: grid` y ninguna `grid-template-columns`) en un
 *    selector que empieza por `form` (`form details[open]`) o lleva una clase de `clasesDeForm`.
 */
export function rejillasDeFormQueEnsanchan(css: string, clasesDeForm: readonly string[] = []): string[] {
  const conPistas = reglas(css)
    .filter((d) => d.propiedad === "grid-template-columns")
    .filter((d) => partesDeSelector(selectorDe(d)).some((p) => esDeFormulario(p, clasesDeForm)))
    .filter((d) => pistasQueEnsanchan(d.valor).length > 0)
    .map((d) => `${textoDeRegla(d)}  (pistas: ${pistasQueEnsanchan(d.valor).join(", ")})`);
  return [...conPistas, ...rejillasImplicitasDeForm(css, clasesDeForm)];
}

/** La plantilla de columnas de las reglas cuyo selector es exactamente `selector` (sin media), en la capa dada. */
export function plantillaDeColumnasEn(css: string, capa: string, selector: string): string | null {
  const candidatas = reglas(css).filter(
    (d) =>
      d.propiedad === "grid-template-columns" &&
      d.contexto.length === 2 &&
      d.contexto[0] === `@layer ${capa}` &&
      partesDeSelector(selectorDe(d)).map(normalizarEspacios).includes(selector),
  );
  return candidatas[candidatas.length - 1]?.valor ?? null;
}

/**
 * Las columnas de `.hoja-mas ul` (en cualquier capa y fuera de @media). Devuelve las plantillas
 * declaradas, de la primera a la última: la que gana es la última.
 */
export function plantillasDeLaHoja(css: string): string[] {
  return reglas(css)
    .filter((d) => d.propiedad === "grid-template-columns")
    .filter((d) => !d.contexto.some((c) => c.startsWith("@media")))
    .filter((d) =>
      partesDeSelector(selectorDe(d)).some((p) => contieneClase(p, "hoja-mas") && /(^|[\s>])ul(?![\w-])$/.test(p)),
    )
    .map((d) => d.valor);
}

const CORTA_PALABRAS = /^(anywhere|break-word)$/;

/**
 * `true` si las baldosas de la hoja (`.hoja-mas button`, o el `li` que las contiene) pueden cortar
 * palabras: `overflow-wrap` (o su alias `word-wrap`) en `anywhere` o `break-word`.
 */
export function baldosasDeLaHojaCortanPalabras(css: string): boolean {
  return reglas(css).some(
    (d) =>
      (d.propiedad === "overflow-wrap" || d.propiedad === "word-wrap") &&
      CORTA_PALABRAS.test(d.valor) &&
      partesDeSelector(selectorDe(d)).some((p) => contieneClase(p, "hoja-mas") && /^(button|li)(?![\w-])/.test(ultimoCompuesto(p))),
  );
}

// --- relleno de la hoja ------------------------------------------------------------------------

/** Una longitud nula: `0`, `0px`, `0rem`. */
const esCero = (valor: string) => /^0(px|rem|em)?$/.test(normalizarEspacios(valor));

/** El `padding` de las reglas cuyo selector es exactamente `selector` (sin pseudo), en orden de archivo. */
function rellenosDe(css: string, selector: string): string[] {
  return reglas(css)
    .filter((d) => d.propiedad === "padding" && !d.contexto.some((c) => c.startsWith("@media")))
    .filter((d) => partesDeSelector(selectorDe(d)).map(normalizarEspacios).includes(selector))
    .map((d) => d.valor);
}

/**
 * El `<dialog>` de la hoja no lleva relleno propio (el toque en el relleno cerraría la hoja, porque
 * llega con el `<dialog>` como destino): `.hoja-mas` declara `padding: 0` (pisa al de `dialog` en
 * `base`) y el relleno vive en `.<clase interior>`. Devuelve lo que falla.
 */
export function problemasDelRellenoDeLaHoja(css: string, claseInterior: string): string[] {
  const problemas: string[] = [];
  const propios = rellenosDe(css, ".hoja-mas");
  const ultimo = propios[propios.length - 1];
  if (ultimo === undefined) problemas.push("`.hoja-mas` no declara `padding`: heredaría el relleno del `dialog` de base");
  else if (!esCero(ultimo)) problemas.push(`\`.hoja-mas\` lleva relleno (${ultimo}): debe ser 0`);
  const interiores = rellenosDe(css, `.${claseInterior}`);
  const interior = interiores[interiores.length - 1];
  if (interior === undefined) problemas.push(`\`.${claseInterior}\` no declara \`padding\``);
  else if (esCero(interior)) problemas.push(`\`.${claseInterior}\` no lleva relleno (${interior})`);
  return problemas;
}
