// Lector de los tokens de color de `estilos.css` (mejora 03, sección 3.1, "Gramática obligatoria
// de los tokens"). Lee el CSS como texto y calcula cada token con `color.ts`. Si encuentra algo
// que no sabe leer, **lanza**: así la gramática no se puede romper sin que el test lo note.
import { type Oklch, mezclarOklch, oklch, TRANSPARENTE } from "./color";
import {
  cuerposDeCapa,
  declaraciones,
  normalizarEspacios,
  quitarComentarios,
  sinBloquesArroba,
} from "./cssTexto";

export type Modo = "claro" | "oscuro";

export const TEMAS = ["verde", "rosa", "azul"] as const;
export type NombreTema = (typeof TEMAS)[number];

export interface ParametrosTema {
  readonly h: number;
  readonly caClaro: number;
  readonly caOscuro: number;
}

/** El selector exacto de la regla de parámetros de cada tema (sección 3.1). */
export const SELECTOR_DE_TEMA: Record<NombreTema, string> = {
  verde: ":root, .muestra-verde",
  rosa: ':root[data-tema="rosa"], .muestra-rosa',
  azul: ':root[data-tema="azul"], .muestra-azul',
};

const PARAMETROS = new Set(["--h", "--ca-claro", "--ca-oscuro"]);

function numero(texto: string, contexto: string): number {
  if (!/^-?(\d+\.?\d*|\.\d+)$/.test(texto)) {
    throw new Error(`Esperaba un número y encontré "${texto}" (${contexto})`);
  }
  return Number(texto);
}

function parametroDe(cuerpo: string, nombre: string, selector: string): number {
  const m = new RegExp(`${nombre}\\s*:\\s*([^;]+);`).exec(cuerpo);
  if (m?.[1] === undefined) {
    throw new Error(`Falta ${nombre} en la regla "${selector}"`);
  }
  return numero(m[1].trim(), `${nombre} en "${selector}"`);
}

