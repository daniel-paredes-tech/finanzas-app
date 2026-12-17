// Estructura de `estilos.css` (mejora 03, sección 8.2 B): cinco capas, nada fuera de una capa, sin
// `!important`, los colores solo en los tokens, el movimiento solo si la persona no pidió reducirlo
// y ningún `style=` en el JSX (la CSP lo bloquearía).
// B6 (la barra y el teclado) y la separación de `.barra` (navegación) de las barras del gráfico
// llegan con la barra, en la tanda 3.
//
// Cada comprobación vive en `pruebas/estructuraCss.ts` y se prueba aquí con CSS de ejemplo: un
// verificador que nunca encuentra nada no protege nada.
import { describe, expect, it } from "vitest";

import css from "./estilos.css?raw";
import { capasDeClaseSinAltoContraste } from "./pruebas/cssAjustes";
import {
  acentoComoTextoEnClase,
  capasDeClase,
  elegidoConAcentoDeFondo,
  tamanosDeClase,
  tamanosPorDebajoDeUnRem,
} from "./pruebas/cssFormulario";
import { coloresDelImporteDeIngreso, fondosDeClase, fondosSuperficie2EnFilas, partesDeSelector, ultimoCompuesto } from "./pruebas/cssLista";
import { declaraciones, quitarComentarios } from "./pruebas/cssTexto";
import {
  animacionesFueraDeMovimiento,
  coloresLiteralesFueraDeTokens,
  contieneClase,
  declaracionesDeClase,
  dibujoSvgEnClase,
  empiezaPorElOrdenDeCapas,
  opacityFueraDeControlesDesactivados,
  reglasDeBarraConTeclado,
  reglasFueraDeCapas,
  usosDeImportant,
} from "./pruebas/estructuraCss";

const ORDEN = "@layer tokens, base, componentes, pantallas, ajustes;";

describe("verificadores de estructura (con CSS de ejemplo)", () => {
  it("B1: reconoce el orden de capas, con comentarios y espacios delante", () => {
    expect(empiezaPorElOrdenDeCapas(`/* nota */\n  ${ORDEN}\n@layer base { a { b: c; } }`)).toBe(true);
    expect(empiezaPorElOrdenDeCapas("@layer tokens,\n  base,componentes, pantallas,ajustes;")).toBe(true);
  });

  it("B1: rechaza otro orden, capas que faltan o que el orden no sea lo primero", () => {
    expect(empiezaPorElOrdenDeCapas(":root { color: red; }\n" + ORDEN)).toBe(false);
    expect(empiezaPorElOrdenDeCapas("@layer base, tokens, componentes, pantallas, ajustes;")).toBe(false);
    expect(empiezaPorElOrdenDeCapas("@layer tokens, base, componentes, pantallas;")).toBe(false);
    expect(empiezaPorElOrdenDeCapas("")).toBe(false);
  });

  it("B2: acepta solo bloques @layer con las cinco capas", () => {
    const bueno = `${ORDEN}\n@layer tokens { :root { --a: 1; } @media (x) { :root { --a: 2; } } }\n@layer base { a { b: c; } }`;
    expect(reglasFueraDeCapas(bueno)).toEqual([]);
  });

  it("B2: detecta reglas sin capa, @media sin capa, capas desconocidas y sentencias sueltas", () => {
    expect(reglasFueraDeCapas(`${ORDEN}\nbody { margin: 0; }`)).toEqual(["body { ... }"]);
    expect(reglasFueraDeCapas(`${ORDEN}\n@media (x) { a { b: c; } }`)).toEqual(["@media (x) { ... }"]);
    expect(reglasFueraDeCapas(`${ORDEN}\n@layer otra { a { b: c; } }`)).toEqual(["@layer otra { ... }"]);
    expect(reglasFueraDeCapas(`${ORDEN}\n@import "x.css";`)).toEqual(['@import "x.css";']);
    // Una regla antes de la sentencia de orden es una regla fuera de capa, y la sentencia ya no es
    // la primera (B1 también lo exige).
    expect(reglasFueraDeCapas(`:root { a: b; }\n${ORDEN}`)).toEqual([":root { ... }", ORDEN]);
  });

  it("B2: los comentarios no cuentan como reglas", () => {
    expect(reglasFueraDeCapas(`/* uno */\n${ORDEN}\n/* dos { x } */\n@layer base { a { b: c; } }`)).toEqual([]);
  });

  it("B3: detecta !important, también con espacio y en mayúsculas, pero no en comentarios", () => {
    expect(usosDeImportant("a { b: c !important; }")).toHaveLength(1);
    expect(usosDeImportant("a { b: c ! IMPORTANT; d: e!important; }")).toHaveLength(2);
    expect(usosDeImportant("/* nunca !important */ a { b: c; }")).toEqual([]);
  });

  it("B4: detecta hexadecimales y rgb()/hsl() fuera de tokens, y los acepta dentro", () => {
    const css4 = `${ORDEN}
      @layer tokens { :root { --a: #0b6e4f; --b: rgb(1 2 3); } @media (x) { :root { --a: #fff; } } }
      @layer base { a { color: #fff; } b { background: rgba(0, 0, 0, 0.5); } c { fill: hsl(10 20% 30%); } }
      @layer componentes { d { color: #abcdef12; } }`;
    expect(coloresLiteralesFueraDeTokens(css4)).toEqual([
      "@layer base > a { color: #fff }",
      "@layer base > b { background: rgba(0, 0, 0, 0.5) }",
      "@layer base > c { fill: hsl(10 20% 30%) }",
      "@layer componentes > d { color: #abcdef12 }",
    ]);
  });

  it("B4: no confunde selectores #id ni palabras clave con colores", () => {
    const sin = `${ORDEN}
      @layer base {
        #raiz { max-width: 40rem; }
        #cafe .x { margin: 0; }
        a { color: var(--texto); background: transparent; border-color: CanvasText; outline: 3px solid Highlight; }
        b { border: 1px solid color-mix(in oklch, var(--texto) 30%, transparent); }
        .muestra { --acento: light-dark(oklch(50% var(--ca-claro) var(--h)), oklch(78% var(--ca-oscuro) var(--h))); }
      }`;
    expect(coloresLiteralesFueraDeTokens(sin)).toEqual([]);
  });

  it("B5: acepta transition y animation dentro de prefers-reduced-motion: no-preference", () => {
    const bien = `${ORDEN}
      @layer ajustes {
        @media (prefers-reduced-motion: no-preference) {
          a { transition: color 0.2s; }
          .hoja-mas { animation: aparecer 0.2s; transition-duration: 0.2s; }
        }
      }`;
    expect(animacionesFueraDeMovimiento(bien)).toEqual([]);
    expect(animacionesFueraDeMovimiento(bien.replace("(prefers-reduced-motion: no-preference)", "( prefers-reduced-motion : no-preference )"))).toEqual([]);
  });

  it("B5: detecta transition y animation fuera de ese @media o en el contrario (reduce)", () => {
    const mal = `${ORDEN}
      @layer componentes {
        a { transition: color 0.2s; }
        b { animation-name: x; }
        @media (prefers-reduced-motion: reduce) { c { transition: none; } }
        @media (min-width: 40rem) { d { transition: all 1s; } }
      }`;
    expect(animacionesFueraDeMovimiento(mal)).toEqual([
      "@layer componentes > a { transition: color 0.2s }",
      "@layer componentes > b { animation-name: x }",
      "@layer componentes > @media (prefers-reduced-motion: reduce) > c { transition: none }",
      "@layer componentes > @media (min-width: 40rem) > d { transition: all 1s }",
    ]);
  });

  it("sin opacity para atenuar: acepta opacity solo en reglas de controles desactivados", () => {
    const bien = `${ORDEN}
      @layer base {
        button:disabled { opacity: 0.6; }
        input:disabled, select:disabled { opacity: 0.5; }
        input[disabled] { opacity: 0.5; }
      }
      @layer ajustes { @media (x) { button:disabled { opacity: 0.4; } } }`;
    expect(opacityFueraDeControlesDesactivados(bien)).toEqual([]);
  });

  it("sin opacity para atenuar: detecta opacity en cualquier otra regla, aunque comparta lista con :disabled", () => {
    const mal = `${ORDEN}
      @layer base {
        .ayuda { opacity: 0.8; }
        button:disabled, .secundario { opacity: 0.6; }
        a { color: red; }
      }
      @layer componentes { .movimientos .en-pausa { opacity: 0.7; } }
      @layer pantallas { @media (x) { .informe.recargando { opacity: 0.6; } } }`;
    expect(opacityFueraDeControlesDesactivados(mal)).toEqual([
      "@layer base > .ayuda { opacity: 0.8 }",
      "@layer base > button:disabled, .secundario { opacity: 0.6 }",
      "@layer componentes > .movimientos .en-pausa { opacity: 0.7 }",
      "@layer pantallas > @media (x) > .informe.recargando { opacity: 0.6 }",
    ]);
  });

  it("sin opacity para atenuar: no confunde otras propiedades (fill-opacity) ni comentarios", () => {
    const sin = `${ORDEN}
      @layer base { /* nunca opacity: 0.5 */ .a { fill-opacity: 0.5; color: var(--texto-2); } }`;
    expect(opacityFueraDeControlesDesactivados(sin)).toEqual([]);
  });
});

