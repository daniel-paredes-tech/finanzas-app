// Correcciones del revisor sobre `estilos.css` (mejora 03, ronda tras la primera pasada).
//
//  1. Ancho del importe: ninguna rejilla de `form` con una pista `auto` o `1fr` a secas.
//  2. `.hoja-mas ul`: columnas con `minmax(0, ...)` y baldosas que cortan palabras.
//  4. El relleno de la hoja va en `.hoja-mas-cuerpo`, no en el `<dialog>`.
//  5. Alto contraste: el foco (`outline` CanvasText) frente a lo elegido (BORDE Highlight, sin `outline`).
//  6. `.cifra-valor-menor`: la frase "Sin ingresos este mes" en un tamaño menor que la cifra.
//  8. `superficiesSinBordeEnAltoContraste` solo cuenta los bordes de verdad transparentes.
//
// Los verificadores viven en `pruebas/cssRejillas.ts` y `pruebas/cssAjustes.ts` y se prueban primero
// con CSS de ejemplo: un verificador que nunca encuentra nada no protege nada. Las pruebas de
// mutación sobre el CSS real añaden una regla mala al final del archivo, para que valgan antes y
// después de la corrección.
import { describe, expect, it } from "vitest";

import css from "./estilos.css?raw";
import { problemasDeFocoFrenteAElegido, superficiesSinBordeEnAltoContraste, tamanoDeLetraQueGana } from "./pruebas/cssAjustes";
import {
  baldosasDeLaHojaCortanPalabras,
  pistasDeColumnas,
  pistasQueEnsanchan,
  pistasSinMinimoFlexible,
  plantillaDeColumnasEn,
  plantillasDeLaHoja,
  problemasDelRellenoDeLaHoja,
  rejillasDeFormQueEnsanchan,
} from "./pruebas/cssRejillas";
import { aRem, variablesDeRaiz } from "./pruebas/cssToque";

const ORDEN = "@layer tokens, base, componentes, pantallas, ajustes;";
/** `minmax(0,1fr)` y `minmax(0, 1fr)` son lo mismo. */
const sinEspaciosTrasComa = (valor: string | null) => (valor ?? "").replace(/\s*,\s*/g, ", ");

// --- 1. rejillas de form ----------------------------------------------------------------------------

describe("pistasDeColumnas y pistasQueEnsanchan (con valores de ejemplo)", () => {
  it("pistasDeColumnas despliega repeat(N, ...), no cuenta nombres de línea y trata auto-fill una vez", () => {
    expect(pistasDeColumnas("repeat(3, minmax(0, 1fr))")).toEqual(["minmax(0, 1fr)", "minmax(0, 1fr)", "minmax(0, 1fr)"]);
    expect(pistasDeColumnas("auto 1fr auto 1fr auto")).toEqual(["auto", "1fr", "auto", "1fr", "auto"]);
    expect(pistasDeColumnas("repeat(auto-fill, minmax(9rem, 1fr))")).toEqual(["minmax(9rem, 1fr)"]);
    expect(pistasDeColumnas("[a] 1fr [b]")).toEqual(["1fr"]);
    expect(pistasDeColumnas("minmax(5rem, 8rem) minmax(0, 1fr) auto")).toEqual(["minmax(5rem, 8rem)", "minmax(0, 1fr)", "auto"]);
  });

  it("pistasQueEnsanchan: una fr a secas, repeat de fr, un minmax con mínimo auto y un auto que es la única pista", () => {
    expect(pistasQueEnsanchan("1fr")).toEqual(["1fr"]);
    expect(pistasQueEnsanchan("2fr 1fr")).toEqual(["2fr", "1fr"]);
    expect(pistasQueEnsanchan("repeat(3, 1fr)")).toEqual(["1fr", "1fr", "1fr"]);
    expect(pistasQueEnsanchan("auto")).toEqual(["auto"]);
    expect(pistasQueEnsanchan("minmax(auto, 1fr)")).toEqual(["minmax(auto, 1fr)"]);
    expect(pistasQueEnsanchan("minmax(min-content, 1fr)")).toHaveLength(1);
    expect(pistasQueEnsanchan("auto 1fr auto 1fr auto")).toEqual(["1fr", "1fr"]);
  });

  it("pistasQueEnsanchan: minmax(0, ...), minimos fijos, min(..., 100%) y los auto de una plantilla con varias pistas, no", () => {
    expect(pistasQueEnsanchan("minmax(0, 1fr)")).toEqual([]);
    expect(pistasQueEnsanchan("repeat(3, minmax(0, 1fr))")).toEqual([]);
    expect(pistasQueEnsanchan("auto minmax(0, 1fr) auto minmax(0, 1fr) auto")).toEqual([]);
    expect(pistasQueEnsanchan("repeat(auto-fit, minmax(min(8rem, 100%), 1fr))")).toEqual([]);
    expect(pistasQueEnsanchan("repeat(auto-fill, minmax(9rem, 1fr))")).toEqual([]);
    expect(pistasQueEnsanchan("minmax(5rem, 8rem) minmax(0, 1fr) auto")).toEqual([]);
  });

  it("pistasSinMinimoFlexible: solo vale minmax con mínimo 0 o min(..., 100%) en TODAS las pistas", () => {
    expect(pistasSinMinimoFlexible("repeat(3, minmax(0, 1fr))")).toEqual([]);
    expect(pistasSinMinimoFlexible("repeat(3, minmax(min(5rem, 100%), 1fr))")).toEqual([]);
    expect(pistasSinMinimoFlexible("repeat(3, minmax(min(100%, 5rem), 1fr))")).toEqual([]);
    expect(pistasSinMinimoFlexible("repeat(3, 1fr)")).toHaveLength(3);
    expect(pistasSinMinimoFlexible("repeat(3, minmax(5rem, 1fr))")).toHaveLength(3);
    expect(pistasSinMinimoFlexible("repeat(3, minmax(auto, 1fr))")).toHaveLength(3);
    expect(pistasSinMinimoFlexible("minmax(0, 1fr) 1fr minmax(0, 1fr)")).toEqual(["1fr"]);
    expect(pistasSinMinimoFlexible("repeat(auto-fill, minmax(9rem, 1fr))")).toHaveLength(1);
  });
});