function escaparRegex(texto: string): string {
  return texto.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Los parámetros de los tres temas, de reglas con el selector exacto de la sección 3.1. */
export function leerTemas(css: string): Record<NombreTema, ParametrosTema> {
  const capa = cuerposDeCapa(quitarComentarios(css), "tokens").join("\n");
  const resultado = {} as Record<NombreTema, ParametrosTema>;
  for (const tema of TEMAS) {
    const selector = SELECTOR_DE_TEMA[tema];
    const patron = new RegExp(
      `(?:^|[}\\s])${escaparRegex(selector).replace(/, /g, ",\\s*")}\\s*\\{([^{}]*)\\}`,
    );
    const m = patron.exec(capa);
    if (m?.[1] === undefined) {
      throw new Error(`No encuentro la regla de parámetros "${selector}" en la capa tokens`);
    }
    resultado[tema] = {
      h: parametroDe(m[1], "--h", selector),
      caClaro: parametroDe(m[1], "--ca-claro", selector),
      caOscuro: parametroDe(m[1], "--ca-oscuro", selector),
    };
  }
  return resultado;
}

/** Parte `a, b, c` por las comas que no están dentro de paréntesis. */
function partirPorComas(texto: string): string[] {
  const partes: string[] = [];
  let profundidad = 0;
  let inicio = 0;
  for (let i = 0; i < texto.length; i++) {
    const ch = texto[i];
    if (ch === "(") profundidad++;
    else if (ch === ")") profundidad--;
    else if (ch === "," && profundidad === 0) {
      partes.push(texto.slice(inicio, i).trim());
      inicio = i + 1;
    }
  }
  partes.push(texto.slice(inicio).trim());
  return partes;
}

function contenidoDeFuncion(expr: string, nombre: string): string | null {
  if (!expr.startsWith(`${nombre}(`) || !expr.endsWith(")")) return null;
  return expr.slice(nombre.length + 1, -1);
}

interface Contexto {
  readonly declaraciones: ReadonlyMap<string, string>;
  readonly modo: Modo;
  readonly tema: ParametrosTema;
  readonly pila: readonly string[];
}

function valorNumerico(texto: string, ctx: Contexto, que: string): number {
  const v = /^var\(\s*(--[\w-]+)\s*\)$/.exec(texto);
  if (v?.[1] === undefined) return numero(texto, que);
  switch (v[1]) {
    case "--h":
      return ctx.tema.h;
    case "--ca-claro":
      return ctx.tema.caClaro;
    case "--ca-oscuro":
      return ctx.tema.caOscuro;
    default:
      throw new Error(`En ${que} solo se admiten var(--h), var(--ca-claro) o var(--ca-oscuro): ${texto}`);
  }
}

function evaluar(expresion: string, ctx: Contexto): Oklch {
  const expr = normalizarEspacios(expresion);

  if (expr === "transparent") return TRANSPARENTE;

  const alias = /^var\(\s*(--[\w-]+)\s*\)$/.exec(expr);
  if (alias?.[1] !== undefined) {
    const nombre = alias[1];
    if (ctx.pila.includes(nombre)) {
      throw new Error(`Alias circular: ${[...ctx.pila, nombre].join(" -> ")}`);
    }
    const valor = ctx.declaraciones.get(nombre);
    if (valor === undefined) throw new Error(`Token sin declarar: ${nombre}`);
    return evaluar(valor, { ...ctx, pila: [...ctx.pila, nombre] });
  }

  const luz = contenidoDeFuncion(expr, "light-dark");
  if (luz !== null) {
    const partes = partirPorComas(luz);
    const [claro, oscuro] = partes;
    if (partes.length !== 2 || claro === undefined || oscuro === undefined) {
      throw new Error(`light-dark() pide exactamente dos valores: ${expr}`);
    }
    return evaluar(ctx.modo === "claro" ? claro : oscuro, ctx);
  }

  const mezcla = contenidoDeFuncion(expr, "color-mix");
  if (mezcla !== null) {
    const partes = partirPorComas(mezcla);
    const [espacio, primero, segundo] = partes;
    if (
      partes.length !== 3 ||
      espacio === undefined ||
      primero === undefined ||
      segundo === undefined ||
      normalizarEspacios(espacio) !== "in oklch"
    ) {
      throw new Error(`Solo se admite color-mix(in oklch, var(--a) P%, var(--b)): ${expr}`);
    }
    const a = /^(.*\S)\s+(\d+(?:\.\d+)?)%$/.exec(primero);
    if (a?.[1] === undefined || a[2] === undefined) {
      throw new Error(`El primer color de color-mix() lleva un porcentaje (P%): ${expr}`);
    }
    if (/\d%$/.test(segundo)) {
      throw new Error(`El segundo color de color-mix() va sin porcentaje: ${expr}`);
    }
    return mezclarOklch(evaluar(a[1], ctx), evaluar(segundo, ctx), Number(a[2]));
  }

  const lch = contenidoDeFuncion(expr, "oklch");
  if (lch !== null) {
    const m = /^([\d.]+)%\s+(\S+)\s+(\S+?)(?:\s*\/\s*([\d.]+))?$/.exec(lch.trim());
    if (m?.[1] === undefined || m[2] === undefined || m[3] === undefined) {
      throw new Error(`oklch() debe ser "oklch(L% C H)": ${expr}`);
    }
    return oklch(
      numero(m[1], expr) / 100,
      valorNumerico(m[2], ctx, "el croma"),
      valorNumerico(m[3], ctx, "el tono"),
      m[4] === undefined ? 1 : numero(m[4], expr),
    );
  }

  throw new Error(`No sé leer este valor de color: "${expr}"`);
}

export interface Estilos {
  readonly temas: Record<NombreTema, ParametrosTema>;
  /** `true` si el token está declarado en la capa `tokens`. */
  existe(nombre: string): boolean;
  /**
   * El color del token en ese tema y modo. Con `contrasteAlto` aplica antes lo que cambia
   * `@media (prefers-contrast: more)`. Lanza si no sabe leerlo.
   */
  color(nombre: string, tema: NombreTema, modo: Modo, opciones?: { contrasteAlto?: boolean }): Oklch;
}

function recogerDeclaraciones(texto: string): Map<string, string> {
  const mapa = new Map<string, string>();
  for (const d of declaraciones(`x{${texto}}`)) {
    if (d.propiedad.startsWith("--") && !PARAMETROS.has(d.propiedad) && !mapa.has(d.propiedad)) {
      mapa.set(d.propiedad, d.valor);
    }
  }
  return mapa;
}

/**
 * Lee los temas y los tokens de la capa `tokens` de un CSS. Lanza si falta la capa, algún
 * parámetro de tema o si los parámetros no están con el selector exacto de la sección 3.1.
 */
export function leerEstilos(css: string): Estilos {
  const limpio = quitarComentarios(css);
  const cuerpos = cuerposDeCapa(limpio, "tokens");
  if (cuerpos.length === 0) throw new Error("No hay ningún bloque @layer tokens { ... }");

  const temas = leerTemas(css);
  const base = recogerDeclaraciones(cuerpos.map(sinBloquesArroba).join("\n"));

  // Lo que cambia `@media (prefers-contrast: more)` dentro de la capa tokens.
  const masContraste = new Map<string, string>();
  for (const d of declaraciones(`x{${cuerpos.join("\n")}}`)) {
    const enMedia = d.contexto.some((c) => /^@media \(\s*prefers-contrast:\s*more\s*\)$/.test(c));
    if (enMedia && d.propiedad.startsWith("--")) masContraste.set(d.propiedad, d.valor);
  }

  return {
    temas,
    existe: (nombre) => base.has(`--${nombre}`),
    color(nombre, tema, modo, opciones) {
      const mapa = opciones?.contrasteAlto ? new Map([...base, ...masContraste]) : base;
      const valor = mapa.get(`--${nombre}`);
      if (valor === undefined) throw new Error(`Token sin declarar en la capa tokens: --${nombre}`);
      try {
        return evaluar(valor, { declaraciones: mapa, modo, tema: temas[tema], pila: [`--${nombre}`] });
      } catch (error) {
        const causa = error instanceof Error ? error.message : String(error);
        throw new Error(`--${nombre} (${tema}, ${modo}): ${causa}`, { cause: error });
      }
    },
  };
}
