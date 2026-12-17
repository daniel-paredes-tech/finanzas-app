// Ingresos frente a gastos (mejora 03, plan 4.6 y test F1). Las dos series se distinguen por
// clase (`serie-ingresos` y `serie-gastos`), no por el tono: el CSS les da relleno liso a una y
// relleno claro con trazo a la otra, y la leyenda dibuja las mismas dos muestras y lo dice en texto.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { MesDeLaEvolucion } from "../api/informes";
import { GraficoIngresosGastos } from "./GraficoIngresosGastos";

const MESES: MesDeLaEvolucion[] = [
  { mes: "2026-10", ingresos: 200000, gastos: 150000, tasaAhorroPuntosBasicos: 2500 },
  { mes: "2026-11", ingresos: 0, gastos: 30000, tasaAhorroPuntosBasicos: null },
  { mes: "2026-12", ingresos: 210000, gastos: 85000, tasaAhorroPuntosBasicos: 5950 },
];

describe("GraficoIngresosGastos (F1)", () => {
  it("cada mes tiene una barra de ingresos (serie-ingresos) y una de gastos (serie-gastos)", () => {
    render(<GraficoIngresosGastos meses={MESES} />);

    const grafico = screen.getByRole("group", { name: "Ingresos y gastos por mes" });
    const ingresos = grafico.querySelectorAll(".serie-ingresos");
    const gastos = grafico.querySelectorAll(".serie-gastos");
    expect(ingresos).toHaveLength(MESES.length);
    expect(gastos).toHaveLength(MESES.length);
    // Una barra es de una serie o de la otra, nunca de las dos.
    for (const barra of ingresos) expect(barra).not.toHaveClass("serie-gastos");
    for (const barra of gastos) expect(barra).not.toHaveClass("serie-ingresos");
    // Todo el aspecto sale del CSS: ni estilos en línea ni trazo escrito en el marcado.
    expect(grafico.querySelectorAll("[style]")).toHaveLength(0);
    expect(grafico.querySelectorAll(".serie-gastos[stroke], .serie-ingresos[stroke], .serie-gastos[fill], .serie-ingresos[fill]")).toHaveLength(0);
  });

  it("dentro de cada mes, la barra de ingresos va primero y la de gastos después", () => {
    render(<GraficoIngresosGastos meses={MESES} />);

    const grafico = screen.getByRole("group", { name: "Ingresos y gastos por mes" });
    for (const mes of grafico.querySelectorAll(".grupo-mes")) {
      const orden = [...mes.querySelectorAll(".serie-ingresos, .serie-gastos")].map((e) =>
        e.classList.contains("serie-ingresos") ? "ingresos" : "gastos",
      );
      expect(orden).toEqual(["ingresos", "gastos"]);
    }
  });

  it("la leyenda dice 'Ingresos' y 'Gastos' en texto y sus muestras llevan las mismas clases que las barras", () => {
    render(<GraficoIngresosGastos meses={MESES} />);

    const leyenda = screen.getByRole("list", { name: "Leyenda" });
    const [ingresos, gastos] = within(leyenda).getAllByRole("listitem");
    expect(within(leyenda).getAllByRole("listitem")).toHaveLength(2);
    expect(ingresos).toHaveTextContent(/^Ingresos$/);
    expect(gastos).toHaveTextContent(/^Gastos$/);

    const grafico = screen.getByRole("group", { name: "Ingresos y gastos por mes" });
    const claseDeLaBarra = (serie: string) => grafico.querySelector(`.${serie}`)?.getAttribute("class");
    const muestra = (item: HTMLElement | undefined) => item?.querySelector("svg > *");
    expect(muestra(ingresos)?.getAttribute("class")).toBe("serie-ingresos");
    expect(muestra(gastos)?.getAttribute("class")).toBe("serie-gastos");
    expect(muestra(ingresos)?.getAttribute("class")).toBe(claseDeLaBarra("serie-ingresos"));
    expect(muestra(gastos)?.getAttribute("class")).toBe(claseDeLaBarra("serie-gastos"));
  });

  it("sin meses con datos no se rompe: sigue la leyenda con sus dos muestras", () => {
    render(<GraficoIngresosGastos meses={[]} />);

    const leyenda = screen.getByRole("list", { name: "Leyenda" });
    expect(leyenda.querySelectorAll(".serie-ingresos")).toHaveLength(1);
    expect(leyenda.querySelectorAll(".serie-gastos")).toHaveLength(1);
  });
});
