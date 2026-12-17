// Contraste de la paleta de la v2 (mejora 03, sección 8.2 A): se calcula desde los tokens de
// `estilos.css`, leído como texto, en los seis casos (verde, rosa y azul, en claro y en oscuro).
// WCAG 2.x AA: texto 4,5:1 (1.4.3) y elementos no textuales 3:1 (1.4.11).
//
// Dos fuentes: `estilos.css` (lo que protege este test) y la tabla 3.1 del plan escrita con la
// gramática (`cssDelPlan.ts`), que comprueba que los valores del plan cumplen y que el lector de
// tokens funciona con un CSS correcto. Si `estilos.css` rompe la gramática, el test **falla**.
import { describe, expect, it } from "vitest";

import cssReal from "../estilos.css?raw";
import {
  aHex,
  enGamaSrgb,
  luminancia,
  mezclarOklch,
  oklch,
  oklchALineal,
  oklchALinealSinRecortar,
  oklchASrgb255,
  ratioContraste,
  TRANSPARENTE,
} from "../pruebas/color";
import { CSS_DEL_PLAN } from "../pruebas/cssDelPlan";
import {
  type Estilos,
  leerEstilos,
  leerTemas,
  type Modo,
  type NombreTema,
  TEMAS,
} from "../pruebas/tokens";

const BLANCO = oklch(1, 0, 0);
const NEGRO = oklch(0, 0, 0);

function cerca(real: number, esperado: number, tolerancia: number, que: string): void {
  const mensaje = `${que}: ${real.toString()} frente a ${esperado.toString()} (±${tolerancia.toString()})`;
  expect(Math.abs(real - esperado), mensaje).toBeLessThanOrEqual(tolerancia);
}

