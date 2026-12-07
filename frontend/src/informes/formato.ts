// Formatos de los informes. La tasa de ahorro llega en puntos básicos enteros (ADR 0017):
// 2550 → "25,5 %". Solo aquí, para mostrarla, se divide: nunca se calcula con ella.

const PORCENTAJE = new Intl.NumberFormat("es-ES", { style: "percent", maximumFractionDigits: 1 });
const EUROS_COMPACTO = new Intl.NumberFormat("es-ES", {
  style: "currency",
  currency: "EUR",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** 2550 → "25,5 %"; null (sin ingresos) → "—". */
export function formatearTasa(puntosBasicos: number | null): string {
  return puntosBasicos === null ? "—" : PORCENTAJE.format(puntosBasicos / 10_000);
}

/** Para los ejes: 150000 → "1,5 mil €". */
export function importeCompacto(centimos: number): string {
  return EUROS_COMPACTO.format(centimos / 100);
}

/**
 * Marcas "redondas" de un eje que empieza en 0 y llega al menos a `maximo`: 0, 500, 1000...
 * Sin datos, un eje mínimo de 4 € (0, 1, 2, 3 y 4 €) para que el gráfico tenga altura.
 */
export function marcasDelEje(maximo: number, cuantas = 4): number[] {
  const tope = Math.max(maximo, 400);
  const bruto = tope / cuantas;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const paso = ([1, 2, 2.5, 5, 10].find((f) => f * potencia >= bruto) ?? 10) * potencia;
  const pasos = Math.ceil(tope / paso);
  return Array.from({ length: pasos + 1 }, (_, i) => i * paso);
}