describe("rejillasDeFormQueEnsanchan (con CSS de ejemplo)", () => {
  const BUENO = `${ORDEN}
    @layer base { form { display: grid; gap: 0.5rem; grid-template-columns: minmax(0, 1fr); } }
    @layer pantallas {
      .filtros { grid-template-columns: minmax(0, 1fr); }
      @media (min-width: 36rem) { .filtros { grid-template-columns: auto minmax(0, 1fr) auto minmax(0, 1fr) auto; } }
      .cifras { grid-template-columns: repeat(auto-fit, minmax(min(8rem, 100%), 1fr)); }
      .rejilla-plantillas { grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); }
      .barras li { grid-template-columns: minmax(5rem, 8rem) minmax(0, 1fr) auto; }
      .dos-columnas { grid-template-columns: 1fr 1fr; }
    }`;

  it("da por bueno el CSS con minmax(0, 1fr), e ignora las rejillas que no son de un form", () => {
    expect(rejillasDeFormQueEnsanchan(BUENO, ["filtros"])).toEqual([]);
    expect(rejillasDeFormQueEnsanchan(BUENO)).toEqual([]);
  });

  it("detecta 1fr, auto, repeat(N, 1fr) y minmax(auto, ...) en un form", () => {
    for (const mala of ["1fr", "auto", "repeat(2, 1fr)", "minmax(auto, 1fr)", "2fr 1fr"]) {
      const css = BUENO.replace("grid-template-columns: minmax(0, 1fr); } }", `grid-template-columns: ${mala}; } }`);
      expect(css).not.toBe(BUENO);
      const problemas = rejillasDeFormQueEnsanchan(css, ["filtros"]);
      expect(problemas, mala).toHaveLength(1);
      expect(problemas[0], mala).toContain("@layer base > form");
    }
  });

  it("detecta una clase de form (.filtros) con 1fr, también dentro de @media, si se dice que es un form", () => {
    const enMedia = BUENO.replace("auto minmax(0, 1fr) auto minmax(0, 1fr) auto", "auto 1fr auto 1fr auto");
    expect(rejillasDeFormQueEnsanchan(enMedia, ["filtros"])).toHaveLength(1);
    expect(rejillasDeFormQueEnsanchan(enMedia, ["filtros"])[0]).toContain("@media (min-width: 36rem) > .filtros");
    // Sin saber que .filtros es un form, no puede acusarla.
    expect(rejillasDeFormQueEnsanchan(enMedia)).toEqual([]);
    const sola = BUENO.replace(".filtros { grid-template-columns: minmax(0, 1fr); }", ".filtros { grid-template-columns: 1fr; }");
    expect(rejillasDeFormQueEnsanchan(sola, ["filtros"])).toHaveLength(1);
  });

  it("detecta `.tarjeta form`, `form.clase` y una lista de selectores en la que va un form", () => {
    for (const selector of [".tarjeta form", "form.formulario", "dialog, form"]) {
      const mal = `${BUENO}\n@layer pantallas { ${selector} { grid-template-columns: 1fr; } }`;
      expect(rejillasDeFormQueEnsanchan(mal), selector).toHaveLength(1);
    }
    const noEsForm = `${BUENO}\n@layer pantallas { .formulario-limite { grid-template-columns: 1fr; } form-x { grid-template-columns: 1fr; } }`;
    expect(rejillasDeFormQueEnsanchan(noEsForm)).toEqual([]);
  });
});

