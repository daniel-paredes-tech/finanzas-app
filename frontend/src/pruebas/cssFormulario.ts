// Comprobaciones de `estilos.css` para el formulario rápido (mejora 03, plan 3.1, 3.2 y 4.4).
// Funciones puras que se prueban con CSS de ejemplo en `estilos.test.ts`.
import { contieneClase } from "./estructuraCss";
import { type Declaracion, declaraciones, quitarComentarios } from "./cssTexto";

function reglas(css: string): Declaracion[] {
  return declaraciones(quitarComentarios(css));
}

const selectorDe = (d: Declaracion) => d.contexto[d.contexto.length - 1] ?? "";

/** Las capas (`@layer x`) en las que alguna regla con selector `.nombre` declara algo. */
export function capasDeClase(css: string, nombre: string): string[] {
  const capas = reglas(css)
    .filter((d) => selectorDe(d).split(",").some((s) => contieneClase(s, nombre)))
    .map((d) => d.contexto[0] ?? "");
  return [...new Set(capas)];
}

/**
 * El chip (o el interruptor) elegido: reglas de la capa `componentes` cuyo selector nombra la clase
 * y `:checked`. Devuelve, por regla, el fondo y el color que declara.
 */
export function reglasDeElegido(css: string, clase: string): { selector: string; fondo: string | null; color: string | null }[] {
  const porRegla = new Map<string, Declaracion[]>();
  for (const d of reglas(css)) {
    if (d.contexto[0] !== "@layer componentes") continue;
    const partes = selectorDe(d).split(",");
    if (!partes.some((s) => contieneClase(s, clase) && s.includes(":checked"))) continue;
    const clave = d.contexto.join(" > ");
    porRegla.set(clave, [...(porRegla.get(clave) ?? []), d]);
  }
  return [...porRegla.entries()].map(([clave, ds]) => ({
    selector: clave,
    fondo: ds.find((d) => d.propiedad === "background" || d.propiedad === "background-color")?.valor ?? null,
    color: ds.find((d) => d.propiedad === "color")?.valor ?? null,
  }));
}

/** `true` si alguna regla del elegido pinta de fondo el acento y el texto con `--sobre-acento`. */
export function elegidoConAcentoDeFondo(css: string, clase: string): boolean {
  return reglasDeElegido(css, clase).some((r) => r.fondo === "var(--acento)" && r.color === "var(--sobre-acento)");
}

/**
 * Regla de uso 3.1: el acento nunca es color de **texto** sobre `--superficie-2`, que es donde
 * están los chips. Devuelve las declaraciones `color` con `var(--acento)` en selectores que
 * nombran la clase (en cualquier capa y con cualquier estado).
 */
export function acentoComoTextoEnClase(css: string, clase: string): string[] {
  return reglas(css)
    .filter((d) => d.propiedad === "color" && d.valor.includes("var(--acento)"))
    .filter((d) => selectorDe(d).split(",").some((s) => contieneClase(s, clase)))
    .map((d) => `${d.contexto.join(" > ")} { color: ${d.valor} }`);
}

const TAMANOS_DE_TOKEN: Record<string, number> = {
  "var(--t-xs)": 0.75,
  "var(--t-s)": 0.875,
  "var(--t-m)": 1,
  "var(--t-l)": 1.25,
  "var(--t-xl)": 1.6,
  "var(--t-importe)": 3.25,
};

/** El tamaño en rem de un `font-size` (un token de escala o `N rem`), o `null` si no se sabe leer. */
export function tamanoEnRem(valor: string): number | null {
  const token = TAMANOS_DE_TOKEN[valor.trim()];
  if (token !== undefined) return token;
  const rem = /^(\d*\.?\d+)rem$/.exec(valor.trim());
  if (rem?.[1] !== undefined) return Number(rem[1]);
  const px = /^(\d*\.?\d+)px$/.exec(valor.trim());
  if (px?.[1] !== undefined) return Number(px[1]) / 16;
  return null;
}

/**
 * Los `font-size` de las reglas que nombran `.clase` que bajan de 1rem, o que no se saben leer
 * (un valor raro falla: así no se cuela un tamaño pequeño con otra sintaxis).
 */
export function tamanosPorDebajoDeUnRem(css: string, clase: string): string[] {
  return reglas(css)
    .filter((d) => d.propiedad === "font-size")
    .filter((d) => selectorDe(d).split(",").some((s) => contieneClase(s, clase)))
    .filter((d) => {
      const rem = tamanoEnRem(d.valor);
      return rem === null || rem < 1;
    })
    .map((d) => `${d.contexto.join(" > ")} { font-size: ${d.valor} }`);
}

/** Los `font-size` que declara la clase (para exigir que el importe grande declare el suyo). */
export function tamanosDeClase(css: string, clase: string): string[] {
  return reglas(css)
    .filter((d) => d.propiedad === "font-size")
    .filter((d) => selectorDe(d).split(",").some((s) => contieneClase(s, clase)))
    .map((d) => d.valor);
}
