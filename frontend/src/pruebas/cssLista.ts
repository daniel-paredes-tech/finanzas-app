// Comprobaciones de `estilos.css` para la lista del mes y las baldosas de Inicio (mejora 03,
// plan 3.1 y 4.5, tanda 5). Funciones puras que se prueban con CSS de ejemplo en `estilos.test.ts`.
import { contieneClase } from "./estructuraCss";
import { type Declaracion, declaraciones, quitarComentarios } from "./cssTexto";

function reglas(css: string): Declaracion[] {
  return declaraciones(quitarComentarios(css));
}

const selectorDe = (d: Declaracion) => d.contexto[d.contexto.length - 1] ?? "";

/** Parte un selector por las comas de primer nivel (las de `:is(a, b)` no cuentan). */
export function partesDeSelector(selector: string): string[] {
  const partes: string[] = [];
  let profundidad = 0;
  let inicio = 0;
  for (let i = 0; i < selector.length; i++) {
    const c = selector[i];
    if (c === "(" || c === "[") profundidad++;
    else if (c === ")" || c === "]") profundidad--;
    else if (c === "," && profundidad === 0) {
      partes.push(selector.slice(inicio, i).trim());
      inicio = i + 1;
    }
  }
  partes.push(selector.slice(inicio).trim());
  return partes.filter((p) => p !== "");
}

/** El último selector compuesto de una parte (lo que realmente recibe el estilo): `a .b > li.c` → `li.c`. */
export function ultimoCompuesto(parte: string): string {
  let profundidad = 0;
  let inicio = 0;
  for (let i = 0; i < parte.length; i++) {
    const c = parte[i];
    if (c === "(" || c === "[") profundidad++;
    else if (c === ")" || c === "]") profundidad--;
    else if (profundidad === 0 && c !== undefined && /[\s>+~]/.test(c)) inicio = i + 1;
  }
  return parte.slice(inicio);
}

/**
 * Las declaraciones `color` de los selectores que nombran `.movimientos`, `.ingreso` y `.importe`
 * a la vez (el importe de un ingreso en la lista del mes), con su valor.
 */
export function coloresDelImporteDeIngreso(css: string): { regla: string; valor: string }[] {
  return reglas(css)
    .filter((d) => d.propiedad === "color")
    .filter((d) =>
      partesDeSelector(selectorDe(d)).some(
        (s) => contieneClase(s, "movimientos") && contieneClase(s, "ingreso") && contieneClase(s, "importe"),
      ),
    )
    .map((d) => ({ regla: `${d.contexto.join(" > ")} { color: ${d.valor} }`, valor: d.valor }));
}

/**
 * Una fila de la lista es lo que recibe el estilo cuando el último compuesto del selector es `li`,
 * `.ingreso` o `.gasto` (dentro de `.movimientos`) o la propia `.movimientos` (que pintaría todas).
 */
function apuntaALasFilas(parte: string): boolean {
  if (!contieneClase(parte, "movimientos") && !/(^|[\s>+~])li(?![\w-])/.test(parte)) return false;
  const ultimo = ultimoCompuesto(parte);
  if (/^li(?![\w-])/.test(ultimo)) return contieneClase(parte, "movimientos");
  if (contieneClase(ultimo, "movimientos")) return true;
  return (contieneClase(ultimo, "ingreso") || contieneClase(ultimo, "gasto")) && contieneClase(parte, "movimientos");
}

/**
 * Regla de uso 3.1: el acento como texto no está permitido sobre `--superficie-2`. Si las filas de
 * la lista (`.movimientos li`, `.ingreso`, `.gasto` o la propia `.movimientos`) tuvieran fondo
 * `--superficie-2`, el importe de los ingresos no podría ir en acento. Devuelve las declaraciones
 * `background*` con `var(--superficie-2)` que alcanzan a las filas.
 */
export function fondosSuperficie2EnFilas(css: string): string[] {
  return reglas(css)
    .filter((d) => d.propiedad.startsWith("background"))
    .filter((d) => d.valor.includes("var(--superficie-2)"))
    .filter((d) => partesDeSelector(selectorDe(d)).some(apuntaALasFilas))
    .map((d) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`);
}

/** Los fondos (`background*`) que declaran los selectores que nombran `.clase`. */
export function fondosDeClase(css: string, clase: string): string[] {
  return reglas(css)
    .filter((d) => d.propiedad.startsWith("background"))
    .filter((d) => partesDeSelector(selectorDe(d)).some((s) => contieneClase(ultimoCompuesto(s), clase)))
    .map((d) => d.valor);
}
