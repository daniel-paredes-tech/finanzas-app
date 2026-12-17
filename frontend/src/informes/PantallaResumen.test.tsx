// La pantalla Resumen contra la API falsa en memoria.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { Proyeccion, ResumenDelMes } from "../api/informes";
import { ApiFalsa, problemaFalso, proyeccionVacia } from "../pruebas/apiFalsa";
import { PantallaResumen } from "./PantallaResumen";

const DICIEMBRE: ResumenDelMes = {
  mes: "2026-12",
  ingresos: 200000,
  gastos: 85000,
  fijos: 80000,
  variables: 5000,
  porCategoria: { NOMINA: 200000, VIVIENDA: 80000, RESTAURANTES: 3000, OCIO: 2000, MASCOTAS: 0 + 1 },
  porMetodoPago: { TRANSFERENCIA: 80000, TARJETA: 5000 },
  tasaAhorroPuntosBasicos: 5750,
  numTransacciones: 5,
  recalculadoEn: "2026-12-07T09:30:00Z",
};

const HOY = "2026-12-10";

function preparar(resumenes: ResumenDelMes[] = [DICIEMBRE], proyeccion?: Proyeccion) {
  const api = new ApiFalsa();
  for (const r of resumenes) api.resumenes.set(r.mes, r);
  if (proyeccion) api.proyecciones.set(proyeccion.hoy, proyeccion);
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(<PantallaResumen cliente={cliente} mesInicial="2026-12" hoy={HOY} />);
  return { api };
}

const texto = (t: string | null) => (t ?? "").replace(/\s/g, " ");

