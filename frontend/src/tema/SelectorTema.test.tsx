// El selector del color de la app (ADR 0013, "Tema de color").
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { AlmacenEnMemoria } from "../pruebas/almacenEnMemoria";
import { SelectorTema } from "./SelectorTema";
import { leerTemaGuardado } from "./tema";

describe("SelectorTema", () => {
  let almacen: AlmacenEnMemoria;

  beforeEach(() => {
    almacen = new AlmacenEnMemoria();
    delete document.documentElement.dataset.tema;
  });

  it("empieza en verde, con los tres colores con su nombre", () => {
    render(<SelectorTema almacen={almacen} />);

    const grupo = screen.getByRole("group", { name: "Color de la app" });
    expect(grupo).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Verde" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Rosa" })).not.toBeChecked();
    expect(screen.getByRole("radio", { name: "Azul" })).not.toBeChecked();
  });

  it("elegir rosa lo aplica al momento y lo recuerda", async () => {
    render(<SelectorTema almacen={almacen} />);

    await userEvent.click(screen.getByRole("radio", { name: "Rosa" }));

    expect(document.documentElement.dataset.tema).toBe("rosa");
    expect(leerTemaGuardado(almacen)).toBe("rosa");
  });

  it("al volver, marca el que estaba guardado", () => {
    almacen.setItem("finanzas-app.tema", "azul");

    render(<SelectorTema almacen={almacen} />);

    expect(screen.getByRole("radio", { name: "Azul" })).toBeChecked();
  });

  it("se puede cambiar con el teclado (flechas del grupo de radio)", async () => {
    render(<SelectorTema almacen={almacen} />);

    await userEvent.click(screen.getByRole("radio", { name: "Verde" }));
    await userEvent.keyboard("{ArrowRight}");

    expect(screen.getByRole("radio", { name: "Rosa" })).toBeChecked();
    expect(document.documentElement.dataset.tema).toBe("rosa");
  });
});
