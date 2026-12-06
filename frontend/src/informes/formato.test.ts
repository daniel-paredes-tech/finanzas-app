import { describe, expect, it } from "vitest";

import { formatearTasa, importeCompacto, marcasDelEje } from "./formato";

describe("formatearTasa", () => {
  it.each([
    [2550, "25,5 %"],
    [10000, "100 %"],
    [0, "0 %"],
    [-1250, "-12,5 %"],
    [3333, "33,3 %"],
  ])("%d puntos básicos → %s", (pb, texto) => {
    // Intl separa el % con un espacio duro (U+00A0): se compara con espacios normales.
    expect(formatearTasa(pb).replace(/\s/g, " ")).toBe(texto);
  });

  it("sin ingresos no hay tasa", () => {
    expect(formatearTasa(null)).toBe("—");
  });
});

describe("marcasDelEje", () => {
  it("valores redondos que cubren el máximo", () => {
    expect(marcasDelEje(185000)).toEqual([0, 50000, 100000, 150000, 200000]);
    expect(marcasDelEje(999)).toEqual([0, 250, 500, 750, 1000]);
  });

  it("sin datos, un eje mínimo con altura", () => {
    expect(marcasDelEje(0)).toEqual([0, 100, 200, 300, 400]);
  });

  it("el último valor siempre es al menos el máximo", () => {
    for (const maximo of [1, 7, 120, 3333, 49999, 100000000]) {
      expect(marcasDelEje(maximo).at(-1)).toBeGreaterThanOrEqual(maximo);
    }
  });
});

describe("importeCompacto", () => {
  it("en euros, con miles abreviados", () => {
    expect(importeCompacto(150000).replace(/\s/g, " ")).toBe("1,5 mil €");
  });
});
