// E4 (mejora 03, plan 8.2 E y sección 5.2): `vite.config.ts` registra el plugin `finanzas-entorno`,
// y con él puesto el build marca `index.html` y nada más.
//
// Este archivo es ROJO hasta que el hilo principal registre el plugin en `vite.config.ts`: el
// implementador no puede tocar esa configuración, así que sus tests no deben depender de él (por
// eso está aparte de `entorno.test.ts`, que el implementador sí pone en verde).
//
// Es lo más fiel posible: no llama al plugin a mano, construye con Vite y la configuración REAL
// (`build()` con sus plugins y su `index.html`), en memoria (`write: false`), y mira el HTML y los
// assets que salen:
//   - con VITE_ENTORNO=staging, `<html>` lleva data-entorno="staging";
//   - sin la variable, vacía o "produccion", el HTML sale sin ese atributo y es, byte a byte, el de
//     staging sin el atributo;
//   - los archivos con hash (JS y CSS) son idénticos con y sin la variable: mismos nombres y mismo
//     contenido (si el valor se colara en el JavaScript, producción dejaría de ser lo probado en
//     staging);
//   - un valor raro ("Staging") hace fallar el build con un mensaje que nombra la variable.
//
// Autoprueba: las mismas comprobaciones se pasan también con un plugin de referencia escrito aquí
// (se suma a la configuración real) y dan verde. Así se sabe que las comprobaciones se pueden
// cumplir y que lo que falla con la configuración real es el plugin que falta, no el test.
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { build, type Plugin, type PluginOption } from "vite";

import config from "../vite.config";

const VARIABLE = "VITE_ENTORNO";
const ATRIBUTO = ' data-entorno="staging"';

async function aplanar(opcion: PluginOption): Promise<Plugin[]> {
  const resuelta = await opcion;
  if (resuelta === null || resuelta === undefined || resuelta === false) return [];
  if (Array.isArray(resuelta)) return (await Promise.all(resuelta.map(aplanar))).flat();
  return [resuelta as Plugin];
}

async function pluginsDeLaConfiguracion(): Promise<Plugin[]> {
  return aplanar(config.plugins ?? []);
}

/** Lo que este test lee de cada archivo del build (un chunk de JS o un asset como el CSS o el HTML). */
interface Pieza {
  type: "chunk" | "asset";
  fileName: string;
  code?: string;
  source?: string | Uint8Array;
}
interface Resultado {
  html: string;
  /** Nombre del archivo -> contenido, solo de lo que no es index.html (assets con hash, CSS, etc.). */
  assets: Map<string, string>;
}

function resultadoDe(salida: { output: readonly Pieza[] }): Resultado {
  const assets = new Map<string, string>();
  let html: string | undefined;
  for (const pieza of salida.output) {
    const contenido = pieza.type === "chunk" ? (pieza.code ?? "") : String(pieza.source ?? "");
    if (pieza.fileName === "index.html") html = contenido;
    else assets.set(pieza.fileName, contenido);
  }
  if (html === undefined) throw new Error("El build no ha producido index.html.");
  return { html, assets };
}

function conArchivos(valor: unknown): valor is { output: readonly Pieza[] } {
  return typeof valor === "object" && valor !== null && "output" in valor && Array.isArray(valor.output);
}

/** Un plugin con el comportamiento del plan (5.2.1), solo para la autoprueba de las comprobaciones. */
function pluginDeReferencia(valor: string | undefined): Plugin {
  return {
    name: "referencia-entorno",
    transformIndexHtml(html) {
      if (valor === undefined || valor === "" || valor === "produccion") return html;
      if (valor !== "staging") throw new Error(`${VARIABLE} no es válida: ${JSON.stringify(valor)}`);
      return html.replace('<html lang="es">', `<html lang="es"${ATRIBUTO}>`);
    },
  };
}

/**
 * Construye la web real con `VITE_ENTORNO` fijada (o sin definir), sin escribir nada en disco.
 * Con `conReferencia`, suma además el plugin de referencia a los de la configuración.
 */
async function construir(valor: string | undefined, conReferencia: boolean): Promise<Resultado> {
  vi.stubEnv(VARIABLE, valor);
  try {
    // Sin `root`: el de siempre, la carpeta frontend/ (desde ahí se lanza Vitest), con su
    // vite.config.ts y su index.html.
    const salida: unknown = await build({
      mode: "production",
      logLevel: "silent",
      plugins: conReferencia ? [pluginDeReferencia(valor)] : [],
      build: { write: false, reportCompressedSize: false },
    });
    const unica = Array.isArray(salida) ? (salida as unknown[])[0] : salida;
    if (!conArchivos(unica)) throw new Error("El build no ha devuelto archivos.");
    return resultadoDe(unica);
  } finally {
    vi.unstubAllEnvs();
  }
}