describe("estilos.css (B)", () => {
  it("se lee con su contenido (no vacío)", () => {
    expect(css.length).toBeGreaterThan(500);
    expect(css).toContain("color-scheme");
  });

  it("B1: la primera regla es @layer tokens, base, componentes, pantallas, ajustes;", () => {
    expect(empiezaPorElOrdenDeCapas(css)).toBe(true);
  });

  it("B2: fuera de los bloques @layer no hay ninguna regla (solo comentarios)", () => {
    expect(reglasFueraDeCapas(css)).toEqual([]);
  });

  it("B3: ningún !important", () => {
    expect(usosDeImportant(css)).toEqual([]);
  });

  it("B4: ningún color hexadecimal ni rgb() fuera de la capa tokens", () => {
    expect(coloresLiteralesFueraDeTokens(css)).toEqual([]);
  });

  it("B5: toda transition y animation está dentro de @media (prefers-reduced-motion: no-preference)", () => {
    expect(animacionesFueraDeMovimiento(css)).toEqual([]);
  });

  it("sección 3.1: ninguna opacity para atenuar texto (solo en controles desactivados); se usa --texto-2", () => {
    expect(opacityFueraDeControlesDesactivados(css)).toEqual([]);
  });

  it("sección 4.5: .tarjeta está en la capa componentes con --superficie, --radio y --sombra", () => {
    const deTarjeta = declaraciones(quitarComentarios(css)).filter(
      (d) =>
        d.contexto.length === 2 &&
        d.contexto[0] === "@layer componentes" &&
        (d.contexto[1] ?? "").split(",").some((s) => s.trim() === ".tarjeta"),
    );
    const valores = deTarjeta.map((d) => d.valor).join(" ");
    expect(deTarjeta.length).toBeGreaterThan(0);
    expect(valores).toContain("var(--superficie)");
    expect(valores).toMatch(/var\(--radio\)/);
    expect(valores).toContain("var(--sombra)");
  });

  it("sección 4.5: el verificador de .tarjeta no la da por buena en otra capa", () => {
    const enBase = `${ORDEN}\n@layer base { .tarjeta { background: var(--superficie); } }`;
    const hallada = declaraciones(quitarComentarios(enBase)).filter((d) => d.contexto[0] === "@layer componentes");
    expect(hallada).toEqual([]);
  });
});