describe("rejillasDeFormQueEnsanchan: rejillas implícitas, un `display: grid` sin columnas (con CSS de ejemplo)", () => {
  const BUENO = `${ORDEN}
    @layer base {
      form { display: grid; grid-template-columns: minmax(0, 1fr); }
      form details[open] { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0.5rem; }
    }
    @layer pantallas {
      .formulario-limite, .nuevo-presupuesto { display: grid; grid-template-columns: minmax(0, 1fr); }
      .cifras { display: grid; }
      .tarjeta details[open] { display: grid; }
    }`;

  it("da por buenas las rejillas de form con columnas, e ignora las que no son de un form (.cifras, .tarjeta details)", () => {
    expect(rejillasDeFormQueEnsanchan(BUENO, ["nuevo-presupuesto"])).toEqual([]);
  });

  it("detecta `form details[open] { display: grid }` sin columnas (empieza por `form`)", () => {
    const mal = BUENO.replace("form details[open] { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0.5rem; }", "form details[open] { display: grid; gap: 0.5rem; }");
    expect(mal).not.toBe(BUENO);
    const problemas = rejillasDeFormQueEnsanchan(mal, ["nuevo-presupuesto"]);
    expect(problemas).toHaveLength(1);
    expect(problemas[0]).toContain("form details[open]");
    expect(problemas[0]).toContain("grid-template-columns");
  });

  it("detecta una clase de form (o de su contenedor) con `display: grid` y sin columnas, solo si se dice que lo es", () => {
    const mal = BUENO.replace(".formulario-limite, .nuevo-presupuesto { display: grid; grid-template-columns: minmax(0, 1fr); }", ".formulario-limite, .nuevo-presupuesto { display: grid; }");
    expect(mal).not.toBe(BUENO);
    const problemas = rejillasDeFormQueEnsanchan(mal, ["nuevo-presupuesto"]);
    expect(problemas).toHaveLength(1);
    expect(problemas[0]).toContain(".nuevo-presupuesto");
    // Con las dos clases, las dos salen; sin decir que son de form, ninguna.
    expect(rejillasDeFormQueEnsanchan(mal, ["nuevo-presupuesto", "formulario-limite"])).toHaveLength(2);
    expect(rejillasDeFormQueEnsanchan(mal)).toEqual([]);
  });

  it("las columnas pueden ir en otra regla del mismo selector, pero no en la de otro selector", () => {
    const aparte = `${ORDEN}\n@layer base { form details[open] { display: grid; } }\n@layer pantallas { form details[open] { grid-template-columns: minmax(0, 1fr); } }`;
    expect(rejillasDeFormQueEnsanchan(aparte)).toEqual([]);
    const otro = `${ORDEN}\n@layer base { form details[open] { display: grid; } form details { grid-template-columns: minmax(0, 1fr); } }`;
    expect(rejillasDeFormQueEnsanchan(otro)).toHaveLength(1);
  });

  it("las columnas que ensanchan (1fr) en esa rejilla siguen saliendo, además", () => {
    const mal = BUENO.replace(".nuevo-presupuesto { display: grid; grid-template-columns: minmax(0, 1fr); }", ".nuevo-presupuesto { display: grid; grid-template-columns: 1fr; }");
    expect(rejillasDeFormQueEnsanchan(mal, ["nuevo-presupuesto"])).toHaveLength(1);
  });
});

describe("plantillaDeColumnasEn (con CSS de ejemplo)", () => {
  const EJEMPLO = `${ORDEN}
    @layer base { form { display: grid; grid-template-columns: minmax(0,1fr); } }
    @layer componentes { form { grid-template-columns: 1fr; } }`;

  it("lee la última plantilla de la capa y el selector exactos", () => {
    expect(plantillaDeColumnasEn(EJEMPLO, "base", "form")).toBe("minmax(0,1fr)");
    expect(plantillaDeColumnasEn(EJEMPLO, "componentes", "form")).toBe("1fr");
    expect(plantillaDeColumnasEn(EJEMPLO, "pantallas", "form")).toBeNull();
    expect(plantillaDeColumnasEn(EJEMPLO, "base", ".tarjeta")).toBeNull();
  });
});

