// Importes: lo que escribe la persona ↔ céntimos enteros, como los usa la API (docs/api.md).
//
// Nunca con float: 0,1 + 0,2 no es 0,3 en coma flotante. El texto se parte en euros y
// céntimos y se suman como enteros. Mismos límites que el dominio del backend: de 0,01 € a
// 1.000.000,00 €.

export const IMPORTE_MAXIMO_CENTIMOS = 100_000_000;

export type ImporteLeido = { ok: true; centimos: number } | { ok: false; mensaje: string };

// Formas que se admiten (sin espacios ni símbolo de euro):
// - "1.234,56": puntos de miles y coma decimal (lo normal en España).
// - "1234,56" o "12": coma decimal, o sin decimales.
// - "12.50": punto decimal con 1 o 2 cifras (algunos teclados numéricos del móvil lo dan).
const CON_MILES = /^(\d{1,3}(?:\.\d{3})+)(?:,(\d{1,2}))?$/;
const COMA_DECIMAL = /^(\d+)(?:,(\d{1,2}))?$/;
const PUNTO_DECIMAL = /^(\d+)\.(\d{1,2})$/;

export function leerImporte(texto: string): ImporteLeido {
  const limpio = texto.replace(/[\s€]/g, "");
  const partes = CON_MILES.exec(limpio) ?? COMA_DECIMAL.exec(limpio) ?? PUNTO_DECIMAL.exec(limpio);
  if (partes?.[1] === undefined) {
    return { ok: false, mensaje: "Escribe un importe como 12 o 12,50." };
  }
  const euros = partes[1].replaceAll(".", "");
  if (euros.length > 7) {
    return { ok: false, mensaje: "Como máximo 1.000.000,00 €." };
  }
  const centimos = Number(euros) * 100 + Number((partes[2] ?? "").padEnd(2, "0"));
  if (centimos < 1) {
    return { ok: false, mensaje: "Debe ser mayor que 0." };
  }
  if (centimos > IMPORTE_MAXIMO_CENTIMOS) {
    return { ok: false, mensaje: "Como máximo 1.000.000,00 €." };
  }
  return { ok: true, centimos };
}

const FORMATO_EUROS = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });

/** 150 → "1,50 €". */
export function formatearImporte(centimos: number): string {
  return FORMATO_EUROS.format(centimos / 100);
}

/** 150 → "1,50": para rellenar un campo de importe con un valor guardado. */
export function importeParaEditar(centimos: number): string {
  const euros = Math.trunc(centimos / 100);
  const resto = centimos % 100;
  return resto === 0 ? String(euros) : `${String(euros)},${String(resto).padStart(2, "0")}`;
}
