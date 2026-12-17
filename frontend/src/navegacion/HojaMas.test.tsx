// La hoja "Más" sola (mejora 03, ronda de correcciones del revisor): el toque en su relleno.
//
// El `<dialog>` no lleva relleno propio: lo lleva un elemento interior, la clase `hoja-mas-cuerpo`
// (la propone este test; el CSS la usa en `estilosCorrecciones.test.ts`). Así, todo lo que se ve de
// la hoja es el interior, y el único toque que llega al propio `<dialog>` es el del fondo. Si el
// relleno fuera del `<dialog>`, un toque en él cerraría la hoja por error.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { HojaMas } from "./HojaMas";

const DESTINOS = [
  { id: "presupuestos", nombre: "Presupuestos" },
  { id: "plantillas", nombre: "Plantillas" },
  { id: "salir", nombre: "Salir" },
];

function pintar(actual = "inicio") {
  const alCerrar = vi.fn();
  render(<HojaMas id="hoja" abierta destinos={DESTINOS} actual={actual} alCerrar={alCerrar} />);
  const dialogo = screen.getByRole("dialog", { name: "Más secciones" });
  if (!(dialogo instanceof HTMLDialogElement)) throw new Error("La hoja «Más» debe ser un <dialog>.");
  return { dialogo, alCerrar };
}

function cuerpoDe(dialogo: HTMLDialogElement): HTMLElement {
  const cuerpo = dialogo.querySelector<HTMLElement>(".hoja-mas-cuerpo");
  if (cuerpo === null) {
    throw new Error("Falta el elemento interior `.hoja-mas-cuerpo` dentro del <dialog>: lleva el relleno de la hoja.");
  }
  return cuerpo;
}

describe("HojaMas: el relleno va en un elemento interior", () => {
  it("el título y las baldosas viven dentro de `.hoja-mas-cuerpo`, y es lo único que hay en el <dialog>", () => {
    const { dialogo } = pintar();

    const cuerpo = cuerpoDe(dialogo);
    expect(cuerpo.contains(screen.getByRole("heading", { name: "Más secciones" }))).toBe(true);
    expect(cuerpo.contains(screen.getByRole("list"))).toBe(true);
    // Nada del contenido queda fuera: un hijo suelto del <dialog> sería otra zona sin relleno.
    expect(Array.from(dialogo.children)).toEqual([cuerpo]);
  });

  it("un toque en el elemento interior no cierra la hoja", async () => {
    const { dialogo, alCerrar } = pintar();

    await userEvent.click(cuerpoDe(dialogo));

    expect(dialogo).toHaveAttribute("open");
    expect(alCerrar).not.toHaveBeenCalled();
  });

  it("un toque en el título no cierra la hoja", async () => {
    const { dialogo, alCerrar } = pintar();

    await userEvent.click(screen.getByRole("heading", { name: "Más secciones" }));

    expect(dialogo).toHaveAttribute("open");
    expect(alCerrar).not.toHaveBeenCalled();
  });

  it("un toque en la lista, entre baldosas, tampoco la cierra", async () => {
    const { dialogo, alCerrar } = pintar();

    await userEvent.click(screen.getByRole("list"));

    expect(dialogo).toHaveAttribute("open");
    expect(alCerrar).not.toHaveBeenCalled();
  });

  it("un toque en el propio <dialog> (el fondo) la cierra y avisa de que no se eligió nada", async () => {
    const { dialogo, alCerrar } = pintar();

    await userEvent.click(dialogo);

    expect(dialogo).not.toHaveAttribute("open");
    expect(alCerrar).toHaveBeenCalledExactlyOnceWith(null);
  });

  it("una baldosa sigue cerrando la hoja con su destino", async () => {
    const { dialogo, alCerrar } = pintar();

    await userEvent.click(screen.getByRole("button", { name: "Plantillas" }));

    expect(dialogo).not.toHaveAttribute("open");
    expect(alCerrar).toHaveBeenCalledExactlyOnceWith("plantillas");
  });
});
