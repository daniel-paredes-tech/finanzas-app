// Cálculo de color para los tests de contraste (mejora 03, sección 8.2 A). Función pura, sin
// navegador: OKLCH -> OKLab -> sRGB lineal (matrices de Björn Ottosson) -> luminancia WCAG.
//
// Qué es una aproximación y qué no: la conversión y la fórmula del ratio son las exactas; el
// navegador, además, redondea a 8 bits por canal, así que su resultado puede diferir en una o
// dos centésimas del que sale aquí. Se ignora la transparencia al calcular la luminancia: solo se
// comparan colores opacos.

/** Un color en OKLCH. `l` va de 0 a 1 (el 62,8 % es 0,628), `h` en grados y `alfa` de 0 a 1. */
export interface Oklch {
  readonly l: number;
  readonly c: number;
  readonly h: number;
  readonly alfa: number;
}

export type Canales = readonly [number, number, number];

export function oklch(l: number, c: number, h: number, alfa = 1): Oklch {
  return { l, c, h, alfa };
}

/** `transparent`: negro con alfa 0 y sin tono propio (al mezclar toma el del otro color). */
export const TRANSPARENTE: Oklch = oklch(0, 0, 0, 0);

const RAD = Math.PI / 180;

/** OKLCH a sRGB lineal **sin recortar**: un canal fuera de 0..1 es un color fuera de la gama. */
export function oklchALinealSinRecortar(color: Oklch): Canales {
  const a = color.c * Math.cos(color.h * RAD);
  const b = color.c * Math.sin(color.h * RAD);

  const l_ = color.l + 0.3963377774 * a + 0.2158037573 * b;
  const m_ = color.l - 0.1055613458 * a - 0.0638541728 * b;
  const s_ = color.l - 0.0894841775 * a - 1.291485548 * b;

  const l = l_ ** 3;
  const m = m_ ** 3;
  const s = s_ ** 3;

  return [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
}

function recortar(x: number): number {
  return Math.min(1, Math.max(0, x));
}

/** Canales lineales recortados a 0..1 (lo que hace el navegador con un color fuera de gama). */
export function oklchALineal(color: Oklch): Canales {
  const [r, g, b] = oklchALinealSinRecortar(color);
  return [recortar(r), recortar(g), recortar(b)];
}

/** `true` si ningún canal se sale de 0..1 más del margen (por defecto, 0,001). */
export function enGamaSrgb(color: Oklch, margen = 0.001): boolean {
  return oklchALinealSinRecortar(color).every((x) => x >= -margen && x <= 1 + margen);
}

function gamma(x: number): number {
  return x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055;
}

/** Canales sRGB de 0 a 255 (sin redondear), recortados a la gama. */
export function oklchASrgb255(color: Oklch): Canales {
  const [r, g, b] = oklchALineal(color);
  return [gamma(r) * 255, gamma(g) * 255, gamma(b) * 255];
}

export function aHex(color: Oklch): string {
  return (
    "#" +
    oklchASrgb255(color)
      .map((x) => Math.round(x).toString(16).padStart(2, "0"))
      .join("")
  );
}

/** Luminancia relativa de WCAG 2.x: 0,2126 R + 0,7152 G + 0,0722 B, con R, G y B lineales. */
export function luminancia(color: Oklch): number {
  const [r, g, b] = oklchALineal(color);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Ratio de contraste de WCAG: (más clara + 0,05) / (más oscura + 0,05). Va de 1 a 21. */
export function ratioContraste(a: Oklch, b: Oklch): number {
  const la = luminancia(a);
  const lb = luminancia(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

const SIN_CROMA = 1e-6;

/**
 * `color-mix(in oklch, a P%, b)`: interpola L, C y el tono (por el camino corto) con alfa
 * premultiplicado, como en CSS Color 4. Un color sin croma no tiene tono propio y toma el del otro.
 */
export function mezclarOklch(a: Oklch, b: Oklch, porcentajeDeA: number): Oklch {
  const pa = porcentajeDeA / 100;
  const pb = 1 - pa;

  const alfa = a.alfa * pa + b.alfa * pb;
  if (alfa === 0) return TRANSPARENTE;

  let ha = a.h;
  let hb = b.h;
  if (a.alfa === 0 || a.c < SIN_CROMA) ha = hb;
  else if (b.alfa === 0 || b.c < SIN_CROMA) hb = ha;

  let delta = hb - ha;
  if (delta > 180) delta -= 360;
  else if (delta < -180) delta += 360;
  const h = (((ha + delta * pb) % 360) + 360) % 360;

  const pesoA = (a.alfa * pa) / alfa;
  const pesoB = (b.alfa * pb) / alfa;
  return {
    l: a.l * pesoA + b.l * pesoB,
    c: a.c * pesoA + b.c * pesoB,
    h,
    alfa,
  };
}
