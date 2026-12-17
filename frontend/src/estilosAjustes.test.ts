// Ajustes finales de `estilos.css` (mejora 03, tanda 8; plan 3.1, 3.3, 3.4 y 9, paso 8):
// alto contraste completo en la capa `ajustes`, movimiento, 44 px en lo pulsable, foco visible y
// el aviso de la proyección con `--error`.
//
// Ya cubierto en las tandas anteriores y que aquí NO se repite:
// - `prefers-contrast: more` (tokens `--texto-2`, `--linea`, `--contorno` y el trazo de gastos): A8 y
//   su extra en `tema/contraste.test.ts`, en las dos fuentes y en los 6 casos.
// - Ingresos con `CanvasText`, gastos con `Canvas` + `CanvasText`, el arco del anillo y el borde
//   y `forced-color-adjust` del distintivo: `estilos.test.ts` (F2, anillo y distintivo).
// - `transition` y `animation` solo dentro de `prefers-reduced-motion: no-preference`: B5.
//
// Cada comprobación vive en `pruebas/cssAjustes.ts` o `pruebas/cssToque.ts` y se prueba aquí con CSS
// de ejemplo: un verificador que nunca encuentra nada no protege nada.
import { describe, expect, it } from "vitest";

import css from "./estilos.css?raw";
import {
  bordeCanvasTextEn,
  capasDeClaseSinAltoContraste,
  colorDelAvisoEnProyeccion,
  conBordeTransparente,
  conservaSuColor,
  contornoHighlightEn,
  forcedColorsFueraDeAjustes,
  keyframesFueraDeMovimiento,
  problemasDelFocoVisible,
  selectoresQueQuitanElOutline,
  superficiesSinBordeEnAltoContraste,
  valorEnAltoContraste,
} from "./pruebas/cssAjustes";
import { contieneClase } from "./pruebas/estructuraCss";
import {
  alcanza,
  alturaMinimaDe,
  aRem,
  type ElementoDeCss,
  MINIMO_DE_TOQUE_REM,
  objetivosSinAlturaDeToque,
  variablesDeRaiz,
} from "./pruebas/cssToque";

const ORDEN = "@layer tokens, base, componentes, pantallas, ajustes;";

// --- forced-colors: cada regla, en la capa `ajustes` -------------------------------------------------

