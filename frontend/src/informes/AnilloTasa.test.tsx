// El anillo de la tasa de ahorro (mejora 03, plan 4.6 y test F3; ronda de correcciones del revisor).
//
// API que fijan estos tests (el plan no la definía):
//   <AnilloTasa puntosBasicos={2340} />        // number | null, igual que `tasaAhorroPuntosBasicos` de la API
// La tasa llega en puntos básicos enteros (ADR 0017: 2340 = 23,4 %) y el texto sale de
// `formatearTasa`, igual que en el resto de Resumen. El plan decía "23,4" y "150" a secas: son
// porcentajes, y la API no los da así; aquí son 2340 y 15000.
//
// Marcado que fijan:
//   - un <svg aria-hidden="true"> (sin role="img" ni nombre) con dos <circle>: `.anillo-pista`
//     (siempre) y `.anillo-arco` (solo si hay arco que dibujar). El dato lo da el texto de al lado,
//     y con el svg como imagen con nombre se leería dos veces;
//   - el arco lleva `pathLength="100"` y el ATRIBUTO `stroke-dasharray="<porcentaje> 100"`, nunca
//     `style` (el arco es proporcional: 23,4 % -> "23.4 100");
//   - la cifra en texto fuera del svg ("23,4 %", o "Sin ingresos este mes" si la tasa es nula).
//     "Sin ingresos este mes" es una frase, no una cifra: lleva además la clase `cifra-valor-menor`,
//     de un tamaño menor que `.cifra-valor` (3rem), para que no desborde en el móvil.
// Con 0 % no se dibuja `.anillo-arco`: con `stroke-linecap: round`, un trazo de longitud 0 pinta
// igualmente un punto, y "arco vacío" no puede dejar un punto.
//
// El componente se carga con `import.meta.glob` (y no con un `import` directo): si el archivo
// falta o no exporta `AnilloTasa`, cada test falla con un mensaje claro y no con un import roto.
import { render, screen } from "@testing-library/react";
import type { ComponentType } from "react";
import { describe, expect, it } from "vitest";

interface PropsAnillo {
  puntosBasicos: number | null;
}

const modulos = import.meta.glob<{ AnilloTasa?: ComponentType<PropsAnillo> }>("./AnilloTasa.tsx", { eager: true });

function pintar(puntosBasicos: number | null) {
  const Anillo = modulos["./AnilloTasa.tsx"]?.AnilloTasa;
  if (Anillo === undefined) {
    throw new Error("Falta frontend/src/informes/AnilloTasa.tsx con `export function AnilloTasa({ puntosBasicos })`.");
  }
  const resultado = render(<Anillo puntosBasicos={puntosBasicos} />);
  const svg = resultado.container.querySelector("svg");
  if (svg === null) throw new Error("El anillo debe dibujar un <svg>.");
  return {
    ...resultado,
    svg,
    pista: svg.querySelector(".anillo-pista"),
    arco: svg.querySelector(".anillo-arco"),
  };
}

/** El primer número de `stroke-dasharray="<arco> <resto>"`, o null si no hay arco o no es así. */
function largoDelArco(arco: Element | null): number | null {
  const m = /^(\d+(?:\.\d+)?) 100$/.exec(arco?.getAttribute("stroke-dasharray") ?? "");
  return m?.[1] === undefined ? null : Number(m[1]);
}

