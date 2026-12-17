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

  // Mejora 03, plan 6: la v2 mantiene clave y valores para poder volver a v1.0.0 sin perder el color.
  it("la clave de almacenamiento sigue siendo finanzas-app.tema y los valores verde, rosa y azul", () => {
    for (const valor of ["verde", "rosa", "azul"] as const) {
      const limpio = new AlmacenEnMemoria();
      guardarTema(valor, limpio);
      expect(limpio.getItem("finanzas-app.tema")).toBe(valor);
      expect(limpio.length).toBe(1);
    }
  });

  it("lee lo que escribió la v1 con esa clave (preferencia de antes de la v2)", () => {
    for (const valor of ["verde", "rosa", "azul"] as const) {
      const deLaV1 = new AlmacenEnMemoria();
      deLaV1.setItem("finanzas-app.tema", valor);
      expect(leerTemaGuardado(deLaV1)).toBe(valor);
    }
  });

  it("se aplica como data-tema con el mismo nombre del valor, que es lo que lee estilos.css", () => {
    for (const valor of ["verde", "rosa", "azul"] as const) {
      aplicarTema(valor);
      expect(document.documentElement.getAttribute("data-tema")).toBe(valor);
    }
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
