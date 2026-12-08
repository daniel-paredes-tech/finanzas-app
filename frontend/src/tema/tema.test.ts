// El tema de color (ADR 0013, "Tema de color"): se guarda en este dispositivo y un valor que no
// se conoce cae al verde.
import { beforeEach, describe, expect, it } from "vitest";

import { AlmacenEnMemoria } from "../pruebas/almacenEnMemoria";
import { aplicarTema, guardarTema, leerTemaGuardado, TEMA_POR_DEFECTO, TEMAS } from "./tema";

function almacenQueFalla(): Storage {
  const fallar = () => {
    throw new DOMException("Bloqueado", "SecurityError");
  };
  return { getItem: fallar, setItem: fallar, removeItem: fallar, clear: fallar, key: fallar, length: 0 };
}

describe("tema", () => {
  let almacen: AlmacenEnMemoria;

  beforeEach(() => {
    almacen = new AlmacenEnMemoria();
    delete document.documentElement.dataset.tema;
  });

  it("hay tres temas y el verde es el de siempre", () => {
    expect(TEMAS.map((t) => t.valor)).toEqual(["verde", "rosa", "azul"]);
    expect(TEMA_POR_DEFECTO).toBe("verde");
  });

  it("sin nada guardado, verde", () => {
    expect(leerTemaGuardado(almacen)).toBe("verde");
  });

  it("guarda y lee", () => {
    guardarTema("rosa", almacen);

    expect(leerTemaGuardado(almacen)).toBe("rosa");
  });

  it.each(["rojo", "", "ROSA", "<script>"])("un valor desconocido (%j) cae al verde", (valor) => {
    almacen.setItem("finanzas-app.tema", valor);

    expect(leerTemaGuardado(almacen)).toBe("verde");
  });

  it("si el almacenamiento falla (modo privado, bloqueado), verde y sin error", () => {
    expect(leerTemaGuardado(almacenQueFalla())).toBe("verde");
    expect(() => {
      guardarTema("azul", almacenQueFalla());
    }).not.toThrow();
    expect(leerTemaGuardado(null)).toBe("verde");
  });

  it("aplica el tema en el elemento raíz", () => {
    aplicarTema("azul");
    expect(document.documentElement.dataset.tema).toBe("azul");

    aplicarTema("verde");
    expect(document.documentElement.dataset.tema).toBe("verde");
  });
});