describe("AnilloTasa", () => {
  it("23,4 %: el svg es decorativo (aria-hidden, sin role ni nombre) y el dato sale en texto", () => {
    const { svg, pista, container } = pintar(2340);

    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).not.toHaveAttribute("role");
    // Ninguna imagen con nombre: ni con el árbol de accesibilidad completo.
    expect(screen.queryAllByRole("img", { hidden: true })).toEqual([]);
    // El dato, en texto y fuera del svg. `getByText` normaliza el espacio duro de "23,4 %".
    const cifra = screen.getByText("23,4 %");
    expect(cifra.closest("svg")).toBeNull();
    // Se dice una sola vez: no hay un segundo texto (por ejemplo un aria-label o un <title>) con la tasa.
    expect(container.textContent.replace(/\s/g, " ")).toBe("23,4 %");
    expect(container.querySelector("title")).toBeNull();
    expect(pista).not.toBeNull();
    // Nada con style: el arco se calcula con un atributo (CSP y tokens, plan 4.6).
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
  });

  it.each([
    [2340, "23,4 %", 23.4],
    [5750, "57,5 %", 57.5],
    [1000, "10 %", 10],
    [150, "1,5 %", 1.5], // 150 puntos básicos son 1,5 %, no 150 %
    [10000, "100 %", 100],
  ])("%i puntos básicos: dice %s y el arco mide %f de 100 (atributo, proporcional)", (pb, texto, porcentaje) => {
    const { arco, svg } = pintar(pb);

    expect(screen.getByText(texto)).toBeInTheDocument();
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(arco).not.toBeNull();
    expect(arco).toHaveAttribute("pathLength", "100");
    expect(arco).toHaveAttribute("stroke-dasharray");
    expect(arco).not.toHaveAttribute("style");
    expect(largoDelArco(arco)).toBeCloseTo(porcentaje, 1);
  });

  it("una tasa negativa: arco vacío (sin punto) y la cifra con su signo", () => {
    const { arco, pista, svg, container } = pintar(-2500);

    expect(arco).toBeNull();
    expect(pista).not.toBeNull();
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByText(/^[-−]25\s%$/)).toBeInTheDocument();
    expect(container.textContent).toMatch(/[-−]25\s%/);
    expect(container.querySelectorAll("[style]")).toHaveLength(0);
  });

  it("una tasa del 0 % exacto también deja el arco vacío", () => {
    const { arco, pista } = pintar(0);

    expect(arco).toBeNull();
    expect(pista).not.toBeNull();
    expect(screen.getByText("0 %")).toBeInTheDocument();
  });

  it("sin ingresos (tasa nula): dice 'Sin ingresos este mes' una sola vez, sin arco ni cifra inventada", () => {
    const { arco, pista, svg, container } = pintar(null);

    expect(screen.getAllByText("Sin ingresos este mes")).toHaveLength(1);
    expect(arco).toBeNull();
    expect(pista).not.toBeNull();
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).not.toHaveAttribute("role");
    expect(container.textContent).not.toMatch(/\d/);
  });

  it("'Sin ingresos este mes' lleva la clase `cifra-valor-menor` (una frase no cabe en 3rem); una cifra, no", () => {
    pintar(null);
    expect(screen.getByText("Sin ingresos este mes")).toHaveClass("cifra-valor-menor");
  });

  it("una cifra con tasa (también 0 % y negativa) no lleva `cifra-valor-menor`: sigue en tamaño grande", () => {
    for (const [pb, texto] of [
      [2340, "23,4 %"],
      [0, "0 %"],
      [-2500, /^[-−]25\s%$/],
    ] as const) {
      const { unmount } = pintar(pb);
      const cifra = screen.getByText(texto);
      expect(cifra).toHaveClass("cifra-valor");
      expect(cifra).not.toHaveClass("cifra-valor-menor");
      unmount();
    }
  });

  it.each([15000, 1_000_000])("%i puntos básicos (por encima del cien por cien): el arco se recorta y queda lleno", (pb) => {
    const { arco } = pintar(pb);

    expect(arco).not.toBeNull();
    expect(largoDelArco(arco)).toBe(100);
    expect(arco).toHaveAttribute("stroke-dasharray", "100 100");
  });

  it("la tasa más pequeña que se puede dibujar (1 punto básico) sigue siendo un arco, no un vacío", () => {
    const { arco } = pintar(1);

    expect(arco).not.toBeNull();
    expect(largoDelArco(arco)).toBeCloseTo(0.01, 2);
  });
});
