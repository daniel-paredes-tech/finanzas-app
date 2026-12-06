// Tests del cliente de transacciones: cabeceras, idempotencia en los reintentos y relectura
// tras un 412 (ADR 0009). Con un fetch falso: sin red ni AWS.
import { describe, expect, it } from "vitest";

import {
  crearFetchFalso,
  type Guion,
  problema,
  respuestaJson,
  sinContenido,
} from "../pruebas/fetchFalso";
import { crearClienteApi } from "./cliente";
import { ErrorDeApi } from "./errores";
import {
  type DatosTransaccion,
  editar,
  eliminar,
  listarMes,
  registrar,
  type Transaccion,
  type TransaccionNueva,
} from "./transacciones";

const API = "https://api.ejemplo";
const ID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f";
const CLAVE = "11111111-2222-4333-8444-555555555555";
const sinEsperar = { esperar: () => Promise.resolve() };

const DATOS: DatosTransaccion = {
  fecha: "2026-12-07",
  tipo: "GASTO",
  importeCentimos: 150,
  categoria: "RESTAURANTES",
  metodoPago: "TARJETA",
  naturalezaGasto: "VARIABLE",
  etiquetas: ["desayuno"],
  nota: null,
};
const NUEVA: TransaccionNueva = { ...DATOS, id: ID };

function guardada(cambios: Partial<Transaccion> = {}): Transaccion {
  return {
    ...DATOS,
    id: ID,
    categoria: "RESTAURANTES",
    naturalezaGasto: "VARIABLE",
    nota: null,
    origen: "MANUAL",
    origenId: null,
    version: 1,
    creadoEn: "2026-12-07T10:00:00Z",
    actualizadoEn: "2026-12-07T10:00:00Z",
    ...cambios,
  };
}

function preparar(...guion: Guion[]) {
  const falso = crearFetchFalso(...guion);
  const cliente = crearClienteApi({
    baseUrl: API,
    obtenerToken: () => Promise.resolve("token-de-prueba"),
    fetch: falso.fetch,
  });
  return { cliente, peticiones: falso.peticiones };
}

describe("cliente", () => {
  it("manda el access token en Authorization", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(200, { mes: "2026-12", transacciones: [], truncado: false }));

    await listarMes(cliente, "2026-12");

    expect(peticiones[0]?.cabeceras.get("authorization")).toBe("Bearer token-de-prueba");
  });

  it("sin sesión no manda Authorization (la API dará 401)", async () => {
    const falso = crearFetchFalso(respuestaJson(401, { message: "Unauthorized" }));
    const cliente = crearClienteApi({ baseUrl: API, obtenerToken: () => Promise.resolve(null), fetch: falso.fetch });

    await expect(listarMes(cliente, "2026-12")).rejects.toMatchObject({ status: 401, tipo: null });
    expect(falso.peticiones[0]?.cabeceras.has("authorization")).toBe(false);
  });
});

describe("listarMes", () => {
  it("pide el mes con sus filtros", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(200, { mes: "2026-12", transacciones: [guardada()], truncado: false }));

    const lista = await listarMes(cliente, "2026-12", { etiqueta: "viaje", metodoPago: "EFECTIVO" });

    expect(lista.transacciones).toHaveLength(1);
    expect(peticiones[0]?.url).toBe(`${API}/v1/transacciones?mes=2026-12&etiqueta=viaje&metodoPago=EFECTIVO`);
  });
});