describe("verificadores de forced-colors (con CSS de ejemplo)", () => {
  const BUENO = `${ORDEN}
    @layer componentes {
      .tarjeta { border: 1px solid transparent; }
      .chips label, .interruptor label { border: 1px solid transparent; }
      .interruptor { border: 1px solid transparent; }
      .muestra { forced-color-adjust: none; }
    }
    @layer ajustes {
      @media (forced-colors: active) {
        .tarjeta, .chips label, .interruptor, .interruptor label { border-color: CanvasText; }
        .chips label:has(input:checked), .interruptor label:has(input:checked) { outline: 3px solid Highlight; }
        .serie-ingresos { fill: CanvasText; }
      }
    }`;

  it("forcedColorsFueraDeAjustes: nada en el CSS bueno; detecta el @media en cualquier otra capa", () => {
    expect(forcedColorsFueraDeAjustes(BUENO)).toEqual([]);
    const mal = `${ORDEN}
      @layer componentes { @media (forced-colors: active) { .chips label { border-color: CanvasText; } .x { outline: 3px solid Highlight; } } }
      @layer pantallas { @media ( forced-colors : active ) { .y { fill: CanvasText; } } }
      @layer ajustes { @media (forced-colors: active) { .z { fill: CanvasText; } } }`;
    expect(forcedColorsFueraDeAjustes(mal)).toEqual([
      "@layer componentes > @media (forced-colors: active) > .chips label { border-color: CanvasText }",
      "@layer componentes > @media (forced-colors: active) > .x { outline: 3px solid Highlight }",
      "@layer pantallas > @media ( forced-colors : active ) > .y { fill: CanvasText }",
    ]);
  });

  it("forcedColorsFueraDeAjustes: también ve un @media combinado con otra condición", () => {
    const mal = `${ORDEN}\n@layer base { @media (min-width: 1px) and (forced-colors: active) { a { color: CanvasText; } } }`;
    expect(forcedColorsFueraDeAjustes(mal)).toHaveLength(1);
  });

  it("capasDeClaseSinAltoContraste: no cuenta lo de ajustes dentro de forced-colors, pero sí lo demás de ajustes", () => {
    expect(capasDeClaseSinAltoContraste(BUENO, "chips")).toEqual(["@layer componentes"]);
    expect(capasDeClaseSinAltoContraste(BUENO, "interruptor")).toEqual(["@layer componentes"]);
    const fuera = BUENO.replace("@media (forced-colors: active)", "@media (min-width: 40rem)");
    expect(capasDeClaseSinAltoContraste(fuera, "chips")).toEqual(["@layer componentes", "@layer ajustes"]);
    const enOtraCapa = BUENO.replace("@layer ajustes", "@layer pantallas");
    expect(capasDeClaseSinAltoContraste(enOtraCapa, "chips")).toEqual(["@layer componentes", "@layer pantallas"]);
  });

  it("bordeCanvasTextEn: acepta border y border-color, pide el selector exacto y la capa ajustes", () => {
    expect(bordeCanvasTextEn(BUENO, ".chips label")).toBe(true);
    expect(bordeCanvasTextEn(BUENO, ".interruptor")).toBe(true);
    expect(bordeCanvasTextEn(BUENO, ".movimientos")).toBe(false);
    expect(bordeCanvasTextEn(BUENO.replace("border-color: CanvasText", "border: 2px solid CanvasText"), ".tarjeta")).toBe(true);
    expect(bordeCanvasTextEn(BUENO.replace("border-color: CanvasText", "border-color: transparent"), ".tarjeta")).toBe(false);
    expect(bordeCanvasTextEn(BUENO.replace("@layer ajustes", "@layer componentes"), ".tarjeta")).toBe(false);
  });

  it("contornoHighlightEn: pide outline: 3px solid Highlight en ajustes, y el selector que se le diga", () => {
    const chip = (s: string) => contieneClase(s, "chips") && s.includes(":checked");
    expect(contornoHighlightEn(BUENO, chip)).toBe(true);
    expect(contornoHighlightEn(BUENO.replace("3px solid Highlight", "1px solid Highlight"), chip)).toBe(false);
    expect(contornoHighlightEn(BUENO.replace("3px solid Highlight", "3px solid CanvasText"), chip)).toBe(false);
    expect(contornoHighlightEn(BUENO.replace("@layer ajustes", "@layer componentes"), chip)).toBe(false);
    expect(contornoHighlightEn(BUENO.replace(".chips label:has(input:checked), ", ""), chip)).toBe(false);
  });

  it("valorEnAltoContraste y conservaSuColor: dicen si la clase recibe el valor en ajustes / en cualquier capa", () => {
    expect(valorEnAltoContraste(BUENO, "serie-ingresos", "fill", "CanvasText")).toBe(true);
    expect(valorEnAltoContraste(BUENO, "serie-ingresos", "fill", "Canvas")).toBe(false);
    expect(valorEnAltoContraste(BUENO.replace("@layer ajustes", "@layer pantallas"), "serie-ingresos", "fill", "CanvasText")).toBe(false);
    expect(conservaSuColor(BUENO, "muestra")).toBe(true);
    expect(conservaSuColor(BUENO.replace("forced-color-adjust: none", "forced-color-adjust: auto"), "muestra")).toBe(false);
  });

  it("conBordeTransparente: el borde de la superficie va fuera de cualquier @media", () => {
    expect(conBordeTransparente(BUENO, ".tarjeta")).toBe(true);
    expect(conBordeTransparente(BUENO, ".chips label")).toBe(true);
    expect(conBordeTransparente(BUENO.replace("border: 1px solid transparent; }\n      .chips", "border: 0; }\n      .chips"), ".tarjeta")).toBe(false);
    const enMedia = `${ORDEN}\n@layer componentes { @media (min-width: 1px) { .tarjeta { border: 1px solid transparent; } } }`;
    expect(conBordeTransparente(enMedia, ".tarjeta")).toBe(false);
  });

  it("superficiesSinBordeEnAltoContraste: da por buena la hoja completa y nombra la superficie olvidada", () => {
    expect(superficiesSinBordeEnAltoContraste(BUENO)).toEqual([]);
    expect(superficiesSinBordeEnAltoContraste(BUENO.replace(".tarjeta, .chips label,", ".chips label,"))).toEqual([".tarjeta"]);
    const trasladado = BUENO.replace("@layer ajustes", "@layer componentes");
    expect(superficiesSinBordeEnAltoContraste(trasladado)).toEqual([".tarjeta", ".chips label", ".interruptor label", ".interruptor"]);
  });
});

