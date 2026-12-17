// Comprobaciones de estructura de `estilos.css` (mejora 03, sección 8.2 B). Son funciones puras
// que devuelven la lista de problemas (vacía = bien), para poder probarlas con CSS de ejemplo:
// un verificador que nunca encuentra nada no protege nada.
import {
  declaraciones,
  elementosDeNivelSuperior,
  normalizarEspacios,
  quitarComentarios,
} from "./cssTexto";

/** Espacios, comas, `:` y paréntesis normalizados, para comparar preludios sin depender del formato. */
function normalizarPreludio(preludio: string): string {
  return normalizarEspacios(preludio)
    .replace(/\s*,\s*/g, ", ")
    .replace(/\s*:\s*/g, ": ")
    .replace(/\(\s+/g, "(")
    .replace(/\s+\)/g, ")");
}

export const CAPAS =["tokens", "base", "componentes", "pantallas", "ajustes"] as const;
export const SENTENCIA_DE_CAPAS = `@layer ${CAPAS.join(", ")}`;

/** B1: `true` si lo primero del archivo (sin comentarios) es la sentencia con el orden de capas. */
export function empiezaPorElOrdenDeCapas(css: string): boolean {
  const primero = elementosDeNivelSuperior(quitarComentarios(css))[0];
  return primero?.cuerpo === null && normalizarPreludio(primero.preludio) === SENTENCIA_DE_CAPAS;
}

/** B2: lo que hay fuera de los bloques `@layer <capa> { ... }` (salvo la sentencia de orden). */
export function reglasFueraDeCapas(css: string): string[] {
  const problemas: string[] = [];
  elementosDeNivelSuperior(quitarComentarios(css)).forEach((e, indice) => {
    if (e.cuerpo === null) {
      if (!(indice === 0 && normalizarPreludio(e.preludio) === SENTENCIA_DE_CAPAS)) {
        problemas.push(`${e.preludio};`);
      }
      return;
    }
    const capa = /^@layer (\S+)$/.exec(e.preludio)?.[1];
    if (capa === undefined || !(CAPAS as readonly string[]).includes(capa)) {
      problemas.push(`${e.preludio} { ... }`);
    }
  });
  return problemas;
}

/** B3: los `!important` (con o sin espacio tras el `!`). */
export function usosDeImportant(css: string): string[] {
  return [...quitarComentarios(css).matchAll(/![\s]*important/gi)].map((m) => m[0]);
}

const COLOR_LITERAL = /(?<![\w-])#[0-9a-f]{3,8}(?![\w-])|(?<![\w-])(?:rgba?|hsla?)\(/i;

/**
 * B4: declaraciones con un color hexadecimal o `rgb(`/`hsl(` fuera de la capa `tokens`.
 * (`transparent` y las palabras clave del sistema no son literales y no se miran.)
 */
export function coloresLiteralesFueraDeTokens(css: string): string[] {
  return declaraciones(quitarComentarios(css))
    .filter((d) => d.contexto[0] !== "@layer tokens")
    .filter((d) => COLOR_LITERAL.test(d.valor))
    .map((d) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`);
}

/** Un selector de un control desactivado: `button:disabled`, `input[disabled]`... */
const CONTROL_DESACTIVADO = /:disabled\b|\[disabled\]|\[aria-disabled=["']?true["']?\]/;

/**
 * Sección 3.1 (reglas de uso): ninguna `opacity` para atenuar texto; se usa `--texto-2`.
 * Única excepción: las reglas cuyo selector es de un control desactivado (WCAG los exime), y solo
 * si **todos** los selectores de la lista lo son (`.ayuda, button:disabled` no vale).
 */
export function opacityFueraDeControlesDesactivados(css: string): string[] {
  return declaraciones(quitarComentarios(css))
    .filter((d) => d.propiedad === "opacity")
    .filter((d) => {
      const selector = d.contexto[d.contexto.length - 1] ?? "";
      if (selector.startsWith("@")) return true; // `opacity` suelta dentro de un @media o @layer
      return !selector.split(",").every((parte) => CONTROL_DESACTIVADO.test(parte));
    })
    .map((d) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`);
}

/** `true` si el selector contiene la clase `.nombre` entera (`.barra` sí; `.barras` y `.barra-grafico`, no). */
export function contieneClase(selector: string, nombre: string): boolean {
  return new RegExp(`\\.${nombre}(?![\\w-])`).test(selector);
}

const PROPIEDADES_DE_DIBUJO = /^(fill|stroke)(-|$)/;

/**
 * Las declaraciones de dibujo SVG (`fill`, `stroke`, `stroke-width`...) en reglas cuyo selector
 * nombra la clase `.nombre`. La barra de navegación (`.barra`) no debe llevar ninguna: esas son de
 * las barras del gráfico de Resumen, que usan otra clase (mejora 03, tanda 3).
 */
export function dibujoSvgEnClase(css: string, nombre: string): string[] {
  return declaraciones(quitarComentarios(css))
    .filter((d) => PROPIEDADES_DE_DIBUJO.test(d.propiedad))
    .filter((d) => (d.contexto[d.contexto.length - 1] ?? "").split(",").some((s) => contieneClase(s, nombre)))
    .map((d) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`);
}

/** Los valores de `propiedad` que reciben los selectores que nombran `.nombre`, con su contexto. */
export function declaracionesDeClase(css: string, nombre: string, propiedad: string) {
  return declaraciones(quitarComentarios(css)).filter(
    (d) =>
      d.propiedad === propiedad &&
      (d.contexto[d.contexto.length - 1] ?? "").split(",").some((s) => contieneClase(s, nombre)),
  );
}

/**
 * B6 (sección 4.3): las reglas de la barra con el teclado. Una regla cuenta si está en la capa
 * `ajustes`, dentro de `@media (pointer: coarse)`, su selector lleva `:has(`, `:focus` y `.barra`,
 * y declara `display: none`. Devuelve los selectores de las que cumplen todo.
 */
export function reglasDeBarraConTeclado(css: string): string[] {
  return declaraciones(quitarComentarios(css))
    .filter((d) => d.propiedad === "display" && d.valor === "none")
    .filter((d) => d.contexto.length === 3)
    .filter((d) => d.contexto[0] === "@layer ajustes")
    .filter((d) => normalizarPreludio(d.contexto[1] ?? "") === "@media (pointer: coarse)")
    .filter((d) => (d.contexto[2] ?? "").includes(":has(") && contieneClase(d.contexto[2] ?? "", "barra"))
    // Sin `:focus` la barra desaparecería siempre; con él, solo mientras un campo tiene el foco.
    .filter((d) => /:focus(?![\w-])/.test(d.contexto[2] ?? ""))
    .map((d) => d.contexto[2] ?? "");
}

const MOVIMIENTO ="@media (prefers-reduced-motion: no-preference)";

/** B5: `transition` y `animation` (y sus variantes) fuera de `prefers-reduced-motion: no-preference`. */
export function animacionesFueraDeMovimiento(css: string): string[] {
  return declaraciones(quitarComentarios(css))
    .filter((d) => /^(transition|animation)(-|$)/.test(d.propiedad))
    .filter((d) => !d.contexto.some((c) => normalizarPreludio(c) === MOVIMIENTO))
    .map((d) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`);
}