describe("PantallaResumen", () => {
  it("muestra la tasa de ahorro y las cifras del mes", async () => {
    preparar();

    expect(await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" })).toBeInTheDocument();
    expect(texto(document.querySelector(".cifra-valor")?.textContent ?? null)).toBe("57,5 %");
    const lista = document.querySelector<HTMLElement>(".cifras");
    if (lista === null) throw new Error("Faltan las cifras del mes.");
    const cifras = within(lista);
    expect(texto(cifras.getByText("Ingresos").nextElementSibling?.textContent ?? null)).toBe("2000,00 €");
    expect(texto(cifras.getByText("Fijos").nextElementSibling?.textContent ?? null)).toBe("800,00 €");
    expect(screen.getByText(/5 movimientos/)).toBeInTheDocument();
  });

  it("los gastos por categoría van de mayor a menor y sin las de ingreso", async () => {
    preparar();

    const lista = await screen.findByRole("list", { name: "Gastos por categoría" });
    const nombres = within(lista)
      .getAllByRole("listitem")
      .map((li) => li.querySelector(".barras-nombre")?.textContent);
    // Una categoría que la web no conoce se muestra con su código (informes no copia catálogos).
    expect(nombres).toEqual(["Vivienda", "Restaurantes", "Ocio", "MASCOTAS"]);
    const ingresos = screen.getByRole("list", { name: "Ingresos por categoría" });
    expect(within(ingresos).getByText("Nómina")).toBeInTheDocument();
  });

  it("un mes sin datos lo dice, sin tasa", async () => {
    preparar([]);

    expect(await screen.findByText("Aún no hay resumen de este mes.", { exact: false })).toBeInTheDocument();
    // Antes la cifra decía "—"; ahora el anillo dice "Sin ingresos este mes" y no pinta arco.
    // El rótulo "Tasa de ahorro" y esa frase se leen como texto: el svg es decorativo.
    expect(screen.getByText("Sin ingresos este mes")).toBeInTheDocument();
    expect(screen.getByText("Tasa de ahorro", { selector: ".cifra-etiqueta" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /Tasa de ahorro/, hidden: true })).not.toBeInTheDocument();
    expect(document.querySelector(".anillo svg")).toHaveAttribute("aria-hidden", "true");
    expect(document.querySelector(".anillo-arco")).toBeNull();
    expect(screen.getAllByText("Sin gastos este mes.")).toHaveLength(2);
  });

  // --- El anillo de la tasa (mejora 03, plan 4.6) -------------------------------------------

  it("la tasa de ahorro sale en un anillo decorativo (aria-hidden) con el dato en texto, y arco proporcional (atributo)", async () => {
    preparar();

    // El dato se encuentra por su texto, junto al rótulo "Tasa de ahorro". (La evolución de los
    // meses repite "57,5 %" en su gráfico y su tabla: por eso se acota a la cifra del anillo.)
    const cifra = await screen.findByText("57,5 %", { selector: ".cifra-valor" });
    expect(screen.getAllByText("57,5 %", { selector: ".cifra-valor" })).toHaveLength(1);
    const anillo = cifra.closest(".anillo");
    if (anillo === null) throw new Error("La cifra debe ir dentro del anillo (`.anillo`).");
    expect(screen.getByText("Tasa de ahorro", { selector: ".cifra-etiqueta" })).toBeInTheDocument();
    // El svg no es una imagen con nombre (se leería dos veces): está oculto a los lectores.
    const svg = anillo.querySelector("svg");
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).not.toHaveAttribute("role");
    expect(screen.queryByRole("img", { name: /Tasa de ahorro/, hidden: true })).not.toBeInTheDocument();
    const arco = anillo.querySelector(".anillo-arco");
    expect(arco).not.toBeNull();
    expect(arco).toHaveAttribute("stroke-dasharray", "57.5 100");
    expect(arco).not.toHaveAttribute("style");
  });

  it("con gasto mayor que ingreso, el anillo no tiene arco y la cifra lleva el signo, junto al aviso", async () => {
    preparar([{ ...DICIEMBRE, gastos: 250000, tasaAhorroPuntosBasicos: -2500 }]);

    const cifra = await screen.findByText(/^[-−]25\s%$/, { selector: ".cifra-valor" });
    const anillo = cifra.closest(".anillo");
    if (anillo === null) throw new Error("La cifra debe ir dentro del anillo (`.anillo`).");
    expect(anillo.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(anillo.querySelector(".anillo-arco")).toBeNull();
    expect(screen.getByText(/has gastado más de lo que has ingresado/)).toBeInTheDocument();
  });

  it("cambiar de mes pone el anillo de ese mes", async () => {
    preparar([DICIEMBRE, { ...DICIEMBRE, mes: "2026-11", tasaAhorroPuntosBasicos: 1000 }]);
    await screen.findByText("57,5 %", { selector: ".cifra-valor" });

    await userEvent.click(screen.getByRole("button", { name: "← Mes anterior" }));

    expect(await screen.findByText("10 %", { selector: ".cifra-valor" })).toBeInTheDocument();
    expect(document.querySelector(".anillo-arco")).toHaveAttribute("stroke-dasharray", "10 100");
  });

  // --- aria-busy y recarga ------------------------------------------------------------------

  it("mientras carga, la sección está ocupada (aria-busy) y, al terminar, deja de estarlo", async () => {
    preparar();

    const seccion = screen.getByRole("region", { name: /Resumen de diciembre de 2026/ });
    expect(seccion).toHaveAttribute("aria-busy", "true");

    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });
    expect(seccion).toHaveAttribute("aria-busy", "false");
    expect(document.querySelector(".informe")).toHaveAttribute("aria-busy", "false");
  });

  it("al actualizar mantiene lo anterior (las cifras) como .informe.recargando con aria-busy", async () => {
    const api = new ApiFalsa();
    api.resumenes.set(DICIEMBRE.mes, DICIEMBRE);
    let retener = false;
    let soltar: () => void = () => undefined;
    const puerta = new Promise<void>((resolver) => {
      soltar = resolver;
    });
    const cliente = crearClienteApi({
      baseUrl: "https://api.ejemplo",
      obtenerToken: () => Promise.resolve("t"),
      fetch: (...args: Parameters<typeof api.fetch>) => (retener ? puerta.then(() => api.fetch(...args)) : api.fetch(...args)),
    });
    render(<PantallaResumen cliente={cliente} mesInicial="2026-12" hoy={HOY} />);
    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });

    retener = true;
    await userEvent.click(screen.getByRole("button", { name: "Actualizar" }));

    const informe = document.querySelector(".informe");
    expect(informe).toHaveClass("recargando");
    expect(informe).toHaveAttribute("aria-busy", "true");
    expect(texto(document.querySelector(".cifra-valor")?.textContent ?? null)).toBe("57,5 %");

    retener = false;
    soltar();
    await waitFor(() => {
      expect(document.querySelector(".informe")).not.toHaveClass("recargando");
    });
    expect(document.querySelector(".informe")).toHaveAttribute("aria-busy", "false");
  });

  it("avisa si se ha gastado más de lo ingresado", async () => {
    preparar([{ ...DICIEMBRE, gastos: 250000, tasaAhorroPuntosBasicos: -2500 }]);

    expect(await screen.findByText(/has gastado más de lo que has ingresado/)).toBeInTheDocument();
  });

  it("cambiar de mes pide el resumen y la evolución de ese mes", async () => {
    const { api } = preparar();
    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });

    await userEvent.click(screen.getByRole("button", { name: "← Mes anterior" }));

    expect(await screen.findByRole("heading", { name: /noviembre de 2026/ })).toBeInTheDocument();
    expect(api.peticionesA("GET", /resumen\?mes=2026-11$/)).toHaveLength(1);
    expect(api.peticionesA("GET", /evolucion\?hasta=2026-11&meses=6$/)).toHaveLength(1);
  });

  it("actualizar vuelve a leer el resumen", async () => {
    const { api } = preparar();
    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });

    await userEvent.click(screen.getByRole("button", { name: "Actualizar" }));

    await screen.findByText("Tasa de ahorro", { selector: ".cifra-etiqueta" });
    expect(api.peticionesA("GET", /resumen\?mes=2026-12$/).length).toBeGreaterThanOrEqual(2);
  });

  it("la evolución tiene una tabla con los 6 meses", async () => {
    preparar([DICIEMBRE, { ...DICIEMBRE, mes: "2026-10", tasaAhorroPuntosBasicos: 1000 }]);

    const tabla = await screen.findByRole("table", { name: "Evolución mes a mes" });
    const filas = within(tabla).getAllByRole("row").slice(1);
    expect(filas.map((f) => within(f).getByRole("rowheader").textContent)).toEqual([
      "jul 2026",
      "ago 2026",
      "sept 2026",
      "oct 2026",
      "nov 2026",
      "dic 2026",
    ]);
    expect(texto(filas[3]?.lastElementChild?.textContent ?? null)).toBe("10 %");
    expect(filas[4]?.lastElementChild?.textContent).toBe("—");
  });

  it("cada mes del gráfico se puede enfocar y dice sus valores", async () => {
    preparar();

    const grupo = await screen.findByRole("group", { name: "Ingresos y gastos por mes" });
    const diciembre = within(grupo).getByLabelText(/diciembre de 2026: ingresos/);
    expect(diciembre).toHaveAttribute("tabindex", "0");
    expect(texto(diciembre.getAttribute("aria-label"))).toBe(
      "diciembre de 2026: ingresos 2000,00 €, gastos 850,00 €",
    );
  });

  it("un error de la API se muestra", async () => {
    const { api } = (() => {
      const api = new ApiFalsa();
      api.preparar("GET", /resumen/, () => problemaFalso(500, "error-interno"));
      const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
      render(<PantallaResumen cliente={cliente} mesInicial="2026-12" hoy={HOY} />);
      return { api };
    })();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(api.peticionesA("GET", /resumen/).length).toBeGreaterThanOrEqual(1);
  });

  // --- Proyección (ADR 0021) ---------------------------------------------------------------

  const PROYECCION: Proyeccion = {
    ...proyeccionVacia(HOY),
    ingresos: 200000,
    fijos: 85000,
    variablesHastaHoy: 4000,
    variablesFuturos: 2500,
    proyeccionGastos: 99900,
    puedoGastarHoy: 4931,
    motivoSinPuedoGastar: null,
  };

  it("en el mes en curso pide la proyección con la fecha de hoy y la muestra", async () => {
    const { api } = preparar([DICIEMBRE], PROYECCION);

    const bloque = await screen.findByRole("region", { name: "Este mes, hasta fin de mes" });
    expect(api.peticionesA("GET", /proyeccion\?hoy=2026-12-10$/)).toHaveLength(1);
    const cifras = within(bloque);
    expect(texto(cifras.getByText("Gastos previstos a fin de mes").nextElementSibling?.textContent ?? null)).toBe(
      "999,00 €",
    );
    expect(texto(cifras.getByText("Hoy puedes gastar").nextElementSibling?.textContent ?? null)).toBe("49,31 €");
    expect(cifras.getByText(/22 días/)).toBeInTheDocument();
  });

  it("sin ingresos no da una cifra de lo que se puede gastar", async () => {
    preparar([DICIEMBRE], { ...proyeccionVacia(HOY), proyeccionGastos: 80000 });

    const bloque = await screen.findByRole("region", { name: "Este mes, hasta fin de mes" });
    expect(within(bloque).getByText(/Apunta los ingresos del mes/)).toBeInTheDocument();
    expect(within(bloque).queryByText("Hoy puedes gastar")).not.toBeInTheDocument();
  });

  it("si ya se ha comprometido más de lo ingresado, avisa", async () => {
    preparar([DICIEMBRE], { ...PROYECCION, puedoGastarHoy: -1819 });

    const bloque = await screen.findByRole("region", { name: "Este mes, hasta fin de mes" });
    expect(within(bloque).getByText(/más de lo que has ingresado/)).toBeInTheDocument();
  });

  it("en otro mes no pide ni muestra la proyección", async () => {
    const { api } = preparar();
    await screen.findByRole("region", { name: "Este mes, hasta fin de mes" });

    await userEvent.click(screen.getByRole("button", { name: "← Mes anterior" }));

    expect(await screen.findByRole("heading", { name: /noviembre de 2026/ })).toBeInTheDocument();
    await screen.findByRole("table", { name: /Gastos de noviembre de 2026 frente a meses anteriores/ });
    expect(screen.queryByRole("region", { name: "Este mes, hasta fin de mes" })).not.toBeInTheDocument();
    expect(api.peticionesA("GET", /proyeccion/)).toHaveLength(1);
  });

  // --- Comparativa (ADR 0021) --------------------------------------------------------------

  it("compara los gastos por categoría con el mes anterior y la media, sin las de ingreso", async () => {
    const noviembre = { ...DICIEMBRE, mes: "2026-11", porCategoria: { NOMINA: 200000, VIVIENDA: 80000, OCIO: 4000 } };
    const { api } = preparar([DICIEMBRE, noviembre]);

    const tabla = await screen.findByRole("table", { name: /Gastos de diciembre de 2026 frente a meses anteriores/ });
    expect(api.peticionesA("GET", /comparativa\?mes=2026-12$/)).toHaveLength(1);
    const filas = within(tabla).getAllByRole("row");
    const cabecera = filas[0];
    expect(within(cabecera ?? tabla).getAllByRole("columnheader").map((c) => c.textContent)).toEqual([
      "Categoría",
      "Este mes",
      "Mes anterior",
      "Media (1 mes)",
      "Frente a la media",
    ]);
    const nombres = filas.slice(1).map((f) => within(f).getByRole("rowheader").textContent);
    expect(nombres).not.toContain("Nómina");
    const ocio = filas.find((f) => within(f).queryByRole("rowheader", { name: "Ocio" }));
    if (ocio === undefined) throw new Error("Falta la fila de Ocio.");
    // 20,00 € este mes frente a 40,00 € de media: 20,00 € menos. Con palabra, no solo flecha.
    expect(texto(ocio.lastElementChild?.textContent ?? null)).toBe("▼ 20,00 € menos");
    const restaurantes = filas.find((f) => within(f).queryByRole("rowheader", { name: "Restaurantes" }));
    expect(texto(restaurantes?.lastElementChild?.textContent ?? null)).toBe("▲ 30,00 € más");
  });

  it("sin meses anteriores con datos, la comparativa lo dice y no inventa una media", async () => {
    preparar();

    const tabla = await screen.findByRole("table", { name: /Gastos de diciembre de 2026 frente a meses anteriores/ });
    expect(within(tabla).getAllByRole("columnheader").map((c) => c.textContent)).toContain("Media");
    expect(screen.getByText(/Aún no hay meses anteriores con datos/)).toBeInTheDocument();
    const vivienda = within(tabla).getAllByRole("row").find((f) => within(f).queryByRole("rowheader", { name: "Vivienda" }));
    expect(vivienda?.lastElementChild?.textContent).toBe("—");
  });
});