describe("estilos.css: forced-colors vive en la capa ajustes (pendiente de la tanda 4)", () => {
  it("ninguna regla de forced-colors fuera de `ajustes`, para ninguna clase (tabla 3.3)", () => {
    expect(forcedColorsFueraDeAjustes(css)).toEqual([]);
  });

  it("el verificador salta si una regla de alto contraste vuelve a `componentes` (mutación)", () => {
    const mal = css.replace("@layer componentes {", "@layer componentes {\n  @media (forced-colors: active) { .tarjeta { border-color: CanvasText; } }");
    expect(mal).not.toBe(css);
    // Una más que las que haya hoy (el verificador cuenta también las que ya están fuera).
    expect(forcedColorsFueraDeAjustes(mal)).toHaveLength(forcedColorsFueraDeAjustes(css).length + 1);
  });

  it(".chips e .interruptor solo salen de `componentes` para el alto contraste, y ahí van en `ajustes`", () => {
    for (const clase of ["chips", "interruptor"]) {
      expect(capasDeClaseSinAltoContraste(css, clase), clase).toEqual(["@layer componentes"]);
    }
  });
});

describe("estilos.css: forced-colors completo (plan 3.4)", () => {
  // Superficies de 3.4: `.tarjeta`, `.barra`, `.hoja-mas`, `.movimientos`, chips e interruptor.
  // El chip y el interruptor son píldoras que se dibujan en su etiqueta; el interruptor, además,
  // tiene su propia caja (el `fieldset`).
  const SUPERFICIES = [".tarjeta", ".barra", ".hoja-mas", ".movimientos", ".chips label", ".interruptor", ".interruptor label"];

  it.each(SUPERFICIES)("%s lleva siempre border: 1px solid transparent (el borde que forced-colors pinta del color del texto)", (selector) => {
    expect(conBordeTransparente(css, selector)).toBe(true);
  });

  it.each(SUPERFICIES)("%s lleva border-color: CanvasText en ajustes, dentro de forced-colors", (selector) => {
    expect(bordeCanvasTextEn(css, selector), `falta ${selector} { border-color: CanvasText } en @layer ajustes > @media (forced-colors: active)`).toBe(true);
  });

  it("toda superficie con borde transparente tiene su borde CanvasText en ajustes (ninguna olvidada)", () => {
    expect(superficiesSinBordeEnAltoContraste(css)).toEqual([]);
  });

  // Revisor, segunda pasada: lo elegido (chip, interruptor, destino) se marca con un BORDE Highlight
  // (se prueba en `estilosCorrecciones.test.ts`, con `problemasDeFocoFrenteAElegido`). El `outline`
  // queda para el foco (CanvasText): ninguna regla de alto contraste usa ya `outline: 3px solid Highlight`.
  it("ningún selector lleva outline: 3px solid Highlight en alto contraste (el outline es del foco)", () => {
    expect(contornoHighlightEn(css, () => true)).toBe(false);
  });

  it("la línea y los puntos de la tasa son CanvasText en alto contraste (los gráficos de una serie)", () => {
    expect(valorEnAltoContraste(css, "linea-tasa", "stroke", "CanvasText")).toBe(true);
    expect(valorEnAltoContraste(css, "punto-tasa", "fill", "CanvasText")).toBe(true);
  });

  it("las muestras del tema conservan su color (información) y llevan borde CanvasText en ajustes", () => {
    expect(conservaSuColor(css, "muestra")).toBe(true);
    expect(bordeCanvasTextEn(css, ".muestra")).toBe(true);
  });
});

