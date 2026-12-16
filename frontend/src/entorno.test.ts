// El distintivo de staging (mejora 03, plan sección 5 y test E1 y E3; ADR 0033, enmienda).
//
// Módulo que fijan estos tests: `frontend/src/entorno.ts`, puro y sin tocar el DOM al importarse
// (el plugin de Vite de `vite.config.ts` lo importa desde Node):
//
//   export type Entorno = "produccion" | "staging";
//   entornoDesdeVariable(valor: string | undefined): Entorno    // el valor de VITE_ENTORNO del build
//   marcarEntornoEnHtml(html: string, entorno: Entorno): string // añade data-entorno="staging" a <html>
//   entornoDelDocumento(raiz: HTMLElement): Entorno             // lee data-entorno de <html> al arrancar
//   tituloDe(entorno: Entorno): string                          // título de la pestaña
//
// El plan (sección 7) lo situaba en `src/entorno/entorno.ts`; el encargo de la tanda lo fija en
// `src/entorno.ts`, y los tests siguen el encargo.
//
// El módulo aún no existe: se carga con `import.meta.glob` para que, hasta entonces, cada test
// falle con un mensaje claro y no con un import roto (que rompería `tsc`).
import { describe, expect, it } from "vitest";

type Entorno = "produccion" | "staging";

interface ModuloEntorno {
  entornoDesdeVariable?: (valor: string | undefined) => Entorno;
  marcarEntornoEnHtml?: (html: string, entorno: Entorno) => string;
  entornoDelDocumento?: (raiz: HTMLElement) => Entorno;
  tituloDe?: (entorno: Entorno) => string;
}

const modulos = import.meta.glob<ModuloEntorno>("./entorno.ts", { eager: true });

function funcion<K extends keyof ModuloEntorno>(nombre: K): NonNullable<ModuloEntorno[K]> {
  const modulo = modulos["./entorno.ts"];
  const encontrada = modulo?.[nombre];
  if (encontrada === undefined) {
    throw new Error(
      `Falta frontend/src/entorno.ts con \`export function ${nombre}\` (plan 03, sección 5.2 y test E1).`,
    );
  }
  return encontrada;
}

const HTML = `<!doctype html>
<html lang="es">
  <head>
    <meta charset="UTF-8" />
    <title>finanzas-app</title>
  </head>
  <body>
    <div id="raiz"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
`;
const ATRIBUTO = ' data-entorno="staging"';
const HTML_MARCADO = HTML.replace('<html lang="es">', `<html lang="es"${ATRIBUTO}>`);

describe("entornoDesdeVariable (E1)", () => {
  it.each([
    ["sin definir", undefined],
    ["vacía", ""],
    ["produccion", "produccion"],
  ])("%s es producción", (_descripcion, valor) => {
    expect(funcion("entornoDesdeVariable")(valor)).toBe("produccion");
  });

  it("staging es staging", () => {
    expect(funcion("entornoDesdeVariable")("staging")).toBe("staging");
  });

  it.each(["Staging", " staging", "staging ", "dev", "STAGING", "Produccion", "produccion ", "producción", "staging\n", "true"])(
    "cualquier otro valor (%j) lanza un error que nombra la variable",
    (valor) => {
      const leer = funcion("entornoDesdeVariable");
      expect(() => leer(valor)).toThrow(/VITE_ENTORNO/);
    },
  );

  it("el error dice qué valores se admiten", () => {
    const leer = funcion("entornoDesdeVariable");
    expect(() => leer("dev")).toThrow(/staging/);
    expect(() => leer("dev")).toThrow(/produccion/);
  });
});

