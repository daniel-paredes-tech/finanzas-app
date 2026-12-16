// Las barras por categoría de Resumen. La clase `.barra` es de la barra de navegación (mejora 03,
// tanda 3): las barras del gráfico usan `.barra-grafico`, para que una regla de una no toque a la otra.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { BarrasOrdenadas } from "./BarrasOrdenadas";

describe("BarrasOrdenadas", () => {
  it("cada barra es un <rect> con la clase barra-grafico y ninguno usa la clase barra", () => {
    render(
      <>
        <h3 id="t">Gastos por categoría</h3>
        <BarrasOrdenadas
          etiquetadaPor="t"
          vacio="Sin gastos."
          partes={[
            { codigo: "VIVIENDA", centimos: 80000 },
            { codigo: "OCIO", centimos: 2000 },
          ]}
        />
      </>,
    );

    const lista = screen.getByRole("list", { name: "Gastos por categoría" });
    const rects = lista.querySelectorAll("rect");
    expect(rects).toHaveLength(2);
    for (const rect of rects) {
      expect(rect).toHaveClass("barra-grafico");
      expect(rect).not.toHaveClass("barra");
    }
    expect(lista.querySelector(".barra")).toBeNull();
    // El ancho sigue siendo proporcional al máximo.
    expect(rects[0]).toHaveAttribute("width", "100%");
    expect(rects[1]).toHaveAttribute("width", "2.5%");
  });
});