// --- movimiento -----------------------------------------------------------------------------------

describe("keyframesFueraDeMovimiento (con CSS de ejemplo)", () => {
  const bueno = `${ORDEN}
    @layer ajustes {
      @media ( prefers-reduced-motion : no-preference ) {
        .hoja-mas[open] { animation: crece 0.2s; }
        @keyframes crece { from { transform: scale(0.96); } }
      }
    }`;

  it("acepta @keyframes dentro de prefers-reduced-motion: no-preference", () => {
    expect(keyframesFueraDeMovimiento(bueno)).toEqual([]);
  });

  it("detecta @keyframes sueltos, en capa o en otro @media (también el contrario: reduce)", () => {
    const mal = `${ORDEN}
      @layer componentes { @keyframes a { from { opacity: 0; } to { opacity: 1; } } }
      @layer ajustes { @media (prefers-reduced-motion: reduce) { @keyframes b { from { opacity: 0; } } } }
      @layer pantallas { @media (min-width: 40rem) { @keyframes c { from { opacity: 0; } } } }
      ${bueno}`;
    expect(keyframesFueraDeMovimiento(mal)).toEqual(["@keyframes a", "@keyframes b", "@keyframes c"]);
  });
});

describe("estilos.css: el movimiento (plan 3.4)", () => {
  it("ninguna @keyframes fuera de @media (prefers-reduced-motion: no-preference)", () => {
    expect(keyframesFueraDeMovimiento(css)).toEqual([]);
  });

  it("el verificador salta si se saca la @keyframes del bloque (mutación)", () => {
    const mal = css.replace("@layer ajustes {", "@layer ajustes {\n  @keyframes suelta { from { opacity: 0; } }");
    expect(mal).not.toBe(css);
    expect(keyframesFueraDeMovimiento(mal)).toEqual(["@keyframes suelta"]);
  });
});

// --- 44 px ---------------------------------------------------------------------------------------

describe("aRem: lee longitudes como el navegador (con valores de ejemplo)", () => {
  const variables = new Map([
    ["--alto-toque", "2.75rem"],
    ["--alto-barra", "4rem"],
    ["--e1", "0.25rem"],
    ["--circular", "var(--circular)"],
  ]);

  it("rem y px (16 px = 1rem), también con decimales", () => {
    expect(aRem("2.75rem")).toBe(2.75);
    expect(aRem("44px")).toBe(2.75);
    expect(aRem("0.5rem")).toBe(0.5);
    expect(aRem("0")).toBe(0);
  });

  it("var(), con valor de respaldo, y los tokens de `:root`", () => {
    expect(aRem("var(--alto-toque)", variables)).toBe(2.75);
    expect(aRem("var(--no-existe, 3rem)", variables)).toBe(3);
  });

  it("max(), min() y calc(), también con aritmética dentro de max() como en la barra", () => {
    expect(aRem("max(4rem, var(--alto-toque))", variables)).toBe(4);
    expect(aRem("min(3rem, 2rem)")).toBe(2);
    expect(aRem("max(var(--alto-toque), var(--alto-barra) - 2 * var(--e1) - 2px)", variables)).toBe(3.375);
    expect(aRem("calc(var(--alto-toque) / 2 + 1rem)", variables)).toBe(2.375);
    expect(aRem("calc((1rem + 1rem) * 2)")).toBe(4);
  });

  it("lo que no sabe leer, o no es una longitud, da null (y cuenta como que no llega)", () => {
    expect(aRem("auto")).toBeNull();
    expect(aRem("50%")).toBeNull();
    expect(aRem("var(--no-existe)", variables)).toBeNull();
    expect(aRem("var(--circular)", variables)).toBeNull();
    expect(aRem("max(1rem, env(safe-area-inset-bottom))")).toBeNull();
    expect(aRem("calc(100% - 1rem)")).toBeNull();
    expect(aRem("2")).toBeNull(); // un número sin unidad no es una altura
    expect(aRem("1rem + 2")).toBeNull();
    expect(aRem("2rem * 2rem")).toBeNull();
    expect(aRem("max(1rem")).toBeNull();
  });
});

