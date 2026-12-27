// Pulsar una categoría en Resumen despliega sus movimientos (mejora 07), contra la API falsa.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { ResumenDelMes } from "../api/informes";
import type { Transaccion } from "../api/transacciones";
import { ApiFalsa, problemaFalso } from "../pruebas/apiFalsa";
import { PantallaResumen } from "./PantallaResumen";

const AHORA = "2026-12-07T09:00:00Z";

function resumen(mes: string, porCategoria: Record<string, number>): ResumenDelMes {
  return {
    mes,
    ingresos: 200000,
    gastos: 32000,
    fijos: 0,
    variables: 32000,
    porCategoria,
    porMetodoPago: { TARJETA: 32000 },
    tasaAhorroPuntosBasicos: 8400,
    numTransacciones: 4,
    recalculadoEn: AHORA,
  };
}

function gasto(id: number, fecha: string, importeCentimos: number, cambios: Partial<Transaccion> = {}): Transaccion {
  return {
    id: `9e8d7c6b-5a4f-4e3d-8c2b-00000000000${String(id)}`,
    fecha,
    tipo: "GASTO",
    importeCentimos,
    categoria: "REGALOS",
    metodoPago: "TARJETA",
    naturalezaGasto: "VARIABLE",
    etiquetas: [],
    nota: null,
    origen: "MANUAL",
    origenId: null,
    version: 1,
    creadoEn: AHORA,
    actualizadoEn: AHORA,
    ...cambios,
  };
}

function preparar() {
  const api = new ApiFalsa();
  api.resumenes.set("2026-12", resumen("2026-12", { REGALOS: 30000, OCIO: 2000, NOMINA: 200000 }));
  api.resumenes.set("2026-11", resumen("2026-11", { REGALOS: 1500 }));
  api.transacciones = [
    gasto(1, "2026-12-03", 10000),
    gasto(2, "2026-12-09", 20000, { nota: "<b>Cumple</b>", metodoPago: "BIZUM" }),
    gasto(3, "2026-12-04", 2000, { categoria: "OCIO" }),
    gasto(4, "2026-12-01", 200000, { tipo: "INGRESO", categoria: "NOMINA", naturalezaGasto: null, metodoPago: "TRANSFERENCIA" }),
    gasto(5, "2026-11-20", 1500),
  ];
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(<PantallaResumen cliente={cliente} mesInicial="2026-12" hoy="2026-12-10" />);
  return { api };
}

const boton = (nombre: RegExp) => screen.findByRole("button", { name: nombre });
const detalle = (nombre: string) => screen.findByRole("list", { name: nombre });

function textos(lista: HTMLElement): string[] {
  return within(lista)
    .getAllByRole("listitem")
    .map((li) => li.textContent.replace(/\s/g, " "));
}

describe("los movimientos de una categoría en Resumen", () => {
  it("no pide los movimientos hasta que se pulsa", async () => {
    const { api } = preparar();
    expect(await boton(/^Regalos/)).toHaveAttribute("aria-expanded", "false");
    expect(api.peticionesA("GET", /transacciones/)).toHaveLength(0);
  });

  it("al pulsar salen solo los suyos, del más reciente al más antiguo, con fecha, importe, método y nota", async () => {
    preparar();
    await userEvent.click(await boton(/^Regalos/));

    const filas = textos(await detalle("Movimientos de Regalos"));
    expect(filas).toHaveLength(2);
    expect(filas[0]).toContain("09/12");
    expect(filas[0]).toContain("200,00 €");
    expect(filas[0]).toContain("Bizum");
    expect(filas[0]).toContain("<b>Cumple</b>");
    expect(filas[1]).toContain("03/12");
    expect(await boton(/^Regalos/)).toHaveAttribute("aria-expanded", "true");
  });

  it("volver a pulsar lo cierra, y abrir otra categoría (también de ingreso) cierra la anterior", async () => {
    preparar();
    await userEvent.click(await boton(/^Regalos/));
    await detalle("Movimientos de Regalos");
    await userEvent.click(await boton(/^Regalos/));
    expect(screen.queryByRole("list", { name: "Movimientos de Regalos" })).toBeNull();

    await userEvent.click(await boton(/^Regalos/));
    await userEvent.click(await boton(/^Nómina/));
    expect(textos(await detalle("Movimientos de Nómina"))).toHaveLength(1);
    expect(screen.queryByRole("list", { name: "Movimientos de Regalos" })).toBeNull();
  });

  it("al cambiar de mes enseña los de ese mes", async () => {
    preparar();
    await userEvent.click(await boton(/^Regalos/));
    await detalle("Movimientos de Regalos");
    await userEvent.click(screen.getByRole("button", { name: /Mes anterior/ }));

    await waitFor(() => {
      expect(textos(screen.getByRole("list", { name: "Movimientos de Regalos" }))[0]).toContain("20/11");
    });
  });

  it("Actualizar vuelve a pedir también el detalle", async () => {
    const { api } = preparar();
    await userEvent.click(await boton(/^Regalos/));
    await detalle("Movimientos de Regalos");
    await userEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    await waitFor(() => {
      expect(api.peticionesA("GET", /transacciones/)).toHaveLength(2);
    });
  });

  it("un error de la API se explica dentro del detalle, sin perder el resumen", async () => {
    const { api } = preparar();
    api.preparar("GET", /transacciones/, () => problemaFalso(429, "demasiadas-peticiones"));
    await userEvent.click(await boton(/^Regalos/));

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(await boton(/^Ocio/)).toBeInTheDocument();
  });

  it("si ya no queda ninguno (el resumen va unos segundos por detrás), lo dice", async () => {
    const { api } = preparar();
    api.transacciones = [];
    await userEvent.click(await boton(/^Regalos/));
    expect(await screen.findByText(/No hay movimientos de Regalos/)).toBeInTheDocument();
  });

  it("los métodos de pago no son botones", async () => {
    preparar();
    const metodos = await screen.findByRole("list", { name: "Gastos por método de pago" });
    expect(within(metodos).queryByRole("button")).toBeNull();
  });
});
