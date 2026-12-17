// La simulación de <dialog> de `preparacion.ts` (jsdom no trae showModal ni close). Los tests de
// navegación (mejora 03, test C) dependen de ella, así que se comprueba qué hace y qué no:
// - hace: `open`, el evento `close`, `returnValue`, el foco dentro y su devolución al cerrar;
// - no hace (y los tests de C no deben fingir que sí): volver inerte el fondo.
import { describe, expect, it, vi } from "vitest";

function boton(id: string, texto: string, autofocus = false): HTMLButtonElement {
  const b = document.createElement("button");
  b.id = id;
  b.textContent = texto;
  if (autofocus) b.setAttribute("autofocus", "");
  return b;
}

function crear() {
  document.body.replaceChildren();
  const abre = boton("abre", "Abrir");
  const dialogo = document.createElement("dialog");
  dialogo.setAttribute("aria-label", "Hoja");
  dialogo.append(boton("uno", "Uno"), boton("dos", "Dos", true));
  document.body.append(abre, dialogo);
  return { abre, dialogo };
}

describe("simulación de <dialog> en jsdom", () => {
  it("showModal abre el diálogo y close lo cierra lanzando el evento close una vez", () => {
    const { dialogo } = crear();
    const alCerrar = vi.fn();
    dialogo.addEventListener("close", alCerrar);

    dialogo.showModal();
    expect(dialogo.open).toBe(true);

    dialogo.close("hecho");
    expect(dialogo.open).toBe(false);
    expect(dialogo.returnValue).toBe("hecho");
    expect(alCerrar).toHaveBeenCalledTimes(1);
  });

  it("close sobre un diálogo cerrado no hace nada (no lanza close), como en el navegador", () => {
    const { dialogo } = crear();
    const alCerrar = vi.fn();
    dialogo.addEventListener("close", alCerrar);

    dialogo.close();
    expect(alCerrar).not.toHaveBeenCalled();
  });

  it("showModal sobre un diálogo ya abierto lanza InvalidStateError, como en el navegador", () => {
    const { dialogo } = crear();
    dialogo.showModal();
    expect(() => {
      dialogo.showModal();
    }).toThrow(expect.objectContaining({ name: "InvalidStateError" }) as Error);
  });

  it("showModal lleva el foco al elemento con autofocus, o al primero, y al cerrar lo devuelve a quien lo tenía", () => {
    const { abre, dialogo } = crear();
    abre.focus();

    dialogo.showModal();
    expect(document.querySelector("#dos")).toHaveFocus();

    dialogo.close();
    expect(abre).toHaveFocus();

    // Sin autofocus, el primero.
    document.querySelector("#dos")?.removeAttribute("autofocus");
    dialogo.showModal();
    expect(document.querySelector("#uno")).toHaveFocus();
  });

  it("un diálogo cerrado no es accesible y uno abierto sí (lo que ven las consultas por rol)", () => {
    const { dialogo } = crear();
    expect(dialogo).not.toBeVisible();
    dialogo.showModal();
    expect(dialogo).toBeVisible();
  });
});