describe("alcanza y alturaMinimaDe: qué reglas llegan a un elemento (con CSS de ejemplo)", () => {
  const boton: ElementoDeCss = { tag: "button" };
  const enBarra: ElementoDeCss = { tag: "button", ancestros: [{ tag: "nav", clases: ["barra"] }] };
  const etiquetaDeChip: ElementoDeCss = {
    tag: "label",
    ancestros: [{ tag: "form" }, { tag: "fieldset", clases: ["chips"] }],
  };

  it("alcanza: etiqueta, clases, atributos, descendiente y hijo; ignora lo que depende de un estado", () => {
    expect(alcanza("button", boton)).toBe(true);
    expect(alcanza("input", boton)).toBe(false);
    expect(alcanza(".barra button", enBarra)).toBe(true);
    expect(alcanza(".barra button", boton)).toBe(false);
    expect(alcanza(".barra > button", enBarra)).toBe(true);
    expect(alcanza("nav.barra>button", enBarra)).toBe(true);
    expect(alcanza(".chips label", etiquetaDeChip)).toBe(true);
    expect(alcanza(".chips > label", etiquetaDeChip)).toBe(true);
    expect(alcanza("form > label", etiquetaDeChip)).toBe(false); // el padre es el fieldset
    expect(alcanza("form label", etiquetaDeChip)).toBe(true);
    expect(alcanza("button:hover", boton)).toBe(false);
    expect(alcanza("button:disabled", boton)).toBe(false);
    expect(alcanza(".chips label:has(input:checked)", etiquetaDeChip)).toBe(false);
    expect(alcanza("button::before", boton)).toBe(false);
    expect(alcanza('button[aria-current="page"]', boton)).toBe(false);
    expect(alcanza('button[aria-current="page"]', { tag: "button", atributos: { "aria-current": "page" } })).toBe(true);
    expect(alcanza("*", boton)).toBe(true);
  });

  const EJEMPLO = `${ORDEN}
    @layer tokens { :root { --alto-toque: 2.75rem; --alto-barra: 4rem; --e1: 0.25rem; } }
    @layer base { input, button, select { min-height: var(--alto-toque); } }
    @layer componentes {
      .barra button { min-height: max(var(--alto-toque), var(--alto-barra) - 2 * var(--e1) - 2px); }
      .chips label { min-height: 44px; }
      button:hover { min-height: 1rem; }
    }`;

  it("alturaMinimaDe: resuelve tokens, max() y px, y elige la regla más específica de la capa más alta", () => {
    expect(alturaMinimaDe(EJEMPLO, boton).rem).toBe(2.75);
    expect(alturaMinimaDe(EJEMPLO, enBarra).rem).toBe(3.375);
    expect(alturaMinimaDe(EJEMPLO, enBarra).regla).toBe(
      "@layer componentes > .barra button { min-height: max(var(--alto-toque), var(--alto-barra) - 2 * var(--e1) - 2px) }",
    );
    expect(alturaMinimaDe(EJEMPLO, etiquetaDeChip).rem).toBe(2.75);
  });

  it("alturaMinimaDe: una capa posterior gana aunque su selector sea menos específico", () => {
    const pisado = `${EJEMPLO}\n@layer pantallas { button { min-height: 2rem; } }`;
    expect(alturaMinimaDe(pisado, enBarra).rem).toBe(2);
  });

  it("alturaMinimaDe: en la misma capa gana la especificidad, y a igualdad, el orden", () => {
    const misma = `${ORDEN}\n@layer base { .a button { min-height: 3rem; } button { min-height: 1rem; } }`;
    expect(alturaMinimaDe(misma, { tag: "button", ancestros: [{ tag: "div", clases: ["a"] }] }).rem).toBe(3);
    const orden = `${ORDEN}\n@layer base { button { min-height: 3rem; } button { min-height: 1rem; } }`;
    expect(alturaMinimaDe(orden, boton).rem).toBe(1);
  });

  it("alturaMinimaDe: sin regla, o con un valor ilegible, da rem null", () => {
    expect(alturaMinimaDe(EJEMPLO, { tag: "summary" })).toEqual({ rem: null, regla: null });
    const rara = `${ORDEN}\n@layer base { button { min-height: fit-content; } }`;
    expect(alturaMinimaDe(rara, boton).rem).toBeNull();
    expect(alturaMinimaDe(rara, boton).regla).toContain("fit-content");
  });

  it("alturaMinimaDe: lo que no se decide sin la pantalla (@media) no cuenta", () => {
    const conMedia = `${EJEMPLO}\n@layer ajustes { @media (min-width: 40rem) { button { min-height: 1rem; } } }`;
    expect(alturaMinimaDe(conMedia, boton).rem).toBe(2.75);
  });

  it("variablesDeRaiz: lee los tokens de :root", () => {
    expect(variablesDeRaiz(EJEMPLO).get("--alto-toque")).toBe("2.75rem");
  });

  it("objetivosSinAlturaDeToque: nombra los que no llegan a 2,75rem y por qué", () => {
    const objetivos = [
      { nombre: "button", el: boton },
      { nombre: ".barra button", el: enBarra },
      { nombre: "summary", el: { tag: "summary" } },
    ];
    expect(objetivosSinAlturaDeToque(EJEMPLO, objetivos)).toEqual(["summary: sin min-height legible (ninguna regla)"]);
    const corto = EJEMPLO.replace("min-height: 44px;", "min-height: 40px;").replace("input, button, select { min-height: var(--alto-toque); }", "input, button, select { min-height: 2.5rem; }");
    expect(objetivosSinAlturaDeToque(corto, [{ nombre: "button", el: boton }, { nombre: ".chips label", el: etiquetaDeChip }])).toEqual([
      "button: 2.5rem (@layer base > input, button, select { min-height: 2.5rem })",
      ".chips label: 2.5rem (@layer componentes > .chips label { min-height: 40px })",
    ]);
  });
});

