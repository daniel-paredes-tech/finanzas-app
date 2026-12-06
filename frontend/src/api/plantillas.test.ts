// Tests del cliente de plantillas (con un fetch falso).
import { describe, expect, it } from "vitest";

import { crearFetchFalso, type Guion, problema, respuestaJson } from "../pruebas/fetchFalso";
import { crearClienteApi } from "./cliente";
import {
  crearPlantilla,
  type DatosPlantilla,
  editarPlantilla,
  listarPlantillas,
  type Plantilla,
  type PlantillaNueva,
} from "./plantillas";

const ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d";
const CLAVE = "11111111-2222-4333-8444-555555555555";

const DATOS: DatosPlantilla = {
  nombre: "Café",
  tipo: "GASTO",
  importeCentimos: 150,
  categoria: "RESTAURANTES",
  metodoPago: "TARJETA",
  naturalezaGasto: "VARIABLE",
  etiquetas: [],
  orden: 0,
};
const NUEVA: PlantillaNueva = { ...DATOS, id: ID };
const GUARDADA: Plantilla = {
  ...NUEVA,
  categoria: "RESTAURANTES",
  importeCentimos: 150,
  metodoPago: "TARJETA",
  naturalezaGasto: "VARIABLE",
  etiquetas: [],
  orden: 0,
  version: 1,
  creadoEn: "2026-12-07T10:00:00Z",
  actualizadoEn: "2026-12-07T10:00:00Z",
};

function preparar(...guion: Guion[]) {
  const falso = crearFetchFalso(...guion);
  const cliente = crearClienteApi({
    baseUrl: "https://api.ejemplo",
    obtenerToken: () => Promise.resolve("t"),
    fetch: falso.fetch,
  });
  return { cliente, peticiones: falso.peticiones };
}

describe("plantillas", () => {
  it("lista y devuelve el array", async () => {
    const { cliente } = preparar(respuestaJson(200, { plantillas: [GUARDADA] }));

    await expect(listarPlantillas(cliente)).resolves.toEqual([GUARDADA]);
  });

  it("crea con Idempotency-Key, y reintenta igual tras un fallo de red", async () => {
    const { cliente, peticiones } = preparar("fallo-de-red", respuestaJson(201, GUARDADA));

    await crearPlantilla(cliente, NUEVA, CLAVE, { esperar: () => Promise.resolve() });

    expect(peticiones.map((p) => p.cabeceras.get("idempotency-key"))).toEqual([CLAVE, CLAVE]);
  });

  it("un 409 'en curso' al crear se reintenta con la misma clave", async () => {
    const { cliente, peticiones } = preparar(problema(409, "peticion-en-curso"), respuestaJson(201, GUARDADA));

    await expect(crearPlantilla(cliente, NUEVA, CLAVE, { esperar: () => Promise.resolve() })).resolves.toEqual(GUARDADA);
    expect(peticiones.map((p) => p.cabeceras.get("idempotency-key"))).toEqual([CLAVE, CLAVE]);
  });

  it("el límite de 30 llega como limite-alcanzado", async () => {
    const { cliente } = preparar(problema(409, "limite-alcanzado"));

    await expect(crearPlantilla(cliente, NUEVA, CLAVE)).rejects.toMatchObject({
      status: 409,
      tipo: "limite-alcanzado",
    });
  });

  it("edita con If-Match y relee tras un 412 en un reintento", async () => {
    const { cliente, peticiones } = preparar(
      "fallo-de-red",
      problema(412, "version-distinta"),
      respuestaJson(200, { ...GUARDADA, version: 2 }),
    );

    const editada = await editarPlantilla(cliente, { id: ID, version: 1 }, DATOS, {
      esperar: () => Promise.resolve(),
    });

    expect(editada.version).toBe(2);
    expect(peticiones[0]?.cabeceras.get("if-match")).toBe('"1"');
    expect(peticiones.map((p) => p.metodo)).toEqual(["PUT", "PUT", "GET"]);
  });
});