describe("estilos.css: la rejilla de form no ensancha la página (el importe de 52 px, bloqueante)", () => {
  it("el `form` de base declara grid-template-columns: minmax(0, 1fr)", () => {
    expect(
      sinEspaciosTrasComa(plantillaDeColumnasEn(css, "base", "form")),
      "`form { display: grid }` sin columnas explícitas tiene una columna `auto`: el `.importe-grande` (3,25rem) no encoge",
    ).toBe("minmax(0, 1fr)");
  });

  // Clases con rejilla que van en un <form> o lo envuelven (mirado en el JSX):
  //  - `.filtros`: es el <form> de los filtros de la lista (ListaDelMes).
  //  - `.nuevo-presupuesto`: es un <div> que envuelve al <select> de categoría y a un <form>
  //    (`PantallaPresupuestos.tsx`); comparte regla con `.formulario-limite` y tiene el mismo riesgo.
  //  - `.formulario-limite` es un <form> de verdad y hereda las columnas del `form` de base: no se lista.
  //  - `form details[open]` (el «Más» del formulario rápido) cuelga de un <form> por su selector.
  const CLASES_DE_FORM = ["filtros", "nuevo-presupuesto"];

  it("ninguna rejilla de form (ni .filtros, que es un <form>) usa 1fr o auto a secas", () => {
    expect(rejillasDeFormQueEnsanchan(css, ["filtros"]).filter((p) => p.includes("grid-template-columns:"))).toEqual([]);
  });

  it("`form details[open]` declara grid-template-columns: minmax(0, 1fr) (no la columna auto implícita)", () => {
    expect(
      sinEspaciosTrasComa(plantillaDeColumnasEn(css, "base", "form details[open]")),
      "`form details[open] { display: grid }` sin columnas tiene una columna `auto` que no encoge",
    ).toBe("minmax(0, 1fr)");
  });

  it("`.nuevo-presupuesto` declara grid-template-columns: minmax(0, 1fr) (no la columna auto implícita)", () => {
    expect(
      sinEspaciosTrasComa(plantillaDeColumnasEn(css, "pantallas", ".nuevo-presupuesto")),
      "`.nuevo-presupuesto { display: grid }` sin columnas tiene una columna `auto` que no encoge",
    ).toBe("minmax(0, 1fr)");
  });

  it("ninguna rejilla de form, ni implícita (display: grid sin columnas), en `form details[open]` ni `.nuevo-presupuesto`", () => {
    expect(rejillasDeFormQueEnsanchan(css, CLASES_DE_FORM)).toEqual([]);
  });

  it("el verificador salta con un `form { grid-template-columns: 1fr }` o un `.filtros` con 1fr (mutación)", () => {
    const antes = rejillasDeFormQueEnsanchan(css, CLASES_DE_FORM).length;
    const unaFr = `${css}\n@layer pantallas { form { grid-template-columns: 1fr; } }`;
    expect(rejillasDeFormQueEnsanchan(unaFr, CLASES_DE_FORM)).toHaveLength(antes + 1);
    const filtros = `${css}\n@layer ajustes { @media (min-width: 36rem) { .filtros { grid-template-columns: auto 1fr auto; } } }`;
    expect(rejillasDeFormQueEnsanchan(filtros, CLASES_DE_FORM)).toHaveLength(antes + 1);
  });

  it("el verificador salta con una rejilla nueva de form sin columnas (mutación)", () => {
    const antes = rejillasDeFormQueEnsanchan(css, CLASES_DE_FORM).length;
    const implicita = `${css}\n@layer pantallas { form fieldset.grupo { display: grid; } }`;
    expect(rejillasDeFormQueEnsanchan(implicita, CLASES_DE_FORM)).toHaveLength(antes + 1);
  });
});

// --- 2. hoja "Más": columnas y palabras ------------------------------------------------------------------

describe("baldosasDeLaHojaCortanPalabras (con CSS de ejemplo)", () => {
  const regla = (cuerpo: string) => `${ORDEN}\n@layer componentes { ${cuerpo} }`;

  it("acepta overflow-wrap: anywhere o break-word (y su alias word-wrap) en .hoja-mas button o su li", () => {
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas button { overflow-wrap: anywhere; }"))).toBe(true);
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas button { overflow-wrap: break-word; }"))).toBe(true);
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas button { word-wrap: break-word; }"))).toBe(true);
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas li { overflow-wrap: anywhere; }"))).toBe(true);
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas ul button, .otra { overflow-wrap: anywhere; }"))).toBe(true);
  });

  it("no acepta normal, otro selector, otra propiedad ni la regla de otro componente", () => {
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas button { overflow-wrap: normal; }"))).toBe(false);
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas button { word-break: normal; }"))).toBe(false);
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas h2 { overflow-wrap: anywhere; }"))).toBe(false);
    expect(baldosasDeLaHojaCortanPalabras(regla(".movimientos button { overflow-wrap: anywhere; }"))).toBe(false);
    expect(baldosasDeLaHojaCortanPalabras(regla(".hoja-mas-cuerpo button { overflow-wrap: anywhere; }"))).toBe(false);
    expect(baldosasDeLaHojaCortanPalabras(regla("button { overflow-wrap: anywhere; }"))).toBe(false);
  });
});

describe("plantillasDeLaHoja (con CSS de ejemplo)", () => {
  it("devuelve las columnas de `.hoja-mas ul` (también tras un cambio de capa), no las de otras rejillas", () => {
    const ejemplo = `${ORDEN}
      @layer componentes { .hoja-mas ul { display: grid; grid-template-columns: repeat(3, 1fr); } .cifras { grid-template-columns: 1fr 1fr; } }
      @layer ajustes { .hoja-mas ul { grid-template-columns: repeat(3, minmax(0, 1fr)); } }`;
    expect(plantillasDeLaHoja(ejemplo)).toEqual(["repeat(3, 1fr)", "repeat(3, minmax(0, 1fr))"]);
    expect(plantillasDeLaHoja(`${ORDEN}\n@layer componentes { .hoja-mas { grid-template-columns: 1fr; } }`)).toEqual([]);
  });
});