describe("estilos.css: todo lo pulsable llega a 44 px (--alto-toque, 2,75rem)", () => {
  // Excepción razonada: `.enlace` (los enlaces en línea). WCAG 2.5.8 (tamaño del objetivo, mínimo,
  // AA) pide 24 px y admite un objetivo menor si hay espacio alrededor o si es un enlace dentro de una
  // frase; el criterio de 44 px es de la propia app. Hoy `button.enlace` (el "Deshacer" y similares)
  // es un <button> que hereda 2,75rem de `button` y no declara su propio `min-height`, así que la
  // excepción no hace falta y se le exige igual (más estricto que WCAG). Si el implementador necesita
  // acortarlo de verdad, que quite la entrada de abajo con esa razón: no es una regla de forma.
  const OBJETIVOS: { nombre: string; el: ElementoDeCss }[] = [
    { nombre: "button", el: { tag: "button" } },
    { nombre: "button.secundario", el: { tag: "button", clases: ["secundario"] } },
    { nombre: "button.enlace (excepción WCAG 2.5.8 no usada, ver arriba)", el: { tag: "button", clases: ["enlace"] } },
    { nombre: ".boton-plantilla", el: { tag: "button", clases: ["boton-plantilla"], ancestros: [{ tag: "div", clases: ["rejilla-plantillas"] }] } },
    { nombre: "etiqueta de .chips", el: { tag: "label", ancestros: [{ tag: "form" }, { tag: "fieldset", clases: ["chips"] }] } },
    { nombre: "etiqueta de .interruptor", el: { tag: "label", ancestros: [{ tag: "form" }, { tag: "fieldset", clases: ["interruptor"] }] } },
    { nombre: "botones de .barra", el: { tag: "button", ancestros: [{ tag: "nav", clases: ["barra"] }] } },
    {
      nombre: "baldosas de .hoja-mas",
      el: { tag: "button", ancestros: [{ tag: "dialog", clases: ["hoja-mas"] }, { tag: "ul" }, { tag: "li" }] },
    },
    { nombre: "Borrar de .movimientos", el: { tag: "button", ancestros: [{ tag: "ul", clases: ["movimientos"] }, { tag: "li" }] } },
    { nombre: "botones de .lista-tickets", el: { tag: "button", ancestros: [{ tag: "ul", clases: ["lista-tickets"] }, { tag: "li" }] } },
    { nombre: "opción de .temas (.opcion)", el: { tag: "label", clases: ["opcion"], ancestros: [{ tag: "fieldset", clases: ["temas"] }] } },
    { nombre: "input", el: { tag: "input" } },
    { nombre: "select", el: { tag: "select" } },
    { nombre: "summary", el: { tag: "summary" } },
  ];

  it("--alto-toque vale al menos 2,75rem (44 px)", () => {
    expect(aRem("var(--alto-toque)", variablesDeRaiz(css))).toBeGreaterThanOrEqual(MINIMO_DE_TOQUE_REM);
  });

  it("cada objetivo pulsable tiene un min-height de al menos --alto-toque", () => {
    expect(objetivosSinAlturaDeToque(css, OBJETIVOS)).toEqual([]);
  });

  it("el verificador salta si el CSS real baja el alto (mutación: todos los min-height a 2rem)", () => {
    const corto = css.replaceAll("min-height: var(--alto-toque);", "min-height: 2rem;");
    expect(corto).not.toBe(css);
    expect(objetivosSinAlturaDeToque(corto, OBJETIVOS).length).toBeGreaterThanOrEqual(8);
  });

  it("el verificador salta si una capa posterior pisa el alto de la barra (mutación)", () => {
    const pisado = css.replace("@layer ajustes {", "@layer ajustes {\n  .barra button { min-height: 2rem; }");
    expect(objetivosSinAlturaDeToque(pisado, OBJETIVOS).map((m) => m.split(":")[0])).toEqual(["botones de .barra"]);
  });
});