describe("color.ts (A1): OKLCH, luminancia y ratio de WCAG", () => {
  it("el blanco tiene luminancia 1 y el negro 0 (tolerancia 1e-4)", () => {
    cerca(luminancia(BLANCO), 1, 1e-4, "luminancia del blanco");
    cerca(luminancia(NEGRO), 0, 1e-4, "luminancia del negro");
    expect(aHex(BLANCO)).toBe("#ffffff");
    expect(aHex(NEGRO)).toBe("#000000");
  });

  it("negro sobre blanco da 21:1, en los dos sentidos (tolerancia 0,01)", () => {
    cerca(ratioContraste(NEGRO, BLANCO), 21, 0.01, "negro sobre blanco");
    cerca(ratioContraste(BLANCO, NEGRO), 21, 0.01, "blanco sobre negro");
    expect(ratioContraste(BLANCO, BLANCO)).toBeCloseTo(1, 6);
  });

  it("oklch(62,8 % 0,2577 29,23) es el rojo sRGB #ff0000 (lineal ±0,01, 8 bits ±3)", () => {
    const rojo = oklch(0.628, 0.2577, 29.23);
    const [r, g, b] = oklchALineal(rojo);
    cerca(r, 1, 0.01, "R lineal");
    cerca(g, 0, 0.01, "G lineal");
    cerca(b, 0, 0.01, "B lineal");
    const [r8, g8, b8] = oklchASrgb255(rojo);
    cerca(r8, 255, 3, "R en 8 bits");
    cerca(g8, 0, 3, "G en 8 bits");
    cerca(b8, 0, 3, "B en 8 bits");
    cerca(luminancia(rojo), 0.2126, 0.005, "luminancia del rojo");
  });

  it("el verde y el azul primarios de Ottosson dan (0,1,0) y (0,0,1) (±0,01)", () => {
    const [vr, vg, vb] = oklchALineal(oklch(0.86644, 0.29483, 142.495));
    cerca(vr, 0, 0.01, "R del verde");
    cerca(vg, 1, 0.01, "G del verde");
    cerca(vb, 0, 0.01, "B del verde");
    const [ar, ag, ab] = oklchALineal(oklch(0.45201, 0.31321, 264.052));
    cerca(ar, 0, 0.01, "R del azul");
    cerca(ag, 0, 0.01, "G del azul");
    cerca(ab, 1, 0.01, "B del azul");
  });

  it("un gris tiene luminancia L al cubo: oklch(50 % 0 0) es #636363 (±1) con luminancia 0,125", () => {
    const gris = oklch(0.5, 0, 0);
    cerca(luminancia(gris), 0.125, 0.001, "luminancia del gris al 50 %");
    for (const canal of oklchASrgb255(gris)) cerca(canal, 99, 1, "canal del gris al 50 %");
  });

  it("#767676 sobre blanco da 4,54:1, el valor conocido de WCAG (±0,01)", () => {
    // Luminancia lineal de #767676 = 0,18117, que en OKLab es L = 0,56595 (acromático).
    cerca(ratioContraste(oklch(0.56595, 0, 0), BLANCO), 4.54, 0.01, "#767676 sobre blanco");
  });

  it("enGamaSrgb distingue un color de la gama de uno que no lo es", () => {
    expect(enGamaSrgb(oklch(0.628, 0.2577, 29.23))).toBe(true);
    expect(enGamaSrgb(oklch(0.5, 0.4, 29))).toBe(false);
    expect(enGamaSrgb(oklch(0.5, 0.1, 160))).toBe(true);
  });

  describe("color-mix(in oklch, ...)", () => {
    it("interpola L y C en línea recta y el tono por el camino corto", () => {
      const m = mezclarOklch(oklch(0.2, 0.1, 90), oklch(0.8, 0.3, 100), 25);
      cerca(m.l, 0.65, 1e-9, "L");
      cerca(m.c, 0.25, 1e-9, "C");
      cerca(m.h, 97.5, 1e-9, "H");
      expect(m.alfa).toBe(1);
    });

    it("entre 350 y 10 grados el tono pasa por 0, no por 180", () => {
      const m = mezclarOklch(oklch(0.5, 0.1, 350), oklch(0.5, 0.1, 10), 50);
      cerca(Math.min(m.h, 360 - m.h), 0, 1e-9, "H (0 o 360)");
    });

    it("entre 20 y 300 grados el camino corto da 340, no 160", () => {
      const m = mezclarOklch(oklch(0.5, 0.1, 20), oklch(0.5, 0.1, 300), 50);
      cerca(m.h, 340, 1e-9, "H");
    });

    it("con transparent conserva el color y el porcentaje pasa a ser el alfa", () => {
      const m = mezclarOklch(oklch(0.5, 0.1, 200), TRANSPARENTE, 12);
      cerca(m.l, 0.5, 1e-9, "L");
      cerca(m.c, 0.1, 1e-9, "C");
      cerca(m.h, 200, 1e-9, "H");
      cerca(m.alfa, 0.12, 1e-9, "alfa");
    });

    it("al 100 % es el primer color y al 0 % el segundo", () => {
      const a = oklch(0.3, 0.05, 40);
      const b = oklch(0.9, 0.2, 300);
      expect(mezclarOklch(a, b, 100)).toEqual(a);
      const cero = mezclarOklch(a, b, 0);
      cerca(cero.l, 0.9, 1e-9, "L");
      cerca(cero.h, 300, 1e-9, "H");
    });
  });
});

