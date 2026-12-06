// Tests de las piezas pequeñas de la API: ETag, errores, IDs y reintentos.
import { describe, expect, it, vi } from "vitest";

import { ErrorDeApi, esErrorDeRed } from "./errores";
import { mismasEtiquetas } from "./escrituras";
import { aEtag, versionDeEtag } from "./etag";
import { nuevoUuid } from "./ids";
import { conReintentosDeRed } from "./reintentos";

const sinEsperar = () => Promise.resolve();

describe("ETag", () => {
  it("es la versión entre comillas, ida y vuelta", () => {
    expect(aEtag(3)).toBe('"3"');
    expect(versionDeEtag('"3"')).toBe(3);
  });

  it.each([null, "3", 'W/"3"', "*", '"0"', '"12345678901"'])("no lee %s como versión", (etag) => {
    expect(versionDeEtag(etag)).toBeNull();
  });
});

describe("ErrorDeApi", () => {
  it("lee el tipo y los errores de un problem+json", () => {
    const error = ErrorDeApi.desde(400, {
      type: "urn:finanzas:problema:validacion",
      title: "La petición no es válida",
      status: 400,
      errores: [{ campo: "importeCentimos", mensaje: "Debe ser mayor que 0." }, { raro: 1 }],
    });

    expect(error.status).toBe(400);
    expect(error.tipo).toBe("validacion");
    expect(error.errores).toEqual([{ campo: "importeCentimos", mensaje: "Debe ser mayor que 0." }]);
  });

  it("con el formato de API Gateway no hay tipo", () => {
    expect(ErrorDeApi.desde(401, { message: "Unauthorized" }).tipo).toBeNull();
    expect(ErrorDeApi.desde(500, undefined).tipo).toBeNull();
  });

  it("solo un TypeError es un fallo de red", () => {
    expect(esErrorDeRed(new TypeError("Failed to fetch"))).toBe(true);
    expect(esErrorDeRed(new ErrorDeApi(500, null))).toBe(false);
  });
});

describe("mismasEtiquetas (relectura tras un 412)", () => {
  it("compara como las normaliza la API", () => {
    expect(mismasEtiquetas(["viaje-lisboa", "cena"], ["#Viaje Lisboa", " cena ", "cena"])).toBe(true);
  });

  it("otras etiquetas, aunque sean las mismas en número, son un conflicto", () => {
    expect(mismasEtiquetas(["viaje"], ["trabajo"])).toBe(false);
    expect(mismasEtiquetas(["viaje", "cena"], ["viaje"])).toBe(false);
  });
});

describe("nuevoUuid", () => {
  it("da UUID v4 en minúsculas, distintos", () => {
    const a = nuevoUuid();
    expect(a).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(nuevoUuid()).not.toBe(a);
  });
});

describe("conReintentosDeRed", () => {
  it("reintenta solo los fallos de red, y dice en qué intento salió", async () => {
    const operacion = vi
      .fn<() => Promise<string>>()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce("hecho");

    await expect(conReintentosDeRed(operacion, { esperar: sinEsperar })).resolves.toEqual({
      valor: "hecho",
      intento: 2,
    });
  });

  it("no reintenta otros errores", async () => {
    const operacion = vi.fn<() => Promise<string>>().mockRejectedValue(new Error("otro"));

    await expect(conReintentosDeRed(operacion, { esperar: sinEsperar })).rejects.toThrow("otro");
    expect(operacion).toHaveBeenCalledTimes(1);
  });

  it("se rinde tras 3 intentos y espera cada vez el doble", async () => {
    const operacion = vi.fn<() => Promise<string>>().mockRejectedValue(new TypeError("sin red"));
    const esperas: number[] = [];

    await expect(
      conReintentosDeRed(operacion, {
        esperar: (ms) => {
          esperas.push(ms);
          return Promise.resolve();
        },
      }),
    ).rejects.toThrow("sin red");
    expect(operacion).toHaveBeenCalledTimes(3);
    expect(esperas).toEqual([300, 600]);
  });
});