// --- foco visible ---------------------------------------------------------------------------------

describe("verificadores del foco (con CSS de ejemplo)", () => {
  const bueno = `${ORDEN}
    @layer base { :focus-visible { outline: 3px solid var(--acento); outline-offset: 2px; } }
    @layer componentes { main:focus { outline: none; } }`;

  it("problemasDelFocoVisible: da por bueno el outline con token y de 2px o más", () => {
    expect(problemasDelFocoVisible(bueno)).toEqual([]);
    expect(problemasDelFocoVisible(bueno.replace("var(--acento)", "var(--foco)"))).toEqual([]);
    expect(problemasDelFocoVisible(bueno.replace("3px", "2px"))).toEqual([]);
  });

  it("problemasDelFocoVisible: echa en falta la regla, un color escrito a mano, outline: none o un trazo fino", () => {
    expect(problemasDelFocoVisible(`${ORDEN}\n@layer base { a { color: red; } }`)).toHaveLength(1);
    expect(problemasDelFocoVisible(bueno.replace(":focus-visible", "a:focus"))).toHaveLength(1);
    expect(problemasDelFocoVisible(bueno.replace("@layer base", "@layer componentes"))).toHaveLength(1);
    expect(problemasDelFocoVisible(bueno.replace("var(--acento)", "Highlight"))).toHaveLength(1);
    expect(problemasDelFocoVisible(bueno.replace("3px solid var(--acento)", "none"))).toHaveLength(1);
    expect(problemasDelFocoVisible(bueno.replace("3px", "1px"))).toHaveLength(1);
  });

  it("selectoresQueQuitanElOutline: ve none, 0, hidden y sus formas largas, y no el outline-offset", () => {
    expect(selectoresQueQuitanElOutline(bueno)).toEqual(["main:focus"]);
    const mal = `${ORDEN}
      @layer base { a { outline: 0; } b { outline: none !important; } c { outline-style: none; } d { outline-width: 0; } e { outline: hidden; } }
      @layer componentes { f { outline: 0 none; } g { outline-offset: 0; outline: 3px solid red; } .h:focus-visible { outline: 0px; } }`;
    expect(selectoresQueQuitanElOutline(mal)).toEqual(["a", "b", "c", "d", "e", "f", ".h:focus-visible"]);
  });
});