describe("lector de tokens (gramática de la sección 3.1)", () => {
  const BASE = `
    @layer tokens {
      :root, .muestra-verde { --h: 160; --ca-claro: 0.10; --ca-oscuro: 0.12; }
      :root[data-tema="rosa"], .muestra-rosa { --h: 355; --ca-claro: 0.16; --ca-oscuro: 0.12; }
      :root[data-tema="azul"], .muestra-azul { --h: 260; --ca-claro: 0.16; --ca-oscuro: 0.10; }
      :root {
        --a: light-dark(oklch(50% var(--ca-claro) var(--h)), oklch(78% var(--ca-oscuro) var(--h)));
        --b: var(--a);
        --c: color-mix(in oklch, var(--a) 25%, transparent);
        --d: light-dark(transparent, color-mix(in oklch, var(--a) 50%, var(--a)));
        --fijo: oklch(84% 0.16 85);
      }
      @media (prefers-contrast: more) { :root { --b: oklch(0% 0 0); } }
    }`;

  it("lee los parámetros de los tres temas por su selector exacto", () => {
    expect(leerTemas(CSS_DEL_PLAN)).toEqual({
      verde: { h: 160, caClaro: 0.1, caOscuro: 0.12 },
      rosa: { h: 355, caClaro: 0.16, caOscuro: 0.12 },
      azul: { h: 260, caClaro: 0.16, caOscuro: 0.1 },
    });
  });

  it("resuelve light-dark, var, alias, color-mix con transparent y colores fijos", () => {
    const e = leerEstilos(BASE);
    expect(e.color("a", "verde", "claro")).toEqual(oklch(0.5, 0.1, 160));
    expect(e.color("a", "rosa", "oscuro")).toEqual(oklch(0.78, 0.12, 355));
    expect(e.color("b", "azul", "oscuro")).toEqual(oklch(0.78, 0.1, 260));
    expect(e.color("c", "verde", "claro").alfa).toBeCloseTo(0.25, 9);
    expect(e.color("d", "verde", "claro").alfa).toBe(0);
    expect(e.color("d", "verde", "oscuro").alfa).toBe(1);
    expect(e.color("fijo", "azul", "claro")).toEqual(oklch(0.84, 0.16, 85));
    const velo = leerEstilos(BASE.replace("--fijo: oklch(84% 0.16 85);", "--fijo: oklch(0% 0 0 / 0.5);"));
    expect(velo.color("fijo", "verde", "oscuro")).toEqual(oklch(0, 0, 0, 0.5));
    expect(e.existe("a")).toBe(true);
    expect(e.existe("zzz")).toBe(false);
  });

  it("aplica el bloque prefers-contrast: more solo si se pide", () => {
    const e = leerEstilos(BASE);
    expect(e.color("b", "verde", "claro")).toEqual(e.color("a", "verde", "claro"));
    expect(e.color("b", "verde", "claro", { contrasteAlto: true })).toEqual(oklch(0, 0, 0));
  });

  it("lanza si falta la capa tokens", () => {
    expect(() => leerEstilos(":root { --a: oklch(50% 0.1 160); }")).toThrow(/tokens/);
  });

  it("lanza si la regla de un tema no tiene el selector exacto", () => {
    const sin = BASE.replace(":root, .muestra-verde", ":root");
    expect(() => leerEstilos(sin)).toThrow(/:root, \.muestra-verde/);
  });

  it("lanza si falta un parámetro del tema", () => {
    const sin = BASE.replace("--ca-oscuro: 0.10;", "");
    expect(() => leerEstilos(sin)).toThrow(/--ca-oscuro/);
  });

  it.each([
    ["un hexadecimal", "#0b6e4f"],
    ["rgb()", "rgb(11 110 79)"],
    ["oklch sin porcentaje en L", "oklch(0.5 0.1 160)"],
    ["una variable desconocida en el croma", "oklch(50% var(--otra) 160)"],
    ["color-mix en otro espacio", "color-mix(in srgb, var(--a) 50%, transparent)"],
    ["color-mix sin porcentaje", "color-mix(in oklch, var(--a), transparent)"],
    ["light-dark con tres valores", "light-dark(transparent, transparent, transparent)"],
    ["un alias a un token que no existe", "var(--no-existe)"],
    ["un alias circular", "var(--x)"],
  ])("lanza con %s", (_que, valor) => {
    const css = BASE.replace("--fijo: oklch(84% 0.16 85);", `--fijo: ${valor}; --x: var(--x);`);
    expect(() => leerEstilos(css).color("fijo", "verde", "claro")).toThrow();
  });

  it("lanza al pedir un token que no está declarado", () => {
    expect(() => leerEstilos(BASE).color("no-existe", "verde", "claro")).toThrow(/--no-existe/);
  });
});

// ---------------------------------------------------------------------------------------------

/**
 * Recorte máximo admitido por canal (A6). Algunos colores casi blancos con tono (rosa y azul en
 * claro) se salen de la gama sRGB por un 5 % (canal lineal hasta 1,054); el navegador recorta ese
 * canal. Por eso todos los contrastes se calculan sobre el color ya recortado (`luminancia` recorta)
 * y A6 solo exige que el recorte no pase de este valor.
 */
const RECORTE_MAXIMO = 0.06;

// Los contrastes (A3, A4, A5 y A7) se calculan siempre sobre el color recortado a sRGB, que es lo
// que pinta el navegador: `luminancia` y `ratioContraste` recortan los canales a 0..1.
const FUENTES = [
  { nombre: "estilos.css", css: cssReal },
  { nombre: "tabla 3.1 del plan (cssDelPlan.ts)", css: CSS_DEL_PLAN },
] as const;

const CASOS: readonly { tema: NombreTema; modo: Modo }[] = TEMAS.flatMap((tema) =>
  (["claro", "oscuro"] as const).map((modo) => ({ tema, modo })),
);

/** Los tokens que comprueba este test: si alguno no se sabe leer, falla. */
const TOKENS_LEIDOS = [
  "fondo",
  "superficie",
  "superficie-2",
  "texto",
  "texto-2",
  "acento",
  "sobre-acento",
  "error",
  "linea",
  "contorno",
  "serie-ingresos",
  "serie-gastos",
  "serie-gastos-trazo",
  "distintivo-fondo",
  "distintivo-texto",
  "velo",
] as const;

