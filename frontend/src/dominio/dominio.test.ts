import { describe, expect, it } from "vitest";

import { CATEGORIAS_GASTO, CATEGORIAS_INGRESO, categoriasDe, LISTAS_COMPLETAS, nombreDe } from "./catalogos";
import { formatearImporte, importeParaEditar, leerImporte } from "./dinero";

describe("leerImporte", () => {
  it.each([
    ["12", 1200],
    ["12,5", 1250],
    ["12,50", 1250],
    ["0,01", 1],
    ["1.234,56", 123456],
    ["1.234", 123400],
    ["1234,56", 123456],
    ["12.50", 1250],
    ["12.5", 1250],
    [" 3,20 € ", 320],
    ["1.000.000", 100_000_000],
    ["0,1", 10], // sin float: 0,1 son 10 céntimos exactos
  ])("%s → %i céntimos", (texto, centimos) => {
    expect(leerImporte(texto)).toEqual({ ok: true, centimos });
  });

  it.each(["", "abc", "12,345", "1,2,3", "-5", "12.345,6.7", "1.23.456", "1e3", "0", "0,00", "1.000.000,01", "99999999"])(
    "rechaza %j",
    (texto) => {
      expect(leerImporte(texto).ok).toBe(false);
    },
  );
});

describe("formatearImporte", () => {
  it("en euros, con coma decimal", () => {
    // Intl separa con un espacio duro (U+00A0): el € nunca queda solo en otra línea.
    expect(formatearImporte(150)).toBe("1,50\u00a0€");
    expect(formatearImporte(123456789)).toMatch(/^1\.234\.567,89\s€$/);
  });
});

describe("importeParaEditar", () => {
  it.each([
    [150, "1,50"],
    [1200, "12"],
    [1205, "12,05"],
    [1, "0,01"],
  ])("%i → %s, y se vuelve a leer igual", (centimos, texto) => {
    expect(importeParaEditar(centimos)).toBe(texto);
    expect(leerImporte(texto)).toEqual({ ok: true, centimos });
  });
});

describe("catálogos", () => {
  it("las listas están completas (comprobado también al compilar)", () => {
    expect(LISTAS_COMPLETAS).toEqual([true, true, true, true]);
  });

  it("las categorías dependen del tipo", () => {
    expect(categoriasDe("GASTO")).toBe(CATEGORIAS_GASTO);
    expect(categoriasDe("INGRESO")).toBe(CATEGORIAS_INGRESO);
  });

  it("nombres en español", () => {
    expect(nombreDe("ALIMENTACION")).toBe("Alimentación");
    expect(nombreDe("BIZUM")).toBe("Bizum");
    expect(nombreDe("DESCONOCIDO")).toBe("DESCONOCIDO");
  });
});