describe("estilos.css: la hoja «Más» no ensancha ni desborda en el móvil", () => {
  it("`.hoja-mas ul` es una rejilla de 3 columnas con minmax(0, ...) o minmax(min(..., 100%), ...)", () => {
    const plantillas = plantillasDeLaHoja(css);
    const ultima = plantillas[plantillas.length - 1];
    expect(ultima, "`.hoja-mas ul` debe declarar grid-template-columns").toBeDefined();
    expect(pistasDeColumnas(ultima ?? "")).toHaveLength(3);
    expect(pistasSinMinimoFlexible(ultima ?? ""), `columnas: ${ultima ?? ""}`).toEqual([]);
  });

  it("las baldosas pueden cortar palabras (overflow-wrap: anywhere o break-word)", () => {
    expect(baldosasDeLaHojaCortanPalabras(css)).toBe(true);
  });

  it("el verificador salta si una capa posterior vuelve a repeat(3, 1fr) (mutación)", () => {
    const mal = `${css}\n@layer ajustes { .hoja-mas ul { grid-template-columns: repeat(3, 1fr); } }`;
    expect(pistasSinMinimoFlexible(plantillasDeLaHoja(mal).at(-1) ?? "")).toHaveLength(3);
  });

  it("el verificador salta si todos los overflow-wrap pasan a normal (mutación; vale también antes de la corrección)", () => {
    const sin = css.replace(/overflow-wrap:\s*(anywhere|break-word);/g, "overflow-wrap: normal;");
    expect(baldosasDeLaHojaCortanPalabras(sin)).toBe(false);
    const peor = `${css}\n@layer ajustes { .hoja-mas button { overflow-wrap: normal; } }`;
    // Una regla `normal` no es una regla que corte: no debe contar aunque exista.
    expect(baldosasDeLaHojaCortanPalabras(peor)).toBe(baldosasDeLaHojaCortanPalabras(css));
  });
});

// --- 4. relleno de la hoja -------------------------------------------------------------------------------

describe("problemasDelRellenoDeLaHoja (con CSS de ejemplo)", () => {
  const BUENO = `${ORDEN}
    @layer base { dialog { padding: var(--e5); } }
    @layer componentes {
      .hoja-mas { margin-inline: auto; padding: 0; }
      .hoja-mas-cuerpo { padding: var(--e4); }
      .hoja-mas ul { padding: 0; }
    }`;

  it("da por buena la hoja sin relleno y el cuerpo con relleno (0, 0px y 0rem valen como cero)", () => {
    expect(problemasDelRellenoDeLaHoja(BUENO, "hoja-mas-cuerpo")).toEqual([]);
    expect(problemasDelRellenoDeLaHoja(BUENO.replace(".hoja-mas { margin-inline: auto; padding: 0;", ".hoja-mas { padding: 0px;"), "hoja-mas-cuerpo")).toEqual([]);
    expect(problemasDelRellenoDeLaHoja(BUENO.replace("margin-inline: auto; padding: 0;", "padding: 0rem;"), "hoja-mas-cuerpo")).toEqual([]);
  });

  it("detecta el relleno en el <dialog>, su ausencia (heredaría el de `dialog`) y un cuerpo sin relleno", () => {
    const conRelleno = BUENO.replace("padding: 0; }", "padding: var(--e4); }");
    expect(problemasDelRellenoDeLaHoja(conRelleno, "hoja-mas-cuerpo")).toEqual(["`.hoja-mas` lleva relleno (var(--e4)): debe ser 0"]);
    const sinDeclarar = BUENO.replace("margin-inline: auto; padding: 0;", "margin-inline: auto;");
    expect(problemasDelRellenoDeLaHoja(sinDeclarar, "hoja-mas-cuerpo")).toHaveLength(1);
    expect(problemasDelRellenoDeLaHoja(sinDeclarar, "hoja-mas-cuerpo")[0]).toContain("no declara `padding`");
    const cuerpoVacio = BUENO.replace(".hoja-mas-cuerpo { padding: var(--e4); }", ".hoja-mas-cuerpo { padding: 0; }");
    expect(problemasDelRellenoDeLaHoja(cuerpoVacio, "hoja-mas-cuerpo")).toHaveLength(1);
    const sinCuerpo = BUENO.replace(".hoja-mas-cuerpo { padding: var(--e4); }", "");
    expect(problemasDelRellenoDeLaHoja(sinCuerpo, "hoja-mas-cuerpo")).toEqual(["`.hoja-mas-cuerpo` no declara `padding`"]);
  });

  it("no confunde `.hoja-mas ul { padding: 0 }` ni `.hoja-mas-cuerpo` con `.hoja-mas`", () => {
    const solo = `${ORDEN}\n@layer componentes { .hoja-mas ul { padding: 0; } .hoja-mas-cuerpo { padding: 1rem; } }`;
    expect(problemasDelRellenoDeLaHoja(solo, "hoja-mas-cuerpo")).toHaveLength(1);
    expect(problemasDelRellenoDeLaHoja(solo, "hoja-mas-cuerpo")[0]).toContain("`.hoja-mas` no declara");
  });
});