const SELECTOR_TECLADO =
  'body:has(:is(input:not([type="radio"], [type="checkbox"], [type="button"], [type="submit"]), textarea, select):focus) .barra';

describe("verificador de la barra con el teclado (B6, con CSS de ejemplo)", () => {
  const bueno = `${ORDEN}
    @layer ajustes {
      @media (pointer: coarse) {
        ${SELECTOR_TECLADO} { display: none; }
      }
    }`;

  it("reconoce la regla del plan, también con otro formato del @media", () => {
    expect(reglasDeBarraConTeclado(bueno)).toEqual([SELECTOR_TECLADO]);
    expect(reglasDeBarraConTeclado(bueno.replace("(pointer: coarse)", "( pointer : coarse )"))).toEqual([SELECTOR_TECLADO]);
  });

  it("no la da por buena fuera de la capa ajustes", () => {
    expect(reglasDeBarraConTeclado(bueno.replace("@layer ajustes", "@layer componentes"))).toEqual([]);
  });

  it("no la da por buena fuera de @media (pointer: coarse), ni en otro @media", () => {
    expect(reglasDeBarraConTeclado(bueno.replace("(pointer: coarse)", "(pointer: fine)"))).toEqual([]);
    expect(reglasDeBarraConTeclado(bueno.replace("@media (pointer: coarse) {", "@media (min-width: 40rem) {"))).toEqual([]);
    expect(reglasDeBarraConTeclado(`${ORDEN}\n@layer ajustes { ${SELECTOR_TECLADO} { display: none; } }`)).toEqual([]);
  });

  it("exige :has(, :focus y la clase .barra entera, y display: none", () => {
    expect(reglasDeBarraConTeclado(bueno.replace(":has(", ":is("))).toEqual([]);
    expect(reglasDeBarraConTeclado(bueno.replace("):focus)", "))"))).toEqual([]);
    expect(reglasDeBarraConTeclado(bueno.replace(/\.barra \{/, ".barras {"))).toEqual([]);
    expect(reglasDeBarraConTeclado(bueno.replace("display: none", "display: block"))).toEqual([]);
    expect(reglasDeBarraConTeclado(bueno.replace("display: none", "visibility: hidden"))).toEqual([]);
  });
});

describe("estilos.css: la barra y el teclado (B6)", () => {
  it("B6: en pantallas táctiles, la barra se oculta mientras un campo de texto tiene el foco (capa ajustes)", () => {
    expect(reglasDeBarraConTeclado(css).length).toBeGreaterThan(0);
  });
});

describe("la clase .barra es solo de la navegación, no de las barras del gráfico", () => {
  it("contieneClase distingue .barra de .barras y de .barra-grafico", () => {
    expect(contieneClase(".barra", "barra")).toBe(true);
    expect(contieneClase("body .barra:hover, a", "barra")).toBe(true);
    expect(contieneClase(".barras li", "barra")).toBe(false);
    expect(contieneClase(".barra-grafico", "barra")).toBe(false);
    expect(contieneClase(".mi-barra", "barra")).toBe(false);
  });

  it("dibujoSvgEnClase encuentra fill y stroke en .barra, también en listas y en @media", () => {
    const mal = `${ORDEN}
      @layer componentes { .barra { position: fixed; fill: var(--x); } .barras-valor { fill: red; } }
      @layer ajustes { @media (forced-colors: active) { .serie-ingresos, .barra { stroke: CanvasText; stroke-width: 2; } } }`;
    expect(dibujoSvgEnClase(mal, "barra")).toEqual([
      "@layer componentes > .barra { fill: var(--x) }",
      "@layer ajustes > @media (forced-colors: active) > .serie-ingresos, .barra { stroke: CanvasText }",
      "@layer ajustes > @media (forced-colors: active) > .serie-ingresos, .barra { stroke-width: 2 }",
    ]);
    expect(dibujoSvgEnClase(`${ORDEN}\n@layer componentes { .barra { position: fixed; } .barra-grafico { fill: red; } }`, "barra")).toEqual([]);
  });

  it("ninguna regla de estilos.css con el selector .barra declara fill ni stroke (eso es del gráfico)", () => {
    expect(dibujoSvgEnClase(css, "barra")).toEqual([]);
  });

  it(".barra existe, en la capa componentes, como barra fija", () => {
    const posiciones = declaracionesDeClase(css, "barra", "position");
    expect(posiciones.some((d) => d.contexto.length === 2 && d.contexto[0] === "@layer componentes" && d.valor === "fixed")).toBe(true);
  });

  it("las barras del gráfico (.barra-grafico) llevan relleno, y en forced-colors CanvasText", () => {
    const rellenos = declaracionesDeClase(css, "barra-grafico", "fill");
    expect(rellenos.some((d) => d.valor === "var(--serie-ingresos)" && !d.contexto.some((c) => c.startsWith("@media")))).toBe(true);
    expect(
      rellenos.some(
        (d) => d.valor === "CanvasText" && d.contexto[0] === "@layer ajustes" && d.contexto.some((c) => c.includes("forced-colors")),
      ),
    ).toBe(true);
  });
});

describe("verificadores del formulario rápido (con CSS de ejemplo)", () => {
  const bueno = `${ORDEN}
    @layer componentes {
      .chips label { background: var(--superficie-2); color: var(--texto); }
      .chips label:has(input:checked) { background: var(--acento); color: var(--sobre-acento); }
      .interruptor label:has(input:checked), .chips label:has(input:checked) { outline: none; }
      .importe-grande { font-size: var(--t-importe); }
    }`;

  it("capasDeClase: dice en qué capa está cada clase, y no confunde .chips con .chips-extra", () => {
    expect(capasDeClase(bueno, "chips")).toEqual(["@layer componentes"]);
    expect(capasDeClase(bueno.replace("@layer componentes", "@layer pantallas"), "chips")).toEqual(["@layer pantallas"]);
    expect(capasDeClase(`${ORDEN}\n@layer componentes { .chips-extra { a: b; } }`, "chips")).toEqual([]);
  });

  it("elegidoConAcentoDeFondo: acepta acento de fondo con --sobre-acento y rechaza el resto", () => {
    expect(elegidoConAcentoDeFondo(bueno, "chips")).toBe(true);
    expect(elegidoConAcentoDeFondo(bueno.replace("background: var(--acento)", "background: var(--superficie-2)"), "chips")).toBe(false);
    expect(elegidoConAcentoDeFondo(bueno.replace("color: var(--sobre-acento)", "color: var(--texto)"), "chips")).toBe(false);
    expect(elegidoConAcentoDeFondo(bueno.replace("@layer componentes", "@layer base"), "chips")).toBe(false);
    expect(elegidoConAcentoDeFondo(bueno.replace(":checked", ":hover"), "chips")).toBe(false);
  });

  it("acentoComoTextoEnClase: detecta el acento como texto en un chip, también marcado, y no el de fondo", () => {
    expect(acentoComoTextoEnClase(bueno, "chips")).toEqual([]);
    const mal = bueno.replace("color: var(--texto);", "color: var(--acento);");
    expect(acentoComoTextoEnClase(mal, "chips")).toEqual(["@layer componentes > .chips label { color: var(--acento) }"]);
    const borde = bueno.replace("outline: none;", "border-color: var(--acento); color: color-mix(in oklch, var(--acento) 50%, white);");
    expect(acentoComoTextoEnClase(borde, "chips")).toHaveLength(1);
  });

  it("tamanosPorDebajoDeUnRem: tokens y unidades; un valor que no sabe leer cuenta como pequeño", () => {
    expect(tamanosPorDebajoDeUnRem(bueno, "importe-grande")).toEqual([]);
    expect(tamanosPorDebajoDeUnRem(bueno.replace("var(--t-importe)", "var(--t-s)"), "importe-grande")).toHaveLength(1);
    expect(tamanosPorDebajoDeUnRem(bueno.replace("var(--t-importe)", "0.9rem"), "importe-grande")).toHaveLength(1);
    expect(tamanosPorDebajoDeUnRem(bueno.replace("var(--t-importe)", "15px"), "importe-grande")).toHaveLength(1);
    expect(tamanosPorDebajoDeUnRem(bueno.replace("var(--t-importe)", "16px"), "importe-grande")).toEqual([]);
    expect(tamanosPorDebajoDeUnRem(bueno.replace("var(--t-importe)", "1rem"), "importe-grande")).toEqual([]);
    expect(tamanosPorDebajoDeUnRem(bueno.replace("var(--t-importe)", "smaller"), "importe-grande")).toHaveLength(1);
  });
});

describe("estilos.css: el formulario rápido con chips (plan 4.4)", () => {
  it(".importe-grande existe, en la capa componentes (y en ninguna otra)", () => {
    expect(capasDeClase(css, "importe-grande")).toEqual(["@layer componentes"]);
  });

  // Tanda 8: `.chips` e `.interruptor` viven en `componentes`, y solo su alto contraste (tabla 3.3)
  // puede estar también en `ajustes`, dentro de `@media (forced-colors: active)`. Que ninguna regla
  // de forced-colors quede fuera de `ajustes` lo exige `estilosAjustes.test.ts`.
  it(".chips e .interruptor existen en componentes; en ajustes solo dentro de @media (forced-colors: active)", () => {
    for (const clase of ["chips", "interruptor"]) {
      expect(capasDeClaseSinAltoContraste(css, clase), clase).toEqual(["@layer componentes"]);
    }
  });

  it("un chip elegido lleva el acento de fondo con --sobre-acento encima", () => {
    expect(elegidoConAcentoDeFondo(css, "chips")).toBe(true);
  });

  it("el interruptor Gasto/Ingreso elegido lleva también el acento de fondo con --sobre-acento", () => {
    expect(elegidoConAcentoDeFondo(css, "interruptor")).toBe(true);
  });

  it("el acento nunca es color de texto en un chip (sobre --superficie-2 da 4,58:1 en verde claro)", () => {
    expect(acentoComoTextoEnClase(css, "chips")).toEqual([]);
    expect(acentoComoTextoEnClase(css, "interruptor")).toEqual([]);
  });

  it("el campo del importe declara su tamaño y nunca baja de 1rem (Safari en iPhone hace zoom con menos)", () => {
    expect(tamanosDeClase(css, "importe-grande").length).toBeGreaterThan(0);
    expect(tamanosPorDebajoDeUnRem(css, "importe-grande")).toEqual([]);
  });
});

describe("verificadores de la lista del mes y las baldosas (con CSS de ejemplo)", () => {
  const bueno = `${ORDEN}
    @layer componentes {
      .movimientos { background: var(--superficie); }
      .movimientos li { display: grid; }
      .movimientos .importe { font-weight: 600; }
      .movimientos .ingreso .importe { color: var(--acento); }
      .movimientos .inicial { background: var(--superficie-2); color: var(--texto); }
      .dia { color: var(--texto-2); }
    }`;

  it("partesDeSelector y ultimoCompuesto: ignoran las comas y los espacios de dentro de :is( )", () => {
    expect(partesDeSelector(".a, .tarjeta :is(.b, .c) li , d")).toEqual([".a", ".tarjeta :is(.b, .c) li", "d"]);
    expect(ultimoCompuesto(".tarjeta :is(.b, .c) > li.x")).toBe("li.x");
    expect(ultimoCompuesto(".movimientos")).toBe(".movimientos");
  });

  it("coloresDelImporteDeIngreso: lee el color del importe de los ingresos, y solo ese", () => {
    expect(coloresDelImporteDeIngreso(bueno)).toEqual([
      { regla: "@layer componentes > .movimientos .ingreso .importe { color: var(--acento) }", valor: "var(--acento)" },
    ]);
    expect(coloresDelImporteDeIngreso(bueno.replace("var(--acento)", "var(--texto)")).map((c) => c.valor)).toEqual(["var(--texto)"]);
    expect(coloresDelImporteDeIngreso(bueno.replace(".movimientos .ingreso .importe", ".movimientos .gasto .importe"))).toEqual([]);
    expect(coloresDelImporteDeIngreso(bueno.replace("color: var(--acento)", "background: var(--acento)"))).toEqual([]);
  });

  it("fondosSuperficie2EnFilas: acepta la lista sobre --superficie y el círculo de la inicial sobre --superficie-2", () => {
    expect(fondosSuperficie2EnFilas(bueno)).toEqual([]);
  });

  it("fondosSuperficie2EnFilas: detecta --superficie-2 en li, en .ingreso/.gasto, en la propia lista y en otra capa", () => {
    const conLi = bueno.replace(".movimientos li { display: grid; }", ".movimientos li { background: var(--superficie-2); }");
    expect(fondosSuperficie2EnFilas(conLi)).toEqual(["@layer componentes > .movimientos li { background: var(--superficie-2) }"]);
    expect(fondosSuperficie2EnFilas(`${bueno}\n@layer pantallas { .movimientos .ingreso, .movimientos .gasto { background-color: var(--superficie-2); } }`)).toHaveLength(1);
    expect(fondosSuperficie2EnFilas(`${bueno}\n@layer pantallas { .movimientos .gasto { background: var(--superficie-2); } }`)).toHaveLength(1);
    expect(fondosSuperficie2EnFilas(bueno.replace(".movimientos { background: var(--superficie); }", ".movimientos { background: var(--superficie-2); }"))).toHaveLength(1);
    expect(fondosSuperficie2EnFilas(`${bueno}\n@layer pantallas { .tarjeta :is(.movimientos, .lista) li:nth-child(even) { background: var(--superficie-2); } }`)).toHaveLength(1);
    expect(fondosSuperficie2EnFilas(`${bueno}\n@layer ajustes { @media (x) { .movimientos > li.ingreso { background: color-mix(in oklch, var(--superficie-2) 50%, var(--fondo)); } } }`)).toHaveLength(1);
  });

  it("fondosSuperficie2EnFilas: no confunde otras superficies ni otros li", () => {
    expect(fondosSuperficie2EnFilas(`${bueno}\n@layer pantallas { .lista-tickets li { background: var(--superficie-2); } .chips li { background: var(--superficie-2); } }`)).toEqual([]);
    expect(fondosSuperficie2EnFilas(`${bueno}\n@layer pantallas { .movimientos li { color: var(--superficie-2); } }`)).toEqual([]);
  });

  it("fondosDeClase: dice qué fondo recibe la clase en su último compuesto", () => {
    const css2 = `${ORDEN}\n@layer pantallas { .boton-plantilla { background: var(--superficie-2); } .rejilla-plantillas .x { background: red; } }`;
    expect(fondosDeClase(css2, "boton-plantilla")).toEqual(["var(--superficie-2)"]);
    expect(fondosDeClase(css2, "rejilla-plantillas")).toEqual([]);
  });
});

describe("estilos.css: la lista del mes agrupada por día y las baldosas de Inicio (plan 4.5)", () => {
  it("el importe de los ingresos de la lista vuelve a usar el acento (la lista está sobre --superficie)", () => {
    const colores = coloresDelImporteDeIngreso(css);
    expect(colores.length).toBeGreaterThan(0);
    expect(colores.filter((c) => c.valor !== "var(--acento)").map((c) => c.regla)).toEqual([]);
  });

  it("ninguna regla da fondo --superficie-2 a las filas de la lista (si no, el acento como texto no sería legal)", () => {
    expect(fondosSuperficie2EnFilas(css)).toEqual([]);
  });

  it("el verificador de las filas salta si se estropea el CSS real (prueba de mutación)", () => {
    const estropeado = css.replace("@layer pantallas {", "@layer pantallas {\n  .movimientos li { background: var(--superficie-2); }");
    expect(estropeado).not.toBe(css);
    expect(fondosSuperficie2EnFilas(estropeado)).toHaveLength(1);
    expect(coloresDelImporteDeIngreso(css.replace(/(\.movimientos \.ingreso \.importe \{\s*color: )var\(--acento\)/, "$1var(--texto)")).every((c) => c.valor === "var(--acento)")).toBe(false);
  });

  it(".dia, el título de cada grupo de día, existe en alguna capa", () => {
    expect(capasDeClase(css, "dia").length).toBeGreaterThan(0);
  });

  it("la baldosa de plantilla (.boton-plantilla) lleva --superficie-2 de fondo y el acento nunca es su texto", () => {
    expect(fondosDeClase(css, "boton-plantilla")).toContain("var(--superficie-2)");
    expect(acentoComoTextoEnClase(css, "boton-plantilla")).toEqual([]);
  });
});

// --- Resumen: series, anillo, paleta y muestras (mejora 03, tanda 6; plan 4.6 y 6; test F2) --------

const enForcedColors = (contexto: readonly string[]) =>
  contexto[0] === "@layer ajustes" && contexto.some((c) => /^@media \(\s*forced-colors:\s*active\s*\)$/.test(c));
const fueraDeMedia = (contexto: readonly string[]) => !contexto.some((c) => c.startsWith("@media"));

/** F2: los gastos llevan trazo (lleno frente a hueco), fuera de cualquier @media. */
function gastosConTrazo(css: string): boolean {
  const trazos = declaracionesDeClase(css, "serie-gastos", "stroke");
  const anchos = declaracionesDeClase(css, "serie-gastos", "stroke-width");
  return (
    trazos.some((d) => d.valor === "var(--serie-gastos-trazo)" && fueraDeMedia(d.contexto)) &&
    anchos.some((d) => fueraDeMedia(d.contexto) && Number.parseFloat(d.valor) > 0)
  );
}

/** F2: ninguna regla de `.serie-ingresos` declara `stroke` ni `stroke-*` (los ingresos son relleno liso). */
function trazosDeIngresos(css: string): string[] {
  return dibujoSvgEnClase(css, "serie-ingresos").filter((d) => d.includes("{ stroke"));
}

/** F2: en forced-colors, ingresos con relleno CanvasText y gastos "huecos" (fill Canvas, stroke CanvasText). */
function seriesEnAltoContraste(css: string): { ingresos: boolean; gastosRelleno: boolean; gastosTrazo: boolean } {
  const valor = (clase: string, propiedad: string, esperado: string) =>
    declaracionesDeClase(css, clase, propiedad).some((d) => enForcedColors(d.contexto) && d.valor === esperado);
  return {
    ingresos: valor("serie-ingresos", "fill", "CanvasText"),
    gastosRelleno: valor("serie-gastos", "fill", "Canvas"),
    gastosTrazo: valor("serie-gastos", "stroke", "CanvasText"),
  };
}

describe("estilos.css: ingresos frente a gastos (F2)", () => {
  it("el verificador de trazo ve el trazo de los gastos y lo echa en falta si se quita (mutación)", () => {
    expect(gastosConTrazo(css)).toBe(true);
    expect(gastosConTrazo(css.replace("stroke: var(--serie-gastos-trazo);", ""))).toBe(false);
    expect(gastosConTrazo(css.replace("stroke-width: 1.5;", "stroke-width: 0;"))).toBe(false);
    expect(gastosConTrazo(css.replace("stroke: var(--serie-gastos-trazo);", "stroke: var(--texto);"))).toBe(false);
  });

  it(".serie-gastos lleva un trazo de --serie-gastos-trazo, de ancho mayor que 0 (lleno frente a hueco)", () => {
    expect(gastosConTrazo(css)).toBe(true);
  });

  it(".serie-ingresos no lleva trazo: ni stroke ni stroke-width", () => {
    expect(trazosDeIngresos(css)).toEqual([]);
    // Mutación: si alguien le pone trazo, el verificador salta.
    const mal = css.replace(".serie-ingresos {\n    fill: var(--serie-ingresos);", ".serie-ingresos {\n    fill: var(--serie-ingresos);\n    stroke: var(--texto);");
    expect(mal).not.toBe(css);
    expect(trazosDeIngresos(mal)).toHaveLength(1);
  });

  it("en forced-colors: ingresos con fill CanvasText y gastos con fill Canvas y stroke CanvasText", () => {
    expect(seriesEnAltoContraste(css)).toEqual({ ingresos: true, gastosRelleno: true, gastosTrazo: true });
    // Mutación: la v1 pintaba los gastos con GrayText y sin trazo.
    const v1 = css.replace("fill: Canvas;", "fill: GrayText;");
    expect(v1).not.toBe(css);
    expect(seriesEnAltoContraste(v1).gastosRelleno).toBe(false);
  });
});

describe("estilos.css: una sola serie con el acento en la tasa y en las barras por categoría (plan 4.6)", () => {
  it("--serie-ingresos es el acento", () => {
    const valores = declaraciones(quitarComentarios(css))
      .filter((d) => d.propiedad === "--serie-ingresos" && d.contexto[0] === "@layer tokens")
      .map((d) => d.valor);
    expect(valores).toEqual(["var(--acento)"]);
  });

  it.each([
    ["barra-grafico", "fill"],
    ["linea-tasa", "stroke"],
    ["punto-tasa", "fill"],
  ])(".%s pinta su %s con --serie-ingresos y ninguna regla lo pinta con --serie-gastos", (clase, propiedad) => {
    const normales = declaracionesDeClase(css, clase, propiedad).filter((d) => fueraDeMedia(d.contexto));
    expect(normales.map((d) => d.valor)).toEqual(["var(--serie-ingresos)"]);
    const todas = declaraciones(quitarComentarios(css))
      .filter((d) => (d.contexto[d.contexto.length - 1] ?? "").split(",").some((s) => contieneClase(s, clase)))
      .filter((d) => d.valor.includes("--serie-gastos"));
    expect(todas).toEqual([]);
  });
});

describe("estilos.css: se retira la paleta azul y naranja de la v1 (plan 4.6)", () => {
  it("no quedan restos de la paleta: ni su comentario, ni sus colores, ni sus tokens", () => {
    // Los valores de la v1: #257de0/#338ced (azul), #f47230/#e76624 (naranja), con su comentario.
    expect(css).not.toMatch(/naranja|orange|dataviz|paleta de referencia/i);
    expect(css).not.toMatch(/#257de0|#338ced|#f47230|#e76624/i);
    // Los tokens de la v1 que sustituyen los de la v2: suave, texto-secundario y rejilla.
    expect(css).not.toMatch(/--suave|--texto-secundario|--rejilla/);
  });

  it("el verificador salta con la paleta de la v1 (mutación)", () => {
    const v1 = `${css}\n/* naranja */\n:root { --serie-gastos: light-dark(#f47230, #e76624); }`;
    expect(/naranja|orange/i.test(v1)).toBe(true);
    expect(/#257de0|#338ced|#f47230|#e76624/i.test(v1)).toBe(true);
    expect(/--suave|--texto-secundario|--rejilla/.test(`${css}\n:root { --suave: red; }`)).toBe(true);
  });
});

describe("estilos.css: el anillo de la tasa (plan 4.6 y 3.4)", () => {
  const valorFuera = (clase: string, propiedad: string) =>
    declaracionesDeClase(css, clase, propiedad)
      .filter((d) => fueraDeMedia(d.contexto))
      .map((d) => d.valor);

  it("la pista es --superficie-2 y el arco es el acento, sin relleno", () => {
    expect(valorFuera("anillo-pista", "stroke")).toEqual(["var(--superficie-2)"]);
    expect(valorFuera("anillo-arco", "stroke")).toEqual(["var(--acento)"]);
    expect(valorFuera("anillo-pista", "fill")).toEqual(["none"]);
    expect(valorFuera("anillo-arco", "fill")).toEqual(["none"]);
  });

  it("el arco tiene los extremos redondeados", () => {
    expect(valorFuera("anillo-arco", "stroke-linecap")).toEqual(["round"]);
  });

  it("el largo del arco sale del atributo: el CSS no declara stroke-dasharray (ganaría al atributo)", () => {
    const todas = declaraciones(quitarComentarios(css)).filter((d) => d.propiedad.startsWith("stroke-dash"));
    expect(todas).toEqual([]);
  });

  it("en forced-colors el arco es CanvasText", () => {
    const hay = declaracionesDeClase(css, "anillo-arco", "stroke").some(
      (d) => enForcedColors(d.contexto) && d.valor === "CanvasText",
    );
    expect(hay).toBe(true);
  });
});

describe("estilos.css: las muestras del selector de tema derivan de los tokens (plan 6)", () => {
  const todas = declaraciones(quitarComentarios(css));
  const selector = (contexto: readonly string[]) => contexto[contexto.length - 1] ?? "";

  it(".muestra vuelve a declarar --acento con la misma expresión que el token", () => {
    const delToken = todas.filter((d) => d.propiedad === "--acento" && d.contexto.join(" > ") === "@layer tokens > :root");
    const deLaMuestra = todas.filter((d) => d.propiedad === "--acento" && selector(d.contexto) === ".muestra");
    expect(delToken).toHaveLength(1);
    expect(deLaMuestra).toHaveLength(1);
    expect(deLaMuestra[0]?.valor).toBe(delToken[0]?.valor);
  });

  it(".muestra pinta su fondo con el acento recalculado, no con colores escritos", () => {
    const fondos = declaracionesDeClase(css, "muestra", "background").map((d) => d.valor);
    expect(fondos).toEqual(["var(--acento)"]);
  });

  it(".muestra-verde, -rosa y -azul solo comparten regla con los parámetros de su tema (nada propio)", () => {
    const suyas = todas.filter((d) =>
      selector(d.contexto)
        .split(",")
        .some((s) => /\.muestra-(verde|rosa|azul)(?![\w-])/.test(s)),
    );
    expect(suyas.length).toBe(9); // tres temas, tres parámetros cada uno
    for (const d of suyas) {
      expect(d.contexto[0], d.propiedad).toBe("@layer tokens");
      expect(["--h", "--ca-claro", "--ca-oscuro"], selector(d.contexto)).toContain(d.propiedad);
    }
  });

  it("el verificador salta si una muestra vuelve a llevar su color a mano (mutación)", () => {
    const mal = css.replace(".muestra-rosa { --h: 355;", ".muestra-rosa { background: pink; --h: 355;");
    expect(mal).not.toBe(css);
    const suyas = declaraciones(quitarComentarios(mal)).filter((d) => selector(d.contexto).includes(".muestra-rosa"));
    expect(suyas.map((d) => d.propiedad)).toContain("background");
  });
});

// --- Distintivo de staging (mejora 03, tanda 7; plan 3.3, 3.4 y 5.2) -----------------------------

const enComponentes = (contexto: readonly string[]) => contexto.length === 2 && contexto[0] === "@layer componentes";

/** Lo que el CSS dice de `.distintivo`: colores en `componentes`, y alto contraste en `ajustes`. */
function distintivoEnCss(css: string) {
  const de = (propiedad: string) => declaracionesDeClase(css, "distintivo", propiedad);
  const fondos = [...de("background"), ...de("background-color")];
  return {
    fondo: fondos.some((d) => enComponentes(d.contexto) && d.valor === "var(--distintivo-fondo)"),
    texto: de("color").some((d) => enComponentes(d.contexto) && d.valor === "var(--distintivo-texto)"),
    // Ámbar fijo, ajeno al tema: ninguna declaración suya de color usa los tokens del tema.
    coloresDelTema: [...fondos, ...de("color")]
      .filter((d) => /var\(--(?!distintivo-)/.test(d.valor))
      .map((d) => `${d.contexto.join(" > ")} { ${d.propiedad}: ${d.valor} }`),
    conservaSuColor: de("forced-color-adjust").some((d) => d.valor === "none"),
    bordeEnAltoContraste: [...de("border"), ...de("border-color")].some(
      (d) => enForcedColors(d.contexto) && /\bCanvasText\b/.test(d.valor),
    ),
  };
}

describe("verificador del distintivo (con CSS de ejemplo)", () => {
  const bueno = `${ORDEN}
    @layer componentes { .distintivo { background: var(--distintivo-fondo); color: var(--distintivo-texto); border: 1px solid transparent; } }
    @layer ajustes { @media (forced-colors: active) { .distintivo { forced-color-adjust: none; border-color: CanvasText; } } }`;

  it("da por bueno el CSS del plan", () => {
    expect(distintivoEnCss(bueno)).toEqual({
      fondo: true,
      texto: true,
      coloresDelTema: [],
      conservaSuColor: true,
      bordeEnAltoContraste: true,
    });
  });

  it("acepta border: 1px solid CanvasText (atajo) y background-color", () => {
    const otro = bueno.replace("border-color: CanvasText", "border: 2px solid CanvasText").replace("background:", "background-color:");
    expect(distintivoEnCss(otro)).toMatchObject({ fondo: true, bordeEnAltoContraste: true });
  });

  it("echa en falta cada pieza que se quita o se estropea", () => {
    expect(distintivoEnCss(bueno.replace("var(--distintivo-fondo)", "var(--acento)")).fondo).toBe(false);
    expect(distintivoEnCss(bueno.replace("var(--distintivo-texto)", "var(--texto)")).texto).toBe(false);
    expect(distintivoEnCss(bueno.replace("forced-color-adjust: none;", "")).conservaSuColor).toBe(false);
    expect(distintivoEnCss(bueno.replace("border-color: CanvasText", "border-color: transparent")).bordeEnAltoContraste).toBe(false);
  });

  it("no da por buenos los colores fuera de su capa ni el borde fuera de forced-colors", () => {
    expect(distintivoEnCss(bueno.replace("@layer componentes", "@layer base")).fondo).toBe(false);
    const sinMedia = bueno.replace("@media (forced-colors: active)", "@media (min-width: 40rem)");
    expect(distintivoEnCss(sinMedia).bordeEnAltoContraste).toBe(false);
  });

  it("detecta que el distintivo se tiña con los tokens del tema", () => {
    const mal = bueno.replace("color: var(--distintivo-texto);", "color: var(--distintivo-texto); outline-color: var(--acento); background: var(--superficie);");
    expect(distintivoEnCss(mal).coloresDelTema).toEqual(["@layer componentes > .distintivo { background: var(--superficie) }"]);
  });
});

describe("estilos.css: el distintivo de staging (plan 3.4 y 5.2)", () => {
  it(".distintivo está en la capa componentes con --distintivo-fondo y --distintivo-texto", () => {
    const { fondo, texto } = distintivoEnCss(css);
    expect(fondo, "background: var(--distintivo-fondo) en @layer componentes").toBe(true);
    expect(texto, "color: var(--distintivo-texto) en @layer componentes").toBe(true);
  });

  it("es ámbar fijo: ningún color suyo sale de los tokens del tema", () => {
    expect(distintivoEnCss(css).coloresDelTema).toEqual([]);
  });

  it("en forced-colors conserva su color (forced-color-adjust: none) y lleva borde CanvasText", () => {
    const { conservaSuColor, bordeEnAltoContraste } = distintivoEnCss(css);
    expect(conservaSuColor, "forced-color-adjust: none").toBe(true);
    expect(bordeEnAltoContraste, "border o border-color con CanvasText en @media (forced-colors: active)").toBe(true);
  });

  it("el borde en alto contraste va en la capa ajustes", () => {
    const bordes = [
      ...declaracionesDeClase(css, "distintivo", "border"),
      ...declaracionesDeClase(css, "distintivo", "border-color"),
    ].filter((d) => /\bCanvasText\b/.test(d.valor));
    expect(bordes.length).toBeGreaterThan(0);
    expect(bordes.every((d) => enForcedColors(d.contexto))).toBe(true);
  });
});

describe("ningún .tsx lleva style= (B7)", () => {
  // Sin los tests: este test y otros pueden nombrar el atributo para hablar de él.
  const fuentes = import.meta.glob<string>(["./**/*.tsx", "!./**/*.test.tsx"], {
    query: "?raw",
    import: "default",
    eager: true,
  });

  it("encuentra los componentes de src/ (el glob no está vacío)", () => {
    const rutas = Object.keys(fuentes);
    expect(rutas).toContain("./App.tsx");
    expect(rutas.length).toBeGreaterThan(10);
    expect(rutas.some((ruta) => ruta.endsWith(".test.tsx"))).toBe(false);
  });

  it("ningún .tsx de src/ contiene style={", () => {
    const con = Object.entries(fuentes)
      .filter(([, texto]) => /\bstyle\s*=\s*\{/.test(texto))
      .map(([ruta]) => ruta);
    expect(con).toEqual([]);
  });

  it("la expresión detecta style={ con espacios y no confunde otros atributos", () => {
    const detecta = (texto: string) => /\bstyle\s*=\s*\{/.test(texto);
    expect(detecta('<div style={{ color: "red" }} />')).toBe(true);
    expect(detecta("<div style = {estilo} />")).toBe(true);
    expect(detecta('<div className="tarjeta" data-style="x" />')).toBe(false);
    expect(detecta("const estilo = { a: 1 };")).toBe(false);
  });
});
