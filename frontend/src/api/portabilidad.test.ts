// El cliente de la portabilidad de datos (mejora 05, ADR 0036): rutas, Idempotency-Key en los tres
// POST y que un 429 (cupo del día) llega como error, sin reintento automático.
//
// Interfaz que fija este test (frontend/src/api/portabilidad.ts):
//   pedirExportacion(cliente, id, clave)                  POST /v1/portabilidad/exportaciones
//   obtenerExportacion(cliente, id)                       GET  /v1/portabilidad/exportaciones/{id}
//   pedirUrlDeSubidaDePortabilidad(cliente, id, clave)    POST /v1/portabilidad/importaciones/url-subida
//   obtenerImportacionDePortabilidad(cliente, id)         GET  /v1/portabilidad/importaciones/{id}
//   confirmarImportacionDePortabilidad(cliente, id, clave) POST .../{id}/confirmar (sin cuerpo)
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "./cliente";
import {
  confirmarImportacionDePortabilidad,
  obtenerExportacion,
  obtenerImportacionDePortabilidad,
  pedirExportacion,
  pedirUrlDeSubidaDePortabilidad,
} from "./portabilidad";
import { crearFetchFalso, problema, respuestaJson } from "../pruebas/fetchFalso";

const ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f";
const CLAVE = "11111111-2222-4333-8444-555555555555";

const EXPORTACION = {
  id: ID,
  estado: "PREPARANDO",
  creadaEn: "2026-12-20T10:00:00Z",
  listaEn: null,
  recuento: null,
  tamanoBytes: null,
  urlDescarga: null,
  urlCaducaEn: null,
  motivoFallo: null,
};
const IMPORTACION = {
  id: ID,
  estado: "CONFIRMADA",
  creadaEn: "2026-12-20T10:00:00Z",
  resumen: null,
  motivoRechazo: null,
  confirmableHasta: null,
  resultados: null,
};

function preparar(...guion: Parameters<typeof crearFetchFalso>) {
  const { fetch, peticiones } = crearFetchFalso(...guion);
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch });
  return { cliente, peticiones };
}

describe("api/portabilidad", () => {
  it("pide la exportación con su id y su Idempotency-Key", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(202, EXPORTACION));

    const creada = await pedirExportacion(cliente, ID, CLAVE);

    expect(creada.estado).toBe("PREPARANDO");
    expect(peticiones).toHaveLength(1);
    expect(peticiones[0]?.metodo).toBe("POST");
    expect(peticiones[0]?.url).toBe("https://api.ejemplo/v1/portabilidad/exportaciones");
    expect(peticiones[0]?.cabeceras.get("idempotency-key")).toBe(CLAVE);
    expect(JSON.parse(peticiones[0]?.cuerpo ?? "")).toEqual({ id: ID });
  });

  it("consulta una exportación por su id", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(200, EXPORTACION));

    await obtenerExportacion(cliente, ID);

    expect(peticiones[0]?.metodo).toBe("GET");
    expect(peticiones[0]?.url).toBe(`https://api.ejemplo/v1/portabilidad/exportaciones/${ID}`);
  });

  it("pide la URL de subida con su id y su Idempotency-Key", async () => {
    const subida = { id: ID, url: "https://subida.ejemplo/", campos: { key: "k" }, caducaEn: "2026-12-20T10:05:00Z", tamanoMaximoBytes: 5242880 };
    const { cliente, peticiones } = preparar(respuestaJson(201, subida));

    const url = await pedirUrlDeSubidaDePortabilidad(cliente, ID, CLAVE);

    expect(url.tamanoMaximoBytes).toBe(5242880);
    expect(peticiones[0]?.url).toBe("https://api.ejemplo/v1/portabilidad/importaciones/url-subida");
    expect(peticiones[0]?.cabeceras.get("idempotency-key")).toBe(CLAVE);
    expect(JSON.parse(peticiones[0]?.cuerpo ?? "")).toEqual({ id: ID });
  });

  it("consulta una importación por su id", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(200, IMPORTACION));

    await obtenerImportacionDePortabilidad(cliente, ID);

    expect(peticiones[0]?.url).toBe(`https://api.ejemplo/v1/portabilidad/importaciones/${ID}`);
  });

  it("confirma con su Idempotency-Key y sin cuerpo", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(202, IMPORTACION));

    const confirmada = await confirmarImportacionDePortabilidad(cliente, ID, CLAVE);

    expect(confirmada.estado).toBe("CONFIRMADA");
    expect(peticiones[0]?.metodo).toBe("POST");
    expect(peticiones[0]?.url).toBe(`https://api.ejemplo/v1/portabilidad/importaciones/${ID}/confirmar`);
    expect(peticiones[0]?.cabeceras.get("idempotency-key")).toBe(CLAVE);
    expect(peticiones[0]?.cuerpo).toBe("");
  });

  it("repetir con la misma clave tras un fallo de red envía la misma clave y el mismo id", async () => {
    const { cliente, peticiones } = preparar("fallo-de-red", respuestaJson(202, EXPORTACION));

    await pedirExportacion(cliente, ID, CLAVE, { esperar: () => Promise.resolve() });

    expect(peticiones).toHaveLength(2);
    expect(peticiones.map((p) => p.cabeceras.get("idempotency-key"))).toEqual([CLAVE, CLAVE]);
    expect(peticiones.map((p) => JSON.parse(p.cuerpo) as unknown)).toEqual([{ id: ID }, { id: ID }]);
  });

  it("un 429 (cupo del día) llega como error y no se reintenta", async () => {
    const { cliente, peticiones } = preparar(problema(429, "cupo-agotado"));

    await expect(pedirExportacion(cliente, ID, CLAVE, { esperar: () => Promise.resolve() })).rejects.toMatchObject({
      status: 429,
      tipo: "cupo-agotado",
    });

    expect(peticiones).toHaveLength(1);
  });

  it("un 409 (conflicto) y un 422 (clave reutilizada) llegan como error", async () => {
    for (const [status, codigo] of [
      [409, "conflicto"],
      [422, "clave-de-idempotencia-reutilizada"],
    ] as const) {
      const { cliente } = preparar(problema(status, codigo));

      await expect(confirmarImportacionDePortabilidad(cliente, ID, CLAVE)).rejects.toMatchObject({ status });
    }
  });
});