/** Texto sobre su fondo: 4,5:1 (WCAG 1.4.3). El primero es el color; el segundo, el fondo. */
const PARES_DE_TEXTO: readonly (readonly [string, string])[] = [
  ["texto", "fondo"],
  ["texto", "superficie"],
  ["texto", "superficie-2"],
  ["texto-2", "fondo"],
  ["texto-2", "superficie"],
  ["texto-2", "superficie-2"],
  ["acento", "fondo"],
  ["acento", "superficie"],
  ["sobre-acento", "acento"],
  ["error", "fondo"],
  ["error", "superficie"],
  // El aviso de la proyección va sobre la tarjeta de --superficie-2 (tanda 6): 5,08 a 6,39:1.
  ["error", "superficie-2"],
  ["distintivo-texto", "distintivo-fondo"],
];

/** Elementos no textuales: 3:1 (WCAG 1.4.11). */
const PARES_NO_TEXTUALES: readonly (readonly [string, string])[] = [
  ["acento", "fondo"],
  ["acento", "superficie"],
  ["serie-ingresos", "superficie"],
  ["serie-gastos-trazo", "superficie"],
];

/** Colores base (no mezclas ni alias): deben estar dentro de la gama sRGB. */
const COLORES_BASE = [
  "fondo",
  "superficie",
  "superficie-2",
  "texto",
  "texto-2",
  "acento",
  "sobre-acento",
  "error",
  "serie-gastos",
  "distintivo-fondo",
  "distintivo-texto",
] as const;

const leidos = new Map<string, Estilos | Error>();

/** Lee una vez cada fuente; si no sabe leerla, cada test que la use vuelve a lanzar el error. */
function estilosDe(css: string): Estilos {
  let resultado = leidos.get(css);
  if (resultado === undefined) {
    try {
      resultado = leerEstilos(css);
    } catch (error) {
      resultado = error instanceof Error ? error : new Error(String(error));
    }
    leidos.set(css, resultado);
  }
  if (resultado instanceof Error) throw resultado;
  return resultado;
}

function ratioDe(css: string, a: string, b: string, tema: NombreTema, modo: Modo): number {
  const e = estilosDe(css);
  return ratioContraste(e.color(a, tema, modo), e.color(b, tema, modo));
}

/** Como `ratioDe`, pero devuelve NaN si no sabe leer los tokens (para ponerlo en un nombre). */
function ratioSeguro(css: string, a: string, b: string, tema: NombreTema, modo: Modo): number {
  try {
    return ratioDe(css, a, b, tema, modo);
  } catch {
    return Number.NaN;
  }
}