describe("estilos.css: el relleno de la hoja va en `.hoja-mas-cuerpo`, no en el <dialog>", () => {
  it(".hoja-mas lleva padding: 0 y .hoja-mas-cuerpo lleva el relleno", () => {
    expect(problemasDelRellenoDeLaHoja(css, "hoja-mas-cuerpo")).toEqual([]);
  });

  it("el verificador salta si se vuelve a poner relleno en .hoja-mas (mutación)", () => {
    const mal = `${css}\n@layer ajustes { .hoja-mas { padding: 1rem; } }`;
    expect(problemasDelRellenoDeLaHoja(mal, "hoja-mas-cuerpo")).toContain("`.hoja-mas` lleva relleno (1rem): debe ser 0");
  });
});

// --- 5. alto contraste: foco frente a elegido -----------------------------------------------------------------

describe("problemasDeFocoFrenteAElegido (con CSS de ejemplo)", () => {
  const FOCOS = [".chips label:has(input:focus-visible)", ".barra button:focus-visible"];
  const ELEGIDOS = [".chips label:has(input:checked)", '.barra button[aria-current="page"]'];
  // Lo elegido va por BORDE Highlight (propiedad que el `outline` del foco no pisa); el foco, por `outline` CanvasText.
  const elegido = `.chips label:has(input:checked), .barra button[aria-current="page"] { border: 3px solid Highlight; }`;
  const foco = `.chips label:has(input:focus-visible), .barra button:focus-visible { outline: 3px solid CanvasText; outline-offset: 2px; }`;
  const hoja = (dentro: string, capa = "ajustes", media = "(forced-colors: active)") =>
    `${ORDEN}\n@layer ${capa} { @media ${media} { ${dentro} } }`;
  const BUENO = hoja(`${elegido}\n${foco}`);
  const conElegido = (reglaDeElegido: string) => hoja(`${reglaDeElegido}\n${foco}`);

  it("da por bueno lo elegido con borde Highlight y el foco con outline CanvasText, en cualquier orden", () => {
    expect(problemasDeFocoFrenteAElegido(BUENO, FOCOS, ELEGIDOS)).toEqual([]);
    expect(problemasDeFocoFrenteAElegido(hoja(`${foco}\n${elegido}`), FOCOS, ELEGIDOS)).toEqual([]);
  });

  it("acepta el borde en propiedades sueltas (border-width, border-style y border-color), todas declaradas en forced-colors", () => {
    const suelto = conElegido(
      `.chips label:has(input:checked), .barra button[aria-current="page"] { border-width: 2px; border-style: solid; border-color: Highlight; }`,
    );
    expect(problemasDeFocoFrenteAElegido(suelto, FOCOS, ELEGIDOS)).toEqual([]);
    const reiniciado = conElegido(elegido.replace("{", "{ border: 0;"));
    expect(problemasDeFocoFrenteAElegido(reiniciado, FOCOS, ELEGIDOS)).toEqual([]);
  });

  it("detecta lo elegido sin borde en forced-colors (nada, o fuera de la capa ajustes o de forced-colors)", () => {
    const sinBorde = problemasDeFocoFrenteAElegido(hoja(foco), FOCOS, ELEGIDOS);
    expect(sinBorde.filter((p) => p.includes("(elegido): falta `border: 3px solid Highlight`"))).toHaveLength(2);
    expect(problemasDeFocoFrenteAElegido(hoja(`${elegido}\n${foco}`, "ajustes", "(min-width: 1px)"), FOCOS, ELEGIDOS).length).toBeGreaterThan(0);
    expect(problemasDeFocoFrenteAElegido(hoja(`${elegido}\n${foco}`, "componentes"), FOCOS, ELEGIDOS).length).toBeGreaterThan(0);
  });

  it("detecta un borde de otro color, demasiado fino o sin estilo visible", () => {
    const color = problemasDeFocoFrenteAElegido(conElegido(elegido.replace("Highlight", "CanvasText")), FOCOS, ELEGIDOS);
    expect(color.filter((p) => p.includes("el borde debe ser Highlight"))).toHaveLength(2);
    const fino = problemasDeFocoFrenteAElegido(conElegido(elegido.replace("3px", "1px")), FOCOS, ELEGIDOS);
    expect(fino.filter((p) => p.includes("borde demasiado fino (1px)"))).toHaveLength(2);
    const ninguno = problemasDeFocoFrenteAElegido(conElegido(elegido.replace("solid", "none")), FOCOS, ELEGIDOS);
    expect(ninguno.filter((p) => p.includes("el borde no se ve (estilo none)"))).toHaveLength(2);
  });

  it("un `border-color: Highlight` a secas no basta: el grosor y el estilo han de declararse (`border: 0` de otra capa)", () => {
    const base = `${ORDEN}\n@layer componentes { .chips label, .barra button { border: 0; } }`;
    const soloColor = `${base}\n@layer ajustes { @media (forced-colors: active) {
      .chips label:has(input:checked), .barra button[aria-current="page"] { border-color: Highlight; }
      ${foco} } }`;
    const problemas = problemasDeFocoFrenteAElegido(soloColor, FOCOS, ELEGIDOS);
    expect(problemas.filter((p) => p.includes("no declara grosor"))).toHaveLength(2);
    expect(problemas.filter((p) => p.includes("no declara estilo"))).toHaveLength(2);
    const sinEstilo = `${base}\n@layer ajustes { @media (forced-colors: active) {
      .chips label:has(input:checked), .barra button[aria-current="page"] { border-width: 3px; border-color: Highlight; }
      ${foco} } }`;
    expect(problemasDeFocoFrenteAElegido(sinEstilo, FOCOS, ELEGIDOS).filter((p) => p.includes("no declara estilo"))).toHaveLength(2);
    // `border: Highlight` reinicia el estilo a none: tampoco se ve.
    const atajoSinEstilo = conElegido(elegido.replace("3px solid Highlight", "Highlight"));
    expect(problemasDeFocoFrenteAElegido(atajoSinEstilo, FOCOS, ELEGIDOS).filter((p) => p.includes("estilo none"))).toHaveLength(2);
  });

  it("detecta que lo elegido declare outline: el foco, que también es outline, lo pisaría", () => {
    for (const mala of ["outline: 3px solid Highlight;", "outline-color: Highlight;", "outline-width: 3px;", "outline-style: solid;"]) {
      const conContorno = conElegido(elegido.replace("{", `{ ${mala}`));
      const problemas = problemasDeFocoFrenteAElegido(conContorno, FOCOS, ELEGIDOS).filter((p) => p.includes("declara `outline`"));
      expect(problemas, mala).toHaveLength(2);
    }
  });

  it("detecta un foco ausente, fuera de forced-colors o fuera de la capa ajustes", () => {
    const sinFoco = problemasDeFocoFrenteAElegido(hoja(elegido), FOCOS, ELEGIDOS);
    expect(sinFoco.filter((p) => p.includes("falta `outline: 3px solid CanvasText`"))).toHaveLength(2);
    expect(problemasDeFocoFrenteAElegido(hoja(`${elegido}\n${foco}`, "ajustes", "(min-width: 1px)"), FOCOS, ELEGIDOS).length).toBeGreaterThan(0);
    expect(problemasDeFocoFrenteAElegido(hoja(`${elegido}\n${foco}`, "componentes"), FOCOS, ELEGIDOS).length).toBeGreaterThan(0);
  });

  it("detecta un foco de otro color, o demasiado fino", () => {
    const color = problemasDeFocoFrenteAElegido(hoja(`${elegido}\n${foco.replaceAll("CanvasText", "Highlight")}`), FOCOS, ELEGIDOS);
    expect(color.filter((p) => p.includes("debe ser `Npx solid CanvasText`"))).toHaveLength(2);
    const fino = problemasDeFocoFrenteAElegido(hoja(`${elegido}\n${foco.replaceAll("3px", "1px")}`), FOCOS, ELEGIDOS);
    expect(fino.filter((p) => p.includes("demasiado fino"))).toHaveLength(2);
  });
});