describe("marcarEntornoEnHtml (E1)", () => {
  it("producción devuelve el mismo texto, sin tocar un byte (===)", () => {
    expect(funcion("marcarEntornoEnHtml")(HTML, "produccion")).toBe(HTML);
  });

  it("producción no toca ni un HTML ya marcado como staging (la guarda del script lo atrapa)", () => {
    expect(funcion("marcarEntornoEnHtml")(HTML_MARCADO, "produccion")).toBe(HTML_MARCADO);
  });

  it('staging añade data-entorno="staging" una sola vez, dentro de <html>, y no cambia nada más', () => {
    const marcado = funcion("marcarEntornoEnHtml")(HTML, "staging");

    expect(marcado).not.toBe(HTML);
    expect(marcado.split('data-entorno="staging"')).toHaveLength(2);
    expect(marcado).toMatch(/<html\b[^>]*\bdata-entorno="staging"[^>]*>/);
    expect(marcado).toContain('lang="es"');
    // Quitado el atributo (con su espacio), queda el HTML de origen: ni un byte más cambia.
    expect(marcado.replace(ATRIBUTO, "")).toBe(HTML);
  });

  it("un HTML ya marcado no se duplica: se devuelve igual", () => {
    expect(funcion("marcarEntornoEnHtml")(HTML_MARCADO, "staging")).toBe(HTML_MARCADO);
  });

  it("marcar dos veces da lo mismo que marcar una", () => {
    const marcar = funcion("marcarEntornoEnHtml");
    expect(marcar(marcar(HTML, "staging"), "staging")).toBe(marcar(HTML, "staging"));
  });

  it("un comentario que nombra data-entorno antes de <html> no cuenta como marca", () => {
    const conComentario = `<!-- data-entorno="staging" -->\n${HTML}`;

    const marcado = funcion("marcarEntornoEnHtml")(conComentario, "staging");

    expect(marcado).toMatch(/<html\b[^>]*\bdata-entorno="staging"[^>]*>/);
    expect(marcado.split('data-entorno="staging"')).toHaveLength(3);
  });

  it("<html> con otros atributos, o sin ninguno, se marca igual, una sola vez", () => {
    const marcar = funcion("marcarEntornoEnHtml");
    for (const etiqueta of ['<html lang="es" class="x">', "<html>"]) {
      const marcado = marcar(HTML.replace('<html lang="es">', etiqueta), "staging");
      expect(marcado.split('data-entorno="staging"'), etiqueta).toHaveLength(2);
      expect(marcado, etiqueta).toMatch(/<html\b[^>]*\bdata-entorno="staging"[^>]*>/);
      expect(marcado.replace(ATRIBUTO, ""), etiqueta).toBe(HTML.replace('<html lang="es">', etiqueta));
    }
  });

  it("un HTML sin <html lanza un error al marcar staging", () => {
    // La función se busca fuera del `expect`: si falta el módulo, que falle por eso y no pase
    // porque el mensaje de "falta el módulo" también nombra html.
    const marcar = funcion("marcarEntornoEnHtml");
    expect(() => marcar("<p>hola</p>", "staging")).toThrow(/<html/i);
    expect(() => marcar("", "staging")).toThrow(/<html/i);
  });
});

describe("entornoDelDocumento (E1)", () => {
  function raizCon(valor: string | null): HTMLElement {
    const raiz = document.createElement("html");
    if (valor !== null) raiz.setAttribute("data-entorno", valor);
    return raiz;
  }

  it('"staging" es staging', () => {
    expect(funcion("entornoDelDocumento")(raizCon("staging"))).toBe("staging");
  });

  it.each([
    ["sin atributo", null],
    ["vacío", ""],
    ["STAGING", "STAGING"],
    ["Staging", "Staging"],
    [" staging", " staging"],
    ["staging ", "staging "],
    ["produccion", "produccion"],
    ["otra cosa", "dev"],
  ])("%s es producción (nunca lanza: es lo que hay en el DOM)", (_descripcion, valor) => {
    expect(funcion("entornoDelDocumento")(raizCon(valor))).toBe("produccion");
  });

  it("lee el atributo de la raíz que se le pasa, no de document", () => {
    document.documentElement.removeAttribute("data-entorno");
    expect(funcion("entornoDelDocumento")(raizCon("staging"))).toBe("staging");
    expect(funcion("entornoDelDocumento")(document.documentElement)).toBe("produccion");
  });

  it("con <html data-entorno> real (document.documentElement) también funciona", () => {
    document.documentElement.setAttribute("data-entorno", "staging");
    try {
      expect(funcion("entornoDelDocumento")(document.documentElement)).toBe("staging");
    } finally {
      document.documentElement.removeAttribute("data-entorno");
    }
  });
});

