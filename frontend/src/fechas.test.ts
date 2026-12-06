import { describe, expect, it } from "vitest";

import { fechaCorta, fechaLocal, mesAnterior, mesLocal, mesSiguiente, nombreDelMes } from "./fechas";

describe("fechas locales", () => {
  it("con ceros a la izquierda", () => {
    const fecha = new Date(2026, 0, 5, 12, 0); // 5 de enero, hora local
    expect(fechaLocal(fecha)).toBe("2026-01-05");
    expect(mesLocal(fecha)).toBe("2026-01");
  });

  it("a última hora del día sigue siendo ese día (no el de UTC)", () => {
    expect(fechaLocal(new Date(2026, 11, 31, 23, 59))).toBe("2026-12-31");
  });
});

describe("meses", () => {
  it("anterior y siguiente, cambiando de año", () => {
    expect(mesAnterior("2026-01")).toBe("2025-12");
    expect(mesSiguiente("2026-12")).toBe("2027-01");
    expect(mesSiguiente("2026-03")).toBe("2026-04");
  });

  it("nombres en español", () => {
    expect(nombreDelMes("2026-12")).toBe("diciembre de 2026");
    expect(fechaCorta("2026-12-07")).toBe("7 dic");
  });
});