describe("estilos.css: foco visible (plan 3.1 y tanda 3)", () => {
  it("existe :focus-visible en base con un outline visible que usa un token (var(--acento))", () => {
    expect(problemasDelFocoVisible(css)).toEqual([]);
  });

  it(":focus-visible de base usa, en concreto, el acento (contrasta 3:1 con fondo y superficie, A4)", () => {
    const regla = /:focus-visible\s*\{\s*outline:\s*([^;]+);/.exec(css);
    expect(regla?.[1]).toContain("var(--acento)");
  });

  it("main:focus { outline: none } es la única regla que quita el outline (el foco programático al cambiar de vista)", () => {
    expect(selectoresQueQuitanElOutline(css)).toEqual(["main:focus"]);
  });

  it("el verificador salta si se quita el outline al foco visible de base (mutación)", () => {
    const mal = css.replace(":focus-visible {\n    outline: 3px solid var(--acento);", ":focus-visible {\n    outline: none;");
    expect(mal).not.toBe(css);
    expect(problemasDelFocoVisible(mal)).toHaveLength(1);
    expect(selectoresQueQuitanElOutline(mal)).toContain(":focus-visible");
  });
});

// --- el aviso de la proyección ----------------------------------------------------------------------

describe("colorDelAvisoEnProyeccion (con CSS de ejemplo)", () => {
  const bueno = `${ORDEN}
    @layer componentes { .aviso { color: var(--error); font-weight: 600; } }
    @layer pantallas { .tarjeta.proyeccion { background: var(--superficie-2); } }`;

  it("sin regla propia gana .aviso; con .proyeccion .aviso, la de la capa posterior", () => {
    expect(colorDelAvisoEnProyeccion(bueno)).toBe("var(--error)");
    expect(colorDelAvisoEnProyeccion(`${bueno}\n@layer pantallas { .proyeccion .aviso { color: var(--texto); } }`)).toBe("var(--texto)");
    expect(colorDelAvisoEnProyeccion(`${bueno}\n@layer pantallas { .tarjeta.proyeccion .aviso { color: var(--texto); } }`)).toBe("var(--texto)");
  });

  it("a igualdad de capa gana la última del archivo, y una capa anterior no pisa a una posterior", () => {
    const orden = `${bueno}\n@layer componentes { .proyeccion .aviso { color: var(--texto); } .aviso { color: var(--error); } }`;
    expect(colorDelAvisoEnProyeccion(orden)).toBe("var(--error)");
    const capa = `${ORDEN}\n@layer pantallas { .aviso { color: var(--error); } }\n@layer base { .proyeccion .aviso { color: var(--texto); } }`;
    expect(colorDelAvisoEnProyeccion(capa)).toBe("var(--error)");
  });

  it("no confunde otras clases: .avisos, .aviso-registro ni un .aviso de otro bloque", () => {
    const otras = `${ORDEN}\n@layer pantallas { .avisos p { color: red; } .aviso-registro { color: red; } .movimientos .aviso { color: var(--texto); } }`;
    expect(colorDelAvisoEnProyeccion(otras)).toBeNull();
  });
});

describe("estilos.css: el aviso de la proyección vuelve a usar --error (tanda 6)", () => {
  it(".proyeccion .aviso pinta con var(--error): sobre --superficie-2 da entre 5,08:1 y 6,39:1 (contraste.test.ts)", () => {
    expect(colorDelAvisoEnProyeccion(css)).toBe("var(--error)");
  });

  it("el verificador salta con el color anterior (--texto) (mutación)", () => {
    const mal = `${css}\n@layer pantallas { .proyeccion .aviso { color: var(--texto); } }`;
    expect(colorDelAvisoEnProyeccion(mal)).toBe("var(--texto)");
  });
});
