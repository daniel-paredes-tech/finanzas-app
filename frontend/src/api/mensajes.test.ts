// Tests de los mensajes de error que ve la persona.
import { describe, expect, it } from "vitest";

import { ErrorDeApi } from "./errores";
import { mensajeDeErrorDeApi } from "./mensajes";

describe("mensajeDeErrorDeApi", () => {
  it("el 429 del throttling de API Gateway pide esperar un momento", () => {
    expect(mensajeDeErrorDeApi(new ErrorDeApi(429, null))).toBe(
      "Demasiadas peticiones seguidas. Espera un momento.",
    );
  });

  // ADR 0019: el cupo diario se renueva al cambiar el día (UTC), no en unos segundos.
  it("el 429 del cupo diario dice que se vuelva a intentar mañana", () => {
    expect(mensajeDeErrorDeApi(new ErrorDeApi(429, "cupo-agotado"))).toBe(
      "Has llegado al límite diario de operaciones. Vuelve a intentarlo mañana.",
    );
  });

  it("un error de red pide revisar la conexión", () => {
    expect(mensajeDeErrorDeApi(new TypeError("Failed to fetch"))).toMatch(/conexión/);
  });

  it("un 401 pide volver a entrar", () => {
    expect(mensajeDeErrorDeApi(new ErrorDeApi(401, null))).toBe("Tu sesión ha caducado. Vuelve a entrar.");
  });
});
