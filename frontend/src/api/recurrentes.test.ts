// Tests del cliente de recurrentes (con un fetch falso): la relectura tras un 412.
import { describe, expect, it } from "vitest";

import { crearFetchFalso, type Guion, problema, respuestaJson } from "../pruebas/fetchFalso";
import { crearClienteApi } from "./cliente";
import { type DatosRecurrente, editarRecurrente, type Recurrente } from "./recurrentes";

const ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d";
const AHORA = "2026-12-09T10:00:00Z";
const DATOS: DatosRecurrente = {
  nombre: "Alquiler",
  tipo: "GASTO",
  importeCentimos: 80000,
  categoria: "VIVIENDA",
  metodoPago: "TRANSFERENCIA",
  naturalezaGasto: "FIJO",
  diaDelMes: 1,
  activo: true,
  etiquetas: ["casa", "Hogar"],
};
const GUARDADO: Recurrente = {
  id: ID,
  nombre: "Alquiler",
  tipo: "GASTO",
  importeCentimos: 80000,
  categoria: "VIVIENDA",
  metodoPago: "TRANSFERENCIA",
  naturalezaGasto: "FIJO",
  diaDelMes: 1,
  activo: true,
  etiquetas: ["casa", "hogar"],
  ultimoMesGenerado: null,
  version: 2,
  creadoEn: AHORA,
  actualizadoEn: AHORA,
};
const sinEsperar = { esperar: () => Promise.resolve() };

function preparar(...guion: Guion[]) {
  const falso = crearFetchFalso(...guion);
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: falso.fetch });
  return { cliente, peticiones: falso.peticiones };
}

describe("editarRecurrente", () => {
  it("tras un 412 en un reintento, lo releído con las mismas etiquetas es lo enviado", async () => {
    const { cliente, peticiones } = preparar("fallo-de-red", problema(412, "version-distinta"), respuestaJson(200, GUARDADO));

    const editado = await editarRecurrente(cliente, { id: ID, version: 1 }, DATOS, sinEsperar);

    expect(editado.version).toBe(2);
    expect(peticiones.map((p) => p.metodo)).toEqual(["PUT", "PUT", "GET"]);
  });

  it("si lo releído tiene otras etiquetas (la versión la subió la marca del mes), es un conflicto", async () => {
    const { cliente } = preparar(
      "fallo-de-red",
      problema(412, "version-distinta"),
      respuestaJson(200, { ...GUARDADO, etiquetas: [], ultimoMesGenerado: "2026-12" }),
    );

    await expect(editarRecurrente(cliente, { id: ID, version: 1 }, DATOS, sinEsperar)).rejects.toMatchObject({ status: 412 });
  });
});
