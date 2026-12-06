import { describe, expect, it } from "vitest";

import { ConfiguracionInvalida, leerConfiguracion } from "./configuracion";

const VALIDA = {
  VITE_API_URL: "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com/",
  VITE_COGNITO_USER_POOL_ID: "eu-south-2_EVKzVxutg",
  VITE_COGNITO_CLIENTE_ID: "36jurarn0e47hgdkc05t0igvbm",
};

describe("leerConfiguracion", () => {
  it("lee las tres variables y quita la barra final de la URL", () => {
    expect(leerConfiguracion(VALIDA)).toEqual({
      apiUrl: "https://z95mnpns7e.execute-api.eu-south-2.amazonaws.com",
      userPoolId: "eu-south-2_EVKzVxutg",
      clienteId: "36jurarn0e47hgdkc05t0igvbm",
    });
  });

  it("falla al arrancar si falta alguna, diciendo cuáles", () => {
    expect(() => leerConfiguracion({ VITE_API_URL: VALIDA.VITE_API_URL })).toThrow(
      /VITE_COGNITO_USER_POOL_ID, VITE_COGNITO_CLIENTE_ID/,
    );
  });

  it.each([
    ["una API sin https", { VITE_API_URL: "http://z95mnpns7e.execute-api.eu-south-2.amazonaws.com" }],
    ["un pool con otro formato", { VITE_COGNITO_USER_POOL_ID: "EVKzVxutg" }],
    ["un cliente con otro formato", { VITE_COGNITO_CLIENTE_ID: "cliente web" }],
  ])("rechaza %s", (_, cambio) => {
    expect(() => leerConfiguracion({ ...VALIDA, ...cambio })).toThrow(ConfiguracionInvalida);
  });

  it("en desarrollo admite la API en localhost por http", () => {
    expect(leerConfiguracion({ ...VALIDA, VITE_API_URL: "http://localhost:3000" }).apiUrl).toBe(
      "http://localhost:3000",
    );
  });
});
