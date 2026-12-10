// La cuenta de las medidas de la foto comprimida. El dibujo en canvas no se prueba aquí: jsdom no
// tiene canvas (lo cubre la prueba real desde el móvil, paso 7 de la etapa 8).
import { describe, expect, it } from "vitest";

import { LADO_MAXIMO, medidasReducidas } from "./comprimirFoto";

describe("medidasReducidas", () => {
  it("reduce el lado largo a 1600 px conservando la proporción", () => {
    expect(LADO_MAXIMO).toBe(1600);
    expect(medidasReducidas(3024, 4032)).toEqual({ ancho: 1200, alto: 1600 }); // vertical
    expect(medidasReducidas(4032, 3024)).toEqual({ ancho: 1600, alto: 1200 }); // horizontal
  });

  it("no amplía una foto pequeña", () => {
    expect(medidasReducidas(800, 600)).toEqual({ ancho: 800, alto: 600 });
    expect(medidasReducidas(1600, 1600)).toEqual({ ancho: 1600, alto: 1600 });
  });

  it("redondea y nunca baja de 1 px", () => {
    expect(medidasReducidas(1000, 3001)).toEqual({ ancho: 533, alto: 1600 });
    expect(medidasReducidas(1, 100_000)).toEqual({ ancho: 1, alto: 1600 });
  });
});