describe("estilos.css: en alto contraste el foco se distingue de lo elegido (revisor, mejora 5)", () => {
  const FOCOS = [".chips label:has(input:focus-visible)", ".interruptor label:has(input:focus-visible)", ".barra button:focus-visible"];
  const ELEGIDOS = [
    ".chips label:has(input:checked)",
    ".interruptor label:has(input:checked)",
    '.barra button[aria-current="page"]',
    ".barra button.activo",
    '.hoja-mas button[aria-current="page"]',
  ];

  const enForcedColors = (reglas: string) => `${css}\n@layer ajustes { @media (forced-colors: active) { ${reglas} } }`;

  it.each(ELEGIDOS)("lo elegido (%s) lleva un borde Highlight de 2px o más, con grosor y estilo, y ningún outline", (elegido) => {
    // Un borde, no un `outline`: el foco declara `outline` y, en la baldosa actual de la hoja (que
    // recibe el foco al abrirse), lo pisaría. Se declara grosor y estilo porque `.barra button` y
    // `.hoja-mas button` llevan `border: 0` y un `border-color` a secas no pintaría nada.
    expect(problemasDeFocoFrenteAElegido(css, [], [elegido])).toEqual([]);
  });

  it("los tres focos llevan outline CanvasText de 2px o más", () => {
    expect(problemasDeFocoFrenteAElegido(css, FOCOS, [])).toEqual([]);
  });

  it("también la baldosa actual de la hoja, que ahora recibe el foco al abrirse, tiene su foco en CanvasText", () => {
    expect(problemasDeFocoFrenteAElegido(css, [".hoja-mas button:focus-visible"], [])).toEqual([]);
  });

  it("los cinco elegidos y los cuatro focos juntos, sin un solo problema", () => {
    expect(problemasDeFocoFrenteAElegido(css, [...FOCOS, ".hoja-mas button:focus-visible"], ELEGIDOS)).toEqual([]);
  });

  it("el verificador salta si lo elegido vuelve a declarar outline Highlight (mutación)", () => {
    const antes = problemasDeFocoFrenteAElegido(css, FOCOS, ELEGIDOS).length;
    const mal = enForcedColors(".chips label:has(input:checked) { outline: 3px solid Highlight; }");
    const despues = problemasDeFocoFrenteAElegido(mal, FOCOS, ELEGIDOS);
    expect(despues.filter((p) => p.startsWith(".chips label:has(input:checked)") && p.includes("declara `outline`"))).toHaveLength(1);
    expect(despues.length).toBeGreaterThan(antes);
  });

  it("el verificador salta si un borde elegido cambia de color, se afina o pierde el estilo (mutación)", () => {
    const antes = problemasDeFocoFrenteAElegido(css, FOCOS, ELEGIDOS).length;
    for (const [mala, texto] of [
      ["border-color: CanvasText;", "el borde debe ser Highlight"],
      ["border-width: 1px;", "borde demasiado fino"],
      ["border-style: none;", "el borde no se ve"],
    ] as const) {
      const despues = problemasDeFocoFrenteAElegido(enForcedColors(`.barra button.activo { ${mala} }`), FOCOS, ELEGIDOS);
      expect(despues.filter((p) => p.startsWith(".barra button.activo") && p.includes(texto)), mala).toHaveLength(1);
      expect(despues.length, mala).toBeGreaterThan(antes);
    }
  });

  it("el verificador salta si el foco deja de ser CanvasText (mutación)", () => {
    const antes = problemasDeFocoFrenteAElegido(css, FOCOS, ELEGIDOS).length;
    const mal = enForcedColors(".barra button:focus-visible { outline: 3px solid Highlight; }");
    expect(problemasDeFocoFrenteAElegido(mal, FOCOS, ELEGIDOS).length).toBeGreaterThan(antes);
  });
});

