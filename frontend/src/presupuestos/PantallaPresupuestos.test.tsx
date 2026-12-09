// La pantalla de presupuestos contra la API falsa en memoria (ADR 0022).
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { Presupuesto } from "../api/presupuestos";
import { ApiFalsa } from "../pruebas/apiFalsa";
import { PantallaPresupuestos } from "./PantallaPresupuestos";

const MES = "2026-12";
const AHORA = "2026-12-09T10:00:00Z";

function presupuesto(categoria: Presupuesto["categoria"], limite: number, version = 1): Presupuesto {
  return { categoria, limiteMensualCentimos: limite, version, creadoEn: AHORA, actualizadoEn: AHORA };
}

function preparar(presupuestos: Presupuesto[], gastado: Record<string, number> = {}) {
  const api = new ApiFalsa();
  api.presupuestos = [...presupuestos];
  api.resumenes.set(MES, {
    mes: MES,
    ingresos: 0,
    gastos: Object.values(gastado).reduce((a, b) => a + b, 0),
    fijos: 0,
    variables: 0,
    tasaAhorroPuntosBasicos: null,
    porCategoria: gastado,
    porMetodoPago: {},
    numTransacciones: 1,
    recalculadoEn: AHORA,
  });
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(<PantallaPresupuestos cliente={cliente} mes={MES} />);
  return api;
}

describe("PantallaPresupuestos", () => {
  it("muestra lo gastado del mes frente a cada límite, con un medidor etiquetado", async () => {
    preparar([presupuesto("OCIO", 20000), presupuesto("ROPA", 5000)], { OCIO: 25000, ROPA: 1000, NOMINA: 999 });

    const ocio = await screen.findByRole("meter", { name: "Ocio" });
    expect(ocio).toHaveAttribute("max", "20000");
    expect(ocio).toHaveAttribute("value", "20000"); // no pasa del máximo: el texto dice cuánto
    const filas = screen.getAllByRole("listitem");
    expect(within(filas[0] ?? document.body).getByText(/250,00 € de 200,00 €/)).toBeInTheDocument();
    expect(within(filas[0] ?? document.body).getByText("te has pasado 50,00 €")).toBeInTheDocument();
    expect(within(filas[1] ?? document.body).getByText(/quedan 40,00 €/)).toBeInTheDocument();
  });

  it("una categoría sin gasto este mes está a cero", async () => {
    preparar([presupuesto("SALUD", 3000)]);

    expect(await screen.findByText(/0,00 € de 30,00 €/)).toBeInTheDocument();
  });

  it("crea un presupuesto con If-None-Match: * en una categoría libre", async () => {
    const usuario = userEvent.setup();
    const api = preparar([presupuesto("OCIO", 20000)]);

    const categoria = await screen.findByLabelText("Categoría");
    expect(within(categoria).queryByRole("option", { name: "Ocio" })).not.toBeInTheDocument();
    await usuario.selectOptions(categoria, "ROPA");
    await usuario.type(screen.getByLabelText("Límite al mes (€)"), "75,50");
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Creado el presupuesto de Ropa.")).toBeInTheDocument();
    const put = api.peticionesA("PUT", /^\/v1\/presupuestos\/ROPA$/);
    expect(put).toHaveLength(1);
    expect(put[0]?.cabeceras.get("if-none-match")).toBe("*");
    expect(put[0]?.cuerpo).toEqual({ limiteMensualCentimos: 7550 });
    expect(await screen.findByRole("meter", { name: "Ropa" })).toBeInTheDocument();
  });

  it("valida el importe antes de enviar", async () => {
    const usuario = userEvent.setup();
    const api = preparar([]);

    await usuario.type(await screen.findByLabelText("Límite al mes (€)"), "abc");
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));

    expect(screen.getByLabelText("Límite al mes (€)")).toHaveAttribute("aria-invalid", "true");
    expect(api.peticionesA("PUT", /presupuestos/)).toHaveLength(0);
  });

  it("cambia el límite con If-Match", async () => {
    const usuario = userEvent.setup();
    const api = preparar([presupuesto("OCIO", 20000, 3)]);

    await usuario.click(await screen.findByRole("button", { name: "Cambiar el límite de Ocio" }));
    const campo = screen.getByLabelText("Nuevo límite de Ocio (€)");
    await usuario.clear(campo);
    await usuario.type(campo, "300");
    await usuario.click(within(screen.getByRole("form", { name: "Nuevo límite de Ocio" })).getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Guardado el límite de Ocio.")).toBeInTheDocument();
    expect(api.peticionesA("PUT", /OCIO/)[0]?.cabeceras.get("if-match")).toBe('"3"');
    expect(api.presupuestos[0]?.limiteMensualCentimos).toBe(30000);
  });

  it("si cambió en otro dispositivo, avisa y recarga", async () => {
    const usuario = userEvent.setup();
    const api = preparar([presupuesto("OCIO", 20000)]);

    await usuario.click(await screen.findByRole("button", { name: "Cambiar el límite de Ocio" }));
    api.presupuestos = [presupuesto("OCIO", 9900, 2)]; // otro dispositivo
    await usuario.clear(screen.getByLabelText("Nuevo límite de Ocio (€)"));
    await usuario.type(screen.getByLabelText("Nuevo límite de Ocio (€)"), "300");
    await usuario.click(within(screen.getByRole("form", { name: "Nuevo límite de Ocio" })).getByRole("button", { name: "Guardar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Ha cambiado en otro dispositivo");
    await waitFor(() => {
      expect(api.peticionesA("GET", /^\/v1\/presupuestos$/)).toHaveLength(2);
    });
  });

  it("borra tras confirmar, con If-Match", async () => {
    const usuario = userEvent.setup();
    const api = preparar([presupuesto("OCIO", 20000, 2)]);

    await usuario.click(await screen.findByRole("button", { name: "Borrar el presupuesto de Ocio" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar" }));

    expect(await screen.findByText("Borrado el presupuesto de Ocio.")).toBeInTheDocument();
    expect(api.peticionesA("DELETE", /OCIO/)[0]?.cabeceras.get("if-match")).toBe('"2"');
    expect(api.presupuestos).toEqual([]);
  });

  it("con las 12 categorías ya presupuestadas no ofrece crear otro", async () => {
    const todas = ["VIVIENDA", "SUMINISTROS", "ALIMENTACION", "RESTAURANTES", "TRANSPORTE", "SALUD", "OCIO", "ROPA", "SUSCRIPCIONES", "EDUCACION", "REGALOS", "OTROS_GASTOS"] as const;
    preparar(todas.map((c) => presupuesto(c, 100)));

    expect(await screen.findAllByRole("meter")).toHaveLength(12);
    expect(screen.queryByText("Nuevo presupuesto")).not.toBeInTheDocument();
  });
});