describe.each(FUENTES)("contraste desde los tokens de $nombre", ({ css }) => {
  it("la hoja no está vacía", () => {
    expect(css.length).toBeGreaterThan(500);
    expect(css).toContain("color-scheme");
  });

  describe("A2: sabe leer todos los tokens", () => {
    it("lee los parámetros de los tres temas con el selector exacto", () => {
      const temas = estilosDe(css).temas;
      expect(Object.keys(temas)).toEqual(["verde", "rosa", "azul"]);
      expect(temas.verde.h).toBe(160);
      expect(temas.rosa.h).toBe(355);
      expect(temas.azul.h).toBe(260);
    });

    it.each(TOKENS_LEIDOS)("--%s se lee en los 6 casos", (token) => {
      const e = estilosDe(css);
      expect(e.existe(token), `--${token} no está declarado en la capa tokens`).toBe(true);
      for (const { tema, modo } of CASOS) {
        const color = e.color(token, tema, modo);
        expect(Number.isFinite(color.l + color.c + color.h + color.alfa)).toBe(true);
      }
    });
  });

  describe.each(CASOS)("$tema en $modo", ({ tema, modo }) => {
    it.each(PARES_DE_TEXTO)("A3: %s sobre %s, texto, al menos 4,5:1", (a, b) => {
      const ratio = ratioDe(css, a, b, tema, modo);
      expect(ratio, `${a} sobre ${b} (${tema}, ${modo}): ${ratio.toFixed(2)}:1`).toBeGreaterThanOrEqual(4.5);
    });

    it.each(PARES_NO_TEXTUALES)("A4: %s sobre %s, no textual, al menos 3:1", (a, b) => {
      const ratio = ratioDe(css, a, b, tema, modo);
      expect(ratio, `${a} sobre ${b} (${tema}, ${modo}): ${ratio.toFixed(2)}:1`).toBeGreaterThanOrEqual(3);
    });

    it("A5: ingresos y gastos se distinguen sin el tono (25 puntos de L y 2,5:1)", () => {
      const e = estilosDe(css);
      const ingresos = e.color("serie-ingresos", tema, modo);
      const gastos = e.color("serie-gastos", tema, modo);
      const puntos = Math.abs(ingresos.l - gastos.l) * 100;
      expect(puntos, `diferencia de L: ${puntos.toFixed(1)} puntos`).toBeGreaterThanOrEqual(25);
      const ratio = ratioContraste(ingresos, gastos);
      expect(ratio, `ratio entre series: ${ratio.toFixed(2)}:1`).toBeGreaterThanOrEqual(2.5);
    });

    it("A6: los colores base se recortan a sRGB en menos de 0,06 por canal", () => {
      const e = estilosDe(css);
      const fuera = COLORES_BASE.filter((token) => !enGamaSrgb(e.color(token, tema, modo), RECORTE_MAXIMO)).map(
        (token) => {
          const canales = oklchALinealSinRecortar(e.color(token, tema, modo));
          return `${token} (RGB lineal ${canales.map((x) => x.toFixed(4)).join(", ")})`;
        },
      );
      expect(fuera, `fuera de gama (${tema}, ${modo}): ${fuera.join("; ")}`).toEqual([]);
    });

    // El ratio va en el nombre del test: documenta la regla de uso "el acento nunca es texto
    // sobre superficie-2" sin exigir 4,5 (solo exige que se pueda calcular).
    const prohibido = ratioSeguro(css, "acento", "superficie-2", tema, modo);
    it(`A7: acento sobre superficie-2 = ${prohibido.toFixed(2)}:1 (documentado, no se exige 4,5)`, () => {
      const ratio = ratioDe(css, "acento", "superficie-2", tema, modo);
      expect(Number.isFinite(ratio)).toBe(true);
      expect(ratio).toBeGreaterThan(1);
    });

    it("A8: con prefers-contrast: more, texto-2 es igual a texto", () => {
      const e = estilosDe(css);
      expect(e.color("texto-2", tema, modo, { contrasteAlto: true })).toEqual(e.color("texto", tema, modo));
    });

    it("A8 (sección 3.4): con prefers-contrast: more, linea, contorno y el trazo de gastos también son texto", () => {
      const e = estilosDe(css);
      const texto = e.color("texto", tema, modo);
      for (const token of ["linea", "contorno", "serie-gastos-trazo"]) {
        expect(e.color(token, tema, modo, { contrasteAlto: true }), `--${token}`).toEqual(texto);
      }
    });
  });
});

// Documenta el recorte real de la tabla 3.1: los colores casi blancos de rosa y azul en claro se
// salen de la gama sRGB (el canal rojo o el azul pasa de 1 hasta un 5 %) y el navegador los recorta;
// el resto cabe. Los contrastes ya se calculan sobre el color recortado.
describe("la tabla 3.1 del plan y la gama sRGB", () => {
  function excesoMaximo(tema: NombreTema, modo: Modo): number {
    const e = estilosDe(CSS_DEL_PLAN);
    const excesos = COLORES_BASE.flatMap((token) =>
      oklchALinealSinRecortar(e.color(token, tema, modo)).map((canal) => Math.max(canal - 1, -canal, 0)),
    );
    return Math.max(...excesos);
  }

  it.each([
    ["verde", "claro"],
    ["verde", "oscuro"],
    ["rosa", "oscuro"],
    ["azul", "oscuro"],
  ] as const)("%s en %s: la tabla cabe en la gama", (tema, modo) => {
    expect(excesoMaximo(tema, modo)).toBeLessThanOrEqual(0.001);
  });

  it.each([
    ["rosa", "claro"],
    ["azul", "claro"],
  ] as const)("%s en %s: la tabla se recorta, pero por menos de 0,06", (tema, modo) => {
    const exceso = excesoMaximo(tema, modo);
    expect(exceso, `recorte máximo: ${exceso.toFixed(4)}`).toBeGreaterThan(0.001);
    expect(exceso, `recorte máximo: ${exceso.toFixed(4)}`).toBeLessThan(RECORTE_MAXIMO);
  });
});