describe("tituloDe (E1)", () => {
  it('staging: "[staging] finanzas-app"', () => {
    expect(funcion("tituloDe")("staging")).toBe("[staging] finanzas-app");
  });

  it('producción: "finanzas-app"', () => {
    expect(funcion("tituloDe")("produccion")).toBe("finanzas-app");
  });
});

// --- E3: la app nunca lee VITE_ENTORNO del bundle ------------------------------------------------
// Si algún archivo de src/ leyera `import.meta.env.VITE_ENTORNO`, Vite incrustaría el valor en el
// JavaScript y el asset de staging sería distinto del de producción (ADR 0033, enmienda). Se mira
// también `import.meta.env` a secas: Vite lo sustituye por un objeto con TODAS las VITE_*.

/** Las formas de leer VITE_ENTORNO (o todo `import.meta.env`) que acabarían dentro del bundle. */
const LECTURAS_PROHIBIDAS: readonly RegExp[] = [
  /import\.meta\.env\s*\??\.\s*VITE_ENTORNO\b/,
  /import\.meta\.env\s*\??\.?\s*\[\s*["'`]VITE_ENTORNO["'`]\s*\]/,
  // `import.meta.env` sin una propiedad detrás: el objeto entero, con todas las VITE_*.
  /import\.meta\.env(?!\s*\??\.\s*\w|\s*\??\.?\s*\[)/,
];

function lecturasDeEntorno(texto: string): string[] {
  return LECTURAS_PROHIBIDAS.filter((regex) => regex.test(texto)).map((regex) => regex.source);
}

describe("ningún archivo de src/ lee VITE_ENTORNO (E3)", () => {
  // Sin los tests: este puede nombrarla para hablar de ella.
  const fuentes = import.meta.glob<string>(["./**/*.{ts,tsx,css}", "!./**/*.test.{ts,tsx}"], {
    query: "?raw",
    import: "default",
    eager: true,
  });

  it("encuentra los archivos de src/ (el glob no está vacío ni lleva tests)", () => {
    const rutas = Object.keys(fuentes);
    expect(rutas).toContain("./main.tsx");
    expect(rutas).toContain("./App.tsx");
    expect(rutas.length).toBeGreaterThan(30);
    expect(rutas.some((ruta) => /\.test\.tsx?$/.test(ruta))).toBe(false);
  });

  it("ninguno contiene import.meta.env.VITE_ENTORNO", () => {
    const con = Object.entries(fuentes)
      .filter(([, texto]) => lecturasDeEntorno(texto).length > 0)
      .map(([ruta]) => ruta);
    expect(con).toEqual([]);
  });

  it("las expresiones detectan todas las formas de leerla y no confunden otras variables", () => {
    expect(lecturasDeEntorno("const e = import.meta.env.VITE_ENTORNO;")).not.toEqual([]);
    expect(lecturasDeEntorno("const e = import.meta.env . VITE_ENTORNO;")).not.toEqual([]);
    expect(lecturasDeEntorno("const e = import.meta.env?.VITE_ENTORNO;")).not.toEqual([]);
    expect(lecturasDeEntorno('const e = import.meta.env["VITE_ENTORNO"];')).not.toEqual([]);
    expect(lecturasDeEntorno("const e = import.meta.env['VITE_ENTORNO'];")).not.toEqual([]);
    expect(lecturasDeEntorno("const { VITE_ENTORNO } = import.meta.env;")).not.toEqual([]);
    expect(lecturasDeEntorno("console.log(import.meta.env);")).not.toEqual([]);

    expect(lecturasDeEntorno("const u = import.meta.env.VITE_API_URL;")).toEqual([]);
    expect(lecturasDeEntorno('const u = import.meta.env["VITE_API_URL"];')).toEqual([]);
    expect(lecturasDeEntorno("const d = import.meta.env.DEV;")).toEqual([]);
    expect(lecturasDeEntorno("// usa VITE_ENTORNO en el build, no aquí")).toEqual([]);
  });
});
