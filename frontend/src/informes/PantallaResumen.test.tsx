// La pantalla Resumen contra la API falsa en memoria.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { ResumenDelMes } from "../api/informes";
import { ApiFalsa, problemaFalso } from "../pruebas/apiFalsa";
import { PantallaResumen } from "./PantallaResumen";

const DICIEMBRE: ResumenDelMes = {
  mes: "2026-12",
  ingresos: 200000,
  gastos: 85000,
  fijos: 80000,
  variables: 5000,
  porCategoria: { NOMINA: 200000, VIVIENDA: 80000, RESTAURANTES: 3000, OCIO: 2000, MASCOTAS: 0 + 1 },
  porMetodoPago: { TRANSFERENCIA: 80000, TARJETA: 5000 },
  tasaAhorroPuntosBasicos: 5750,
  numTransacciones: 5,
  recalculadoEn: "2026-12-07T09:30:00Z",
};

function preparar(resumenes: ResumenDelMes[] = [DICIEMBRE]) {
  const api = new ApiFalsa();
  for (const r of resumenes) api.resumenes.set(r.mes, r);
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(<PantallaResumen cliente={cliente} mesInicial="2026-12" />);
  return { api };
}

const texto = (t: string | null) => (t ?? "").replace(/\s/g, " ");

describe("PantallaResumen", () => {
  it("muestra la tasa de ahorro y las cifras del mes", async () => {
    preparar();

    expect(await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" })).toBeInTheDocument();
    expect(texto(document.querySelector(".cifra-valor")?.textContent ?? null)).toBe("57,5 %");
    const lista = document.querySelector<HTMLElement>(".cifras");
    if (lista === null) throw new Error("Faltan las cifras del mes.");
    const cifras = within(lista);
    expect(texto(cifras.getByText("Ingresos").nextElementSibling?.textContent ?? null)).toBe("2000,00 €");
    expect(texto(cifras.getByText("Fijos").nextElementSibling?.textContent ?? null)).toBe("800,00 €");
    expect(screen.getByText(/5 movimientos/)).toBeInTheDocument();
  });

  it("los gastos por categoría van de mayor a menor y sin las de ingreso", async () => {
    preparar();

    const lista = await screen.findByRole("list", { name: "Gastos por categoría" });
    const nombres = within(lista)
      .getAllByRole("listitem")
      .map((li) => li.querySelector(".barras-nombre")?.textContent);
    // Una categoría que la web no conoce se muestra con su código (informes no copia catálogos).
    expect(nombres).toEqual(["Vivienda", "Restaurantes", "Ocio", "MASCOTAS"]);
    const ingresos = screen.getByRole("list", { name: "Ingresos por categoría" });
    expect(within(ingresos).getByText("Nómina")).toBeInTheDocument();
  });

  it("un mes sin datos lo dice, sin tasa", async () => {
    preparar([]);

    expect(await screen.findByText("Aún no hay resumen de este mes.", { exact: false })).toBeInTheDocument();
    expect(document.querySelector(".cifra-valor")?.textContent).toBe("—");
    expect(screen.getAllByText("Sin gastos este mes.")).toHaveLength(2);
  });

  it("avisa si se ha gastado más de lo ingresado", async () => {
    preparar([{ ...DICIEMBRE, gastos: 250000, tasaAhorroPuntosBasicos: -2500 }]);

    expect(await screen.findByText(/has gastado más de lo que has ingresado/)).toBeInTheDocument();
  });

  it("cambiar de mes pide el resumen y la evolución de ese mes", async () => {
    const { api } = preparar();
    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });

    await userEvent.click(screen.getByRole("button", { name: "← Mes anterior" }));

    expect(await screen.findByRole("heading", { name: /noviembre de 2026/ })).toBeInTheDocument();
    expect(api.peticionesA("GET", /resumen\?mes=2026-11$/)).toHaveLength(1);
    expect(api.peticionesA("GET", /evolucion\?hasta=2026-11&meses=6$/)).toHaveLength(1);
  });

  it("actualizar vuelve a leer el resumen", async () => {
    const { api } = preparar();
    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });

    await userEvent.click(screen.getByRole("button", { name: "Actualizar" }));

    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });
    expect(api.peticionesA("GET", /resumen\?mes=2026-12$/).length).toBeGreaterThanOrEqual(2);
  });

  it("la evolución tiene una tabla con los 6 meses", async () => {
    preparar([DICIEMBRE, { ...DICIEMBRE, mes: "2026-10", tasaAhorroPuntosBasicos: 1000 }]);

    const tabla = await screen.findByRole("table", { name: "Evolución mes a mes" });
    const filas = within(tabla).getAllByRole("row").slice(1);
    expect(filas.map((f) => within(f).getByRole("rowheader").textContent)).toEqual([
      "jul 2026",
      "ago 2026",
      "sept 2026",
      "oct 2026",
      "nov 2026",
      "dic 2026",
    ]);
    expect(texto(filas[3]?.lastElementChild?.textContent ?? null)).toBe("10 %");
    expect(filas[4]?.lastElementChild?.textContent).toBe("—");
  });

  it("cada mes del gráfico se puede enfocar y dice sus valores", async () => {
    preparar();

    const grupo = await screen.findByRole("group", { name: "Ingresos y gastos por mes" });
    const diciembre = within(grupo).getByLabelText(/diciembre de 2026: ingresos/);
    expect(diciembre).toHaveAttribute("tabindex", "0");
    expect(texto(diciembre.getAttribute("aria-label"))).toBe(
      "diciembre de 2026: ingresos 2000,00 €, gastos 850,00 €",
    );
  });

  it("un error de la API se muestra", async () => {
    const { api } = (() => {
      const api = new ApiFalsa();
      api.preparar("GET", /resumen/, () => problemaFalso(500, "error-interno"));
      const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
      render(<PantallaResumen cliente={cliente} mesInicial="2026-12" />);
      return { api };
    })();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(api.peticionesA("GET", /resumen/).length).toBeGreaterThanOrEqual(1);
  });
});
