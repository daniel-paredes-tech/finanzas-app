import { describe, expect, it } from "vitest";

import { fechaLocal, mesLocal } from "./fechas";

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