// --- 6. el tamaño de "Sin ingresos este mes" --------------------------------------------------------------------

describe("tamanoDeLetraQueGana (con CSS de ejemplo)", () => {
  const BUENO = `${ORDEN}
    @layer tokens { :root { --t-xl: 1.6rem; } }
    @layer pantallas {
      .cifra-valor { font-size: 3rem; }
      .cifra-valor-menor { font-size: var(--t-xl); }
    }`;

  it("gana la última del archivo en la misma capa, y la de la capa posterior sobre la anterior", () => {
    expect(tamanoDeLetraQueGana(BUENO, ["cifra-valor", "cifra-valor-menor"])).toBe("var(--t-xl)");
    expect(tamanoDeLetraQueGana(BUENO, ["cifra-valor"])).toBe("3rem");
    const alReves = `${ORDEN}\n@layer pantallas { .cifra-valor-menor { font-size: 1.6rem; } .cifra-valor { font-size: 3rem; } }`;
    expect(tamanoDeLetraQueGana(alReves, ["cifra-valor", "cifra-valor-menor"])).toBe("3rem");
    const capa = `${ORDEN}\n@layer ajustes { .cifra-valor-menor { font-size: 1.6rem; } }\n@layer pantallas { .cifra-valor { font-size: 3rem; } }`;
    expect(tamanoDeLetraQueGana(capa, ["cifra-valor", "cifra-valor-menor"])).toBe("1.6rem");
    expect(tamanoDeLetraQueGana(BUENO, ["otra"])).toBeNull();
  });
});

describe("estilos.css: `.cifra-valor-menor` es más pequeña que la cifra (frase, no número)", () => {
  const variables = variablesDeRaiz(css);
  const rem = (clases: string[]) => aRem(tamanoDeLetraQueGana(css, clases) ?? "", variables);

  it("`.cifra-valor-menor` declara un font-size", () => {
    expect(tamanoDeLetraQueGana(css, ["cifra-valor-menor"])).not.toBeNull();
  });

  it("un elemento con las dos clases gana el tamaño menor: menos que 3rem y no por debajo de 1rem", () => {
    const grande = rem(["cifra-valor"]);
    const menor = rem(["cifra-valor", "cifra-valor-menor"]);
    expect(grande).toBe(3);
    expect(menor).not.toBeNull();
    expect(menor ?? 99).toBeLessThan(grande ?? 0);
    expect(menor ?? 0).toBeGreaterThanOrEqual(1);
  });
});

// --- 8. menores ----------------------------------------------------------------------------------------------

describe("superficiesSinBordeEnAltoContraste solo mira los bordes de verdad transparentes", () => {
  const EJEMPLO = `${ORDEN}
    @layer base {
      input, select, textarea { border: 1px solid color-mix(in oklch, var(--texto) 30%, transparent); }
    }
    @layer componentes { .tarjeta { border: 1px solid transparent; } .marca { border: 0.5px solid transparent; } }
    @layer ajustes { @media (forced-colors: active) { .tarjeta, .marca { border-color: CanvasText; } } }`;

  it("un color-mix(..., transparent) no cuenta como superficie, y un borde transparente de verdad, sí", () => {
    expect(superficiesSinBordeEnAltoContraste(EJEMPLO)).toEqual([]);
    expect(superficiesSinBordeEnAltoContraste(EJEMPLO.replace(".tarjeta, .marca {", ".marca {"))).toEqual([".tarjeta"]);
    expect(superficiesSinBordeEnAltoContraste(EJEMPLO.replace(".tarjeta, .marca {", ".tarjeta {"))).toEqual([".marca"]);
  });
});
