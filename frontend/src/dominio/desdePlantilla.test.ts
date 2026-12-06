import { describe, expect, it } from "vitest";

import type { Plantilla } from "../api/plantillas";
import type { Transaccion } from "../api/transacciones";
import { metodoParaTipo, transaccionDesdePlantilla, ultimoMetodoUsado } from "./desdePlantilla";

const AHORA = "2026-12-07T09:00:00Z";

function movimiento(tipo: Transaccion["tipo"], metodoPago: Transaccion["metodoPago"]): Transaccion {
  return {
    id: "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
    fecha: "2026-12-05",
    tipo,
    importeCentimos: 100,
    categoria: tipo === "GASTO" ? "OCIO" : "NOMINA",
    metodoPago,
    naturalezaGasto: tipo === "GASTO" ? "VARIABLE" : null,
    etiquetas: [],
    nota: null,
    origen: "MANUAL",
    origenId: null,
    version: 1,
    creadoEn: AHORA,
    actualizadoEn: AHORA,
  };
}

const NOMINA: Plantilla = {
  id: "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d",
  nombre: "Nómina",
  tipo: "INGRESO",
  importeCentimos: 180000,
  categoria: "NOMINA",
  metodoPago: null,
  naturalezaGasto: null,
  etiquetas: [],
  orden: 0,
  version: 1,
  creadoEn: AHORA,
  actualizadoEn: AHORA,
};

describe("método por defecto", () => {
  it("el último usado sale del último gasto, no de un ingreso", () => {
    // La lista llega de la más reciente a la más antigua: primero la nómina, luego el café.
    expect(ultimoMetodoUsado([movimiento("INGRESO", "TRANSFERENCIA"), movimiento("GASTO", "BIZUM")])).toBe("BIZUM");
    expect(ultimoMetodoUsado([movimiento("INGRESO", "TRANSFERENCIA")])).toBe("TARJETA");
  });

  it("un ingreso, por defecto, por transferencia", () => {
    expect(metodoParaTipo("GASTO", "EFECTIVO")).toBe("EFECTIVO");
    expect(metodoParaTipo("INGRESO", "EFECTIVO")).toBe("TRANSFERENCIA");
  });

  it("una plantilla de ingreso sin método registra por transferencia", () => {
    const nueva = transaccionDesdePlantilla(NOMINA, { id: "x", fecha: "2026-12-07", metodoPorDefecto: "BIZUM" });

    expect(nueva).toMatchObject({ metodoPago: "TRANSFERENCIA", origen: "PLANTILLA", origenId: NOMINA.id });
  });
});