/** El mensaje con el que falla el build, o null si no falla (para no volcar el JS en el informe). */
async function mensajeDeError(valor: string, conReferencia: boolean): Promise<string | null> {
  return construir(valor, conReferencia).then(
    () => null,
    (error: unknown) => (error instanceof Error ? error.message : String(error)),
  );
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("vite.config.ts registra el plugin finanzas-entorno (E4)", () => {
  it("hay exactamente un plugin llamado finanzas-entorno", async () => {
    const nombres = (await pluginsDeLaConfiguracion()).map((plugin) => plugin.name);
    expect(nombres.filter((nombre) => nombre === "finanzas-entorno")).toEqual(["finanzas-entorno"]);
  });

  it("transforma el HTML (tiene transformIndexHtml)", async () => {
    const plugin = (await pluginsDeLaConfiguracion()).find((p) => p.name === "finanzas-entorno");
    expect(plugin, "plugin finanzas-entorno").toBeDefined();
    expect(plugin?.transformIndexHtml).toBeDefined();
  });
});

describe.each([
  { titulo: "la configuración real de vite.config.ts", conReferencia: false },
  { titulo: "autoprueba: la configuración y un plugin de referencia", conReferencia: true },
])("el build con $titulo (E4)", ({ conReferencia }) => {
  let sinVariable: Resultado;
  let staging: Resultado;
  let produccion: Resultado;
  let vacia: Resultado;

  // Cuatro builds de la web: se hacen una vez y los tests solo comparan.
  beforeAll(async () => {
    sinVariable = await construir(undefined, conReferencia);
    staging = await construir("staging", conReferencia);
    produccion = await construir("produccion", conReferencia);
    vacia = await construir("", conReferencia);
  }, 240_000);

  it('con VITE_ENTORNO=staging, <html> lleva data-entorno="staging", una sola vez', () => {
    expect(staging.html).toMatch(/<html\b[^>]*\bdata-entorno="staging"[^>]*>/);
    expect(staging.html.split('data-entorno="staging"')).toHaveLength(2);
  });

  it.each([
    ["sin la variable", () => sinVariable],
    ['VITE_ENTORNO="produccion"', () => produccion],
    ["VITE_ENTORNO vacía", () => vacia],
  ])("%s, index.html no lleva data-entorno", (_descripcion, resultado) => {
    expect(resultado().html).not.toContain("data-entorno");
  });

  it("producción es el HTML de staging sin el atributo: no cambia ni un byte más", () => {
    expect(staging.html.replace(ATRIBUTO, "")).toBe(sinVariable.html);
    expect(produccion.html).toBe(sinVariable.html);
    expect(vacia.html).toBe(sinVariable.html);
  });

  it("el index.html sigue apuntando al JavaScript y al CSS con hash", () => {
    expect(sinVariable.html).toMatch(/<script type="module"[^>]*src="\/assets\/[^"]+\.js"/);
    expect(sinVariable.html).toMatch(/<link rel="stylesheet"[^>]*href="\/assets\/[^"]+\.css"/);
  });

  it("los assets con hash son idénticos en staging y en producción: mismos nombres y mismo contenido", () => {
    const nombres = [...sinVariable.assets.keys()].sort();
    expect(nombres.some((nombre) => nombre.endsWith(".js"))).toBe(true);
    expect(nombres.some((nombre) => nombre.endsWith(".css"))).toBe(true);
    expect([...staging.assets.keys()].sort()).toEqual(nombres);
    for (const nombre of nombres) {
      expect(staging.assets.get(nombre) === sinVariable.assets.get(nombre), nombre).toBe(true);
    }
  });
});

describe.each([
  { titulo: "la configuración real de vite.config.ts", conReferencia: false },
  { titulo: "autoprueba: la configuración y un plugin de referencia", conReferencia: true },
])("un valor raro de VITE_ENTORNO hace fallar el build con $titulo (E4)", ({ conReferencia }) => {
  it.each(["Staging", "dev", "staging "])(
    "%j: el build falla y el mensaje nombra la variable",
    async (valor) => {
      const mensaje = await mensajeDeError(valor, conReferencia);
      expect(mensaje, "el build debía fallar").not.toBeNull();
      expect(mensaje).toMatch(/VITE_ENTORNO/);
    },
    240_000,
  );
});