describe("registrar", () => {
  it("manda la Idempotency-Key y el cuerpo con el id del cliente", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(201, guardada()));

    await expect(registrar(cliente, NUEVA, CLAVE)).resolves.toEqual(guardada());
    expect(peticiones[0]?.metodo).toBe("POST");
    expect(peticiones[0]?.cabeceras.get("idempotency-key")).toBe(CLAVE);
    expect(JSON.parse(peticiones[0]?.cuerpo ?? "")).toEqual(NUEVA);
  });

  it("tras un fallo de red reintenta con la misma clave y el mismo cuerpo (no duplica)", async () => {
    const { cliente, peticiones } = preparar("fallo-de-red", respuestaJson(201, guardada()));

    await registrar(cliente, NUEVA, CLAVE, sinEsperar);

    expect(peticiones).toHaveLength(2);
    expect(peticiones[1]?.cabeceras.get("idempotency-key")).toBe(CLAVE);
    expect(peticiones[1]?.cuerpo).toBe(peticiones[0]?.cuerpo);
  });

  it("un 409 'en curso' se reintenta con la misma clave hasta que termina la primera", async () => {
    const { cliente, peticiones } = preparar(
      "fallo-de-red",
      problema(409, "peticion-en-curso"),
      respuestaJson(201, guardada()),
    );

    await expect(registrar(cliente, NUEVA, CLAVE, sinEsperar)).resolves.toEqual(guardada());
    expect(peticiones.map((p) => p.cabeceras.get("idempotency-key"))).toEqual([CLAVE, CLAVE, CLAVE]);
  });

  it("si sigue 'en curso' tras los reintentos, lo dice (y no se cambia la clave)", async () => {
    const { cliente, peticiones } = preparar(
      problema(409, "peticion-en-curso"),
      problema(409, "peticion-en-curso"),
      problema(409, "peticion-en-curso"),
    );

    await expect(registrar(cliente, NUEVA, CLAVE, sinEsperar)).rejects.toMatchObject({ tipo: "peticion-en-curso" });
    expect(peticiones).toHaveLength(3);
  });

  it("un problem+json es un ErrorDeApi con su tipo", async () => {
    const { cliente } = preparar(problema(422, "clave-de-idempotencia-reutilizada"));

    const error: unknown = await registrar(cliente, NUEVA, CLAVE).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ErrorDeApi);
    expect(error).toMatchObject({ status: 422, tipo: "clave-de-idempotencia-reutilizada" });
  });
});

describe("editar", () => {
  const ref = { fecha: "2026-12-07", id: ID, version: 1 };

  it("manda If-Match con la versión", async () => {
    const { cliente, peticiones } = preparar(respuestaJson(200, guardada({ version: 2 })));

    await editar(cliente, ref, DATOS);

    expect(peticiones[0]?.metodo).toBe("PUT");
    expect(peticiones[0]?.url).toBe(`${API}/v1/transacciones/2026-12-07/${ID}`);
    expect(peticiones[0]?.cabeceras.get("if-match")).toBe('"1"');
  });

  it("un 412 al primer intento es un conflicto de verdad", async () => {
    const { cliente, peticiones } = preparar(problema(412, "version-distinta"));

    await expect(editar(cliente, ref, DATOS)).rejects.toMatchObject({ status: 412 });
    expect(peticiones).toHaveLength(1); // no relee
  });

  it("un 412 tras un reintento, con lo enviado ya guardado, era nuestra edición", async () => {
    const { cliente, peticiones } = preparar(
      "fallo-de-red",
      problema(412, "version-distinta"),
      respuestaJson(200, guardada({ version: 2 })),
    );

    await expect(editar(cliente, ref, DATOS, sinEsperar)).resolves.toMatchObject({ version: 2 });
    expect(peticiones.map((p) => p.metodo)).toEqual(["PUT", "PUT", "GET"]);
  });

  it("un 412 tras un reintento, con otro cambio guardado, es un conflicto", async () => {
    const { cliente } = preparar(
      "fallo-de-red",
      problema(412, "version-distinta"),
      respuestaJson(200, guardada({ version: 2, importeCentimos: 999 })),
    );

    await expect(editar(cliente, ref, DATOS, sinEsperar)).rejects.toMatchObject({ status: 412 });
  });

  it("relee en la ruta nueva si la edición cambia la fecha (ADR 0002)", async () => {
    const movida = { ...DATOS, fecha: "2026-11-28" };
    const { cliente, peticiones } = preparar(
      "fallo-de-red",
      problema(412, "version-distinta"),
      respuestaJson(200, guardada({ fecha: movida.fecha, version: 2 })),
    );

    await editar(cliente, ref, movida, sinEsperar);

    expect(peticiones[2]?.url).toBe(`${API}/v1/transacciones/2026-11-28/${ID}`);
  });
});

describe("eliminar", () => {
  const ref = { fecha: "2026-12-07", id: ID, version: 3 };

  it("manda If-Match y acepta el 204", async () => {
    const { cliente, peticiones } = preparar(sinContenido());

    await eliminar(cliente, ref);

    expect(peticiones[0]?.cabeceras.get("if-match")).toBe('"3"');
  });

  it("un 404 tras un reintento es nuestro propio borrado", async () => {
    const { cliente } = preparar("fallo-de-red", problema(404, "no-encontrada"));

    await expect(eliminar(cliente, ref, sinEsperar)).resolves.toBeUndefined();
  });

  it("un 404 al primer intento es que no existe", async () => {
    const { cliente } = preparar(problema(404, "no-encontrada"));

    await expect(eliminar(cliente, ref)).rejects.toMatchObject({ status: 404, tipo: "no-encontrada" });
  });
});
