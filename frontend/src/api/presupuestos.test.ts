// Tests del cliente de presupuestos (con un fetch falso): las cabeceras del PUT y el 412 de un
// reintento, que puede ser nuestra propia creación (ADR 0022).
import { describe, expect, it } from "vitest";

import { crearFetchFalso, type Guion, problema, respuestaJson, sinContenido } from "../pruebas/fetchFalso";
import { crearClienteApi } from "./cliente";
import { ErrorDeApi } from "./errores";
import { cambiarLimite, crearPresupuesto, eliminarPresupuesto, type Presupuesto } from "./presupuestos";

const OCIO: Presupuesto = {
  categoria: "OCIO",
  limiteMensualCentimos: 20000,
  version: 1,
  creadoEn: "2026-12-09T10:00:00Z",
  actualizadoEn: "2026-12-09T10:00:00Z",
};
const SIN_ESPERAS = { esperar: () => Promise.resolve() };

function preparar(...guion: Guion[]) {
  const falso = crearFetchFalso(...guion);
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: falso.fetch });
  return { cliente, peticiones: falso.peticiones };
}

describe("presupuestos", () => {
  it("crea con If-None-Match: * y sin If-Match", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(201, OCIO));

    await expect(crearPresupuesto(cliente, "OCIO", 20000)).resolves.toEqual(OCIO);
    expect(peticiones[0]?.metodo).toBe("PUT");
    expect(peticiones[0]?.cabeceras.get("if-none-match")).toBe("*");
    expect(peticiones[0]?.cabeceras.get("if-match")).toBeNull();
  });

  it("un 412 tras un fallo de red es nuestra creación si lo guardado es lo enviado", async () => {
    const { cliente } = preparar("fallo-de-red", problema(412, "version-distinta"), respuestaJson(200, OCIO));

    await expect(crearPresupuesto(cliente, "OCIO", 20000, SIN_ESPERAS)).resolves.toEqual(OCIO);
  });

  it("un 412 tras un fallo de red con otro límite guardado es un conflicto", async () => {
    const { cliente } = preparar("fallo-de-red", problema(412, "version-distinta"), respuestaJson(200, { ...OCIO, limiteMensualCentimos: 5 }));

    await expect(crearPresupuesto(cliente, "OCIO", 20000, SIN_ESPERAS)).rejects.toMatchObject({ status: 412 });
  });

  it("un 412 al primer intento es de verdad: ya existía", async () => {
    const { cliente, peticiones } = preparar(problema(412, "version-distinta"));

    await expect(crearPresupuesto(cliente, "OCIO", 20000)).rejects.toBeInstanceOf(ErrorDeApi);
    expect(peticiones).toHaveLength(1);
  });

  it("cambia el límite con If-Match", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(200, { ...OCIO, limiteMensualCentimos: 5000, version: 2 }));

    await cambiarLimite(cliente, OCIO, 5000);
    expect(peticiones[0]?.cabeceras.get("if-match")).toBe('"1"');
    expect(peticiones[0]?.cabeceras.get("if-none-match")).toBeNull();
  });

  it("elimina con If-Match", async () => {
    const { cliente, peticiones } = preparar(sinContenido());

    await eliminarPresupuesto(cliente, OCIO);
    expect(peticiones[0]?.cabeceras.get("if-match")).toBe('"1"');
  });
});
