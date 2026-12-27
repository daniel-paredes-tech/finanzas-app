// La lista del mes contra la API falsa en memoria.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { Transaccion } from "../api/transacciones";
import { ApiFalsa, problemaFalso } from "../pruebas/apiFalsa";
import { ListaDelMes } from "./ListaDelMes";

const AHORA = "2026-12-07T09:00:00Z";

function transaccion(cambios: Partial<Transaccion>): Transaccion {
  return {
    id: "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
    fecha: "2026-12-05",
    tipo: "GASTO",
    importeCentimos: 1250,
    categoria: "RESTAURANTES",
    metodoPago: "TARJETA",
    naturalezaGasto: "VARIABLE",
    etiquetas: [],
    nota: null,
    origen: "MANUAL",
    origenId: null,
    version: 1,
    creadoEn: AHORA,
    actualizadoEn: AHORA,
    ...cambios,
  };
}

const CENA = transaccion({ etiquetas: ["viaje"], nota: "<b>Cena</b> con Ana" });
const NOMINA = transaccion({
  id: "8d7c6b5a-4f3e-4d2c-9b1a-0f9e8d7c6b5a",
  fecha: "2026-12-01",
  tipo: "INGRESO",
  importeCentimos: 180000,
  categoria: "NOMINA",
  metodoPago: "TRANSFERENCIA",
  naturalezaGasto: null,
});

// La fecha de hoy se inyecta (prop `hoy`, como en PantallaRegistro): "Hoy" y "Ayer" salen de ella.
const HOY = new Date(2026, 11, 16, 10, 0);

interface Opciones {
  hoy?: Date;
  mes?: string;
  /** Para preparar la API falsa antes de la primera lectura. */
  antes?: (api: ApiFalsa) => void;
}

function preparar(transacciones: Transaccion[] = [CENA, NOMINA], { hoy = HOY, mes = "2026-12", antes }: Opciones = {}) {
  const api = new ApiFalsa();
  api.transacciones = [...transacciones];
  antes?.(api);
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  const vista = render(<ListaDelMes cliente={cliente} mesInicial={mes} hoy={hoy} />);
  return { api, cliente, vista };
}

function fila(filas: HTMLElement[], indice: number): HTMLElement {
  const encontrada = filas[indice];
  if (encontrada === undefined) throw new Error(`No hay fila ${String(indice)}.`);
  return encontrada;
}

function rutasGet(api: ApiFalsa): string[] {
  return api.peticionesA("GET", /transacciones/).map((p) => p.ruta);
}

describe("ListaDelMes", () => {
  it("muestra el mes, de la más reciente a la más antigua, con nombres en español", async () => {
    preparar();

    expect(screen.getByRole("heading", { name: "Movimientos de diciembre de 2026" })).toBeInTheDocument();
    const filas = await screen.findAllByRole("listitem");
    expect(filas.map((f) => within(f).getByText(/Restaurantes|Nómina/).textContent)).toEqual(["Restaurantes", "Nómina"]);
    expect(within(fila(filas, 0)).getByText("−12,50 €")).toBeInTheDocument();
    expect(within(fila(filas, 1)).getByText("+1800,00 €")).toBeInTheDocument();
    expect(within(fila(filas, 0)).getByText("Tarjeta #viaje")).toBeInTheDocument();
  });

  it("la nota se pinta como texto, nunca como HTML", async () => {
    const { vista } = preparar();

    expect(await screen.findByText("<b>Cena</b> con Ana")).toBeInTheDocument();
    expect(vista.container.querySelector("b")).toBeNull();
  });

  it("un mes vacío lo dice", async () => {
    preparar([]);

    expect(await screen.findByText("No hay movimientos este mes.")).toBeInTheDocument();
  });

  it("cambia de mes", async () => {
    const { api } = preparar();
    await screen.findAllByRole("listitem");

    await userEvent.click(screen.getByRole("button", { name: "← Mes anterior" }));

    expect(await screen.findByRole("heading", { name: "Movimientos de noviembre de 2026" })).toBeInTheDocument();
    await waitFor(() => {
      expect(rutasGet(api)).toContain("/v1/transacciones?mes=2026-11");
    });
  });

  it("filtra por una categoría de gasto o de ingreso al elegirla, y Todas quita el filtro", async () => {
    preparar();
    expect(await screen.findAllByRole("listitem")).toHaveLength(2);
    const categoria = screen.getByLabelText("Categoría");

    await userEvent.selectOptions(categoria, "Restaurantes");
    let filas = screen.getAllByRole("listitem");
    expect(filas).toHaveLength(1);
    expect(fila(filas, 0)).toHaveTextContent("Restaurantes");

    await userEvent.selectOptions(categoria, "Nómina");
    filas = screen.getAllByRole("listitem");
    expect(filas).toHaveLength(1);
    expect(fila(filas, 0)).toHaveTextContent("Nómina");

    await userEvent.selectOptions(categoria, "Todas");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("combina la categoría con el método de pago", async () => {
    const enEfectivo = transaccion({ id: "7c6b5a4f-3e2d-4c1b-8a0f-9e8d7c6b5a4f", importeCentimos: 700, metodoPago: "EFECTIVO" });
    const { api } = preparar([CENA, enEfectivo, NOMINA]);
    await screen.findAllByRole("listitem");

    await userEvent.selectOptions(screen.getByLabelText("Categoría"), "Restaurantes");
    await userEvent.selectOptions(screen.getByLabelText("Método de pago"), "EFECTIVO");

    await waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(1);
    });
    expect(screen.getByRole("listitem")).toHaveTextContent("7,00");
    expect(rutasGet(api)).toContain("/v1/transacciones?mes=2026-12&metodoPago=EFECTIVO");
  });

  it("la categoría se mantiene al cambiar de mes y, sin coincidencias, lo dice", async () => {
    const { api } = preparar();
    await screen.findAllByRole("listitem");

    await userEvent.selectOptions(screen.getByLabelText("Categoría"), "Restaurantes");
    await userEvent.click(screen.getByRole("button", { name: /Mes anterior/ }));

    expect(await screen.findByText("No hay movimientos con estos filtros.")).toBeInTheDocument();
    expect(screen.getByLabelText("Categoría")).toHaveValue("RESTAURANTES");
    expect(rutasGet(api)).toContain("/v1/transacciones?mes=2026-11");
  });

  it("avisa si el mes viene truncado", async () => {
    const { api } = preparar([]);
    api.preparar(
      "GET",
      /mes=2026-11/,
      () => new Response(JSON.stringify({ mes: "2026-11", transacciones: [], truncado: true }), { headers: { "content-type": "application/json" } }),
    );

    await userEvent.click(screen.getByRole("button", { name: "← Mes anterior" }));

    expect(await screen.findByText(/más de 500 movimientos/)).toBeInTheDocument();
  });

  it("recarga cuando cambia la versión (un registro hecho fuera)", async () => {
    const { api, cliente, vista } = preparar();
    await screen.findAllByRole("listitem");
    const antes = rutasGet(api).length;

    vista.rerender(<ListaDelMes cliente={cliente} mesInicial="2026-12" hoy={HOY} version={1} />);

    await waitFor(() => {
      expect(rutasGet(api).length).toBe(antes + 1);
    });
  });
});

// --- G: la lista agrupada por día (plan 4.5 y 8.2 G) ------------------------------------------
// Título de cada día: "Hoy, 16/12", "Ayer, 15/12" y, para el resto, la fecha a secas "10/12"
// (día y mes con dos cifras, como todas las fechas europeas de la app).

const HOY_16 = transaccion({ id: "g-hoy", fecha: "2026-12-16", categoria: "RESTAURANTES", creadoEn: "2026-12-16T08:00:00Z" });
const AYER_TARDE = transaccion({ id: "g-ayer-tarde", fecha: "2026-12-15", categoria: "TRANSPORTE", creadoEn: "2026-12-15T20:00:00Z" });
const AYER_MANANA = transaccion({ id: "g-ayer-manana", fecha: "2026-12-15", categoria: "OCIO", creadoEn: "2026-12-15T09:00:00Z" });

function titulos(): string[] {
  return screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
}

function categoriasDe(lista: HTMLElement): string[] {
  return within(lista)
    .getAllByRole("listitem")
    .map((f) => within(f).getByText(/Restaurantes|Transporte|Ocio|Nómina|Alimentación/).textContent);
}

function respuestaConOrden(mes: string, transacciones: Transaccion[]) {
  return () =>
    new Response(JSON.stringify({ mes, transacciones, truncado: false }), { headers: { "content-type": "application/json" } });
}

describe("agrupada por día (G)", () => {
  it("3 movimientos en 2 días dan 2 títulos h3 y 2 listas, cada título delante de su lista", async () => {
    preparar([HOY_16, AYER_TARDE, AYER_MANANA]);

    await screen.findAllByRole("listitem");
    const encabezados = screen.getAllByRole("heading", { level: 3 });
    const listas = screen.getAllByRole("list");
    expect(encabezados).toHaveLength(2);
    expect(listas).toHaveLength(2);
    expect(screen.getAllByRole("listitem")).toHaveLength(3);
    expect(listas.map((l) => within(l).getAllByRole("listitem").length)).toEqual([1, 2]);
    // Clases que nombra el plan (4.5): h3.dia y ul.movimientos.
    for (const h of encabezados) expect(h).toHaveClass("dia");
    for (const l of listas) expect(l).toHaveClass("movimientos");
    // Orden en el documento: título 1, lista 1, título 2, lista 2.
    const delante = (a: HTMLElement, b: HTMLElement) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    expect(delante(fila(encabezados, 0), fila(listas, 0))).toBe(true);
    expect(delante(fila(listas, 0), fila(encabezados, 1))).toBe(true);
    expect(delante(fila(encabezados, 1), fila(listas, 1))).toBe(true);
  });

  it('los títulos son "Hoy, 16/12" y "Ayer, 15/12" según la fecha de hoy inyectada, y luego la fecha a secas', async () => {
    const diez = transaccion({ id: "g-diez", fecha: "2026-12-10", creadoEn: "2026-12-10T09:00:00Z" });
    preparar([HOY_16, AYER_TARDE, diez]);

    await screen.findAllByRole("listitem");

    expect(titulos()).toEqual(["Hoy, 16/12", "Ayer, 15/12", "10/12"]);
    expect(screen.getByRole("heading", { level: 3, name: "Hoy, 16/12" })).toBeInTheDocument();
  });

  it("con otro hoy, cambian los títulos: el mismo día deja de ser Hoy y pasa a ser la fecha a secas", async () => {
    preparar([HOY_16, AYER_TARDE], { hoy: new Date(2026, 11, 18, 10, 0) });

    await screen.findAllByRole("listitem");

    expect(titulos()).toEqual(["16/12", "15/12"]);
  });

  it("un día de una cifra se escribe con dos: 05/12 y 01/12", async () => {
    preparar();

    await screen.findAllByRole("listitem");

    expect(titulos()).toEqual(["05/12", "01/12"]);
  });

  it("Ayer cruza el cambio de mes: hoy es 01/12 y los movimientos del 30/11 salen como Ayer, 30/11", async () => {
    const hoy1 = transaccion({ id: "g-uno", fecha: "2026-12-01", creadoEn: "2026-12-01T09:00:00Z" });
    const treinta = transaccion({ id: "g-treinta", fecha: "2026-11-30", creadoEn: "2026-11-30T09:00:00Z" });
    preparar([hoy1, treinta], { hoy: new Date(2026, 11, 1, 10, 0) });
    await screen.findByRole("heading", { level: 3, name: "Hoy, 01/12" });

    await userEvent.click(screen.getByRole("button", { name: "← Mes anterior" }));

    expect(await screen.findByRole("heading", { level: 3, name: "Ayer, 30/11" })).toBeInTheDocument();
  });

  it("Ayer en un mes corto: hoy es 01/03/2027 y el 28/02/2027 sale como Ayer, 28/02; el 27/02, a secas", async () => {
    const veintiocho = transaccion({ id: "g-28", fecha: "2027-02-28", creadoEn: "2027-02-28T09:00:00Z" });
    const veintisiete = transaccion({ id: "g-27", fecha: "2027-02-27", creadoEn: "2027-02-27T09:00:00Z" });
    preparar([veintiocho, veintisiete], { hoy: new Date(2027, 2, 1, 10, 0), mes: "2027-02" });

    await screen.findAllByRole("listitem");

    expect(titulos()).toEqual(["Ayer, 28/02", "27/02"]);
  });

  it("Ayer tras el cambio de hora de marzo: el lunes 29/03/2027 a las 00:30, ayer es 28/03 (no 27/03)", async () => {
    const domingo = transaccion({ id: "g-dom", fecha: "2027-03-28", creadoEn: "2027-03-28T09:00:00Z" });
    const sabado = transaccion({ id: "g-sab", fecha: "2027-03-27", creadoEn: "2027-03-27T09:00:00Z" });
    preparar([domingo, sabado], { hoy: new Date(2027, 2, 29, 0, 30), mes: "2027-03" });

    await screen.findAllByRole("listitem");

    expect(titulos()).toEqual(["Ayer, 28/03", "27/03"]);
  });

  it("los grupos van del más reciente al más antiguo, como la API entrega los movimientos", async () => {
    const antiguo = transaccion({ id: "g-antiguo", fecha: "2026-12-03", categoria: "NOMINA", creadoEn: "2026-12-03T09:00:00Z" });
    preparar([antiguo, AYER_TARDE, HOY_16]);

    await screen.findAllByRole("listitem");

    expect(titulos()).toEqual(["Hoy, 16/12", "Ayer, 15/12", "03/12"]);
    expect(screen.getAllByRole("list").map((l) => categoriasDe(l))).toEqual([["Restaurantes"], ["Transporte"], ["Nómina"]]);
  });

  it("dentro de cada día se conserva el orden de la API (no se reordena por categoría ni por importe)", async () => {
    // La API entrega primero el movimiento "de la mañana" y después el "de la tarde": se respeta.
    const entregados = [HOY_16, AYER_MANANA, AYER_TARDE];
    preparar(entregados, { antes: (api) => { api.preparar("GET", /mes=2026-12/, respuestaConOrden("2026-12", entregados)); } });

    await screen.findAllByRole("listitem");

    const listas = screen.getAllByRole("list");
    expect(categoriasDe(fila(listas, 0))).toEqual(["Restaurantes"]);
    expect(categoriasDe(fila(listas, 1))).toEqual(["Ocio", "Transporte"]);
  });

  it("el orden natural de la API (el más reciente primero dentro del día) también se mantiene", async () => {
    preparar([AYER_MANANA, HOY_16, AYER_TARDE]);

    await screen.findAllByRole("listitem");

    expect(categoriasDe(fila(screen.getAllByRole("list"), 1))).toEqual(["Transporte", "Ocio"]);
  });

  it("la fecha ya no va dentro de la fila: solo está en el título del grupo", async () => {
    preparar([HOY_16, AYER_TARDE]);

    const filas = await screen.findAllByRole("listitem");

    for (const f of filas) expect(f).not.toHaveTextContent(/\d{1,2} dic|\d{1,2}\/\d{2}/);
  });

  it("un mes vacío o sin resultados no pinta ningún título de día", async () => {
    preparar([]);

    await screen.findByText("No hay movimientos este mes.");

    expect(screen.queryAllByRole("heading", { level: 3 })).toHaveLength(0);
    expect(screen.queryAllByRole("list")).toHaveLength(0);
  });

  it("el aria-label de Borrar sigue llevando la fecha ('del 5 dic')", async () => {
    preparar();

    expect(await screen.findByRole("button", { name: /^Borrar Restaurantes 12,50.€ del 5 dic$/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Borrar Nómina 1800,00.€ del 1 dic$/ })).toBeInTheDocument();
  });

  it("la inicial de la categoría va en un círculo aria-hidden, fuera del botón Borrar, y no cambia su nombre", async () => {
    preparar();

    const filas = await screen.findAllByRole("listitem");

    const inicialesDe = filas.map((f) => f.querySelector('[aria-hidden="true"]')?.textContent);
    expect(inicialesDe).toEqual(["R", "N"]);
    for (const f of filas) {
      expect(within(f).getByRole("button", { name: /^Borrar / }).querySelector('[aria-hidden="true"]')).toBeNull();
    }
    // El nombre accesible del botón no incluye la inicial: empieza por "Borrar Restaurantes", no por "R".
    expect(within(fila(filas, 0)).getByRole("button", { name: /^Borrar Restaurantes 12,50/ })).toBeInTheDocument();
  });

  it("los filtros son dos desplegables, y el de Categoría separa gastos e ingresos", async () => {
    preparar();
    await screen.findAllByRole("listitem");

    expect(screen.getByLabelText("Método de pago").tagName).toBe("SELECT");
    const categoria = screen.getByLabelText("Categoría");
    const gastos = within(categoria).getByRole("group", { name: "Gastos" });
    const ingresos = within(categoria).getByRole("group", { name: "Ingresos" });
    expect(within(gastos).getByRole("option", { name: "Alimentación" })).toBeInTheDocument();
    expect(within(ingresos).getByRole("option", { name: "Otros ingresos" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Etiqueta")).toBeNull();
  });

  it("al borrar el único movimiento de un día, el grupo desaparece con su título", async () => {
    preparar([HOY_16, AYER_TARDE]);
    await userEvent.click(await screen.findByRole("button", { name: /Borrar Transporte/ }));

    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar" }));

    await waitFor(() => {
      expect(titulos()).toEqual(["Hoy, 16/12"]);
    });
    expect(screen.getAllByRole("list")).toHaveLength(1);
  });
});

describe("borrar", () => {
  it("pide confirmación; Cancelar no borra", async () => {
    const { api } = preparar();
    await userEvent.click(await screen.findByRole("button", { name: /Borrar Restaurantes 12,50/ }));

    const dialogo = screen.getByRole("dialog", { name: "¿Borrar este movimiento?" });
    expect(dialogo).toHaveAttribute("open");
    expect(within(dialogo).getByText(/Restaurantes · 12,50 € · 5 dic/)).toBeInTheDocument();

    await userEvent.click(within(dialogo).getByRole("button", { name: "Cancelar" }));

    expect(api.peticionesA("DELETE", /transacciones/)).toHaveLength(0);
    expect(api.transacciones).toHaveLength(2);
  });

  it("al confirmar, borra con su versión y recarga", async () => {
    const { api } = preparar();
    await userEvent.click(await screen.findByRole("button", { name: /Borrar Restaurantes 12,50/ }));

    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar" }));

    expect(await screen.findByText("Borrado: Restaurantes 12,50 €")).toBeInTheDocument();
    expect(api.peticionesA("DELETE", /transacciones/)[0]?.cabeceras.get("if-match")).toBe('"1"');
    await waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(1);
    });
  });

  it("si cambió en otro dispositivo (412), lo explica y recarga", async () => {
    const { api } = preparar();
    api.preparar("DELETE", /transacciones/, () => problemaFalso(412, "version-distinta"));
    await userEvent.click(await screen.findByRole("button", { name: /Borrar Restaurantes 12,50/ }));
    const antes = rutasGet(api).length;

    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar" }));

    expect(await screen.findByText(/Ha cambiado en otro dispositivo/)).toBeInTheDocument();
    await waitFor(() => {
      expect(rutasGet(api).length).toBe(antes + 1);
    });
  });
});

describe("Editar un movimiento", () => {
  async function abrirEdicion() {
    await userEvent.click(await screen.findByRole("button", { name: /^Editar Restaurantes 12,50.€ del 5 dic$/ }));
    return screen.getByRole("form", { name: "Editar movimiento" });
  }

  it("abre el formulario relleno con los datos del movimiento, en su sitio", async () => {
    preparar();
    const formulario = await abrirEdicion();

    expect(within(formulario).getByLabelText("Importe (€)")).toHaveValue("12,50");
    expect(within(formulario).getByRole("radio", { name: "Gasto" })).toBeChecked();
    expect(within(formulario).getByRole("radio", { name: "Tarjeta" })).toBeChecked();
    expect(within(formulario).getByLabelText("Fecha")).toHaveValue("2026-12-05");
    expect(within(formulario).getByLabelText(/Etiquetas/)).toHaveValue("viaje");
    expect(within(formulario).getByLabelText(/Nota/)).toHaveValue("<b>Cena</b> con Ana");
    expect(within(formulario).getByRole("button", { name: "Guardar cambios" })).toBeInTheDocument();
    expect(formulario.closest("li")).not.toBeNull();
  });

  it("guarda con PUT, If-Match y el cuerpo completo, avisa y recarga", async () => {
    const { api } = preparar();
    const formulario = await abrirEdicion();
    const importe = within(formulario).getByLabelText("Importe (€)");
    await userEvent.clear(importe);
    await userEvent.type(importe, "15,75");

    await userEvent.click(within(formulario).getByRole("button", { name: "Guardar cambios" }));

    expect(await screen.findByText("Guardado: Restaurantes 15,75 €")).toBeInTheDocument();
    const put = api.peticionesA("PUT", /transacciones/)[0];
    expect(put?.ruta).toBe("/v1/transacciones/2026-12-05/9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b");
    expect(put?.cabeceras.get("if-match")).toBe('"1"');
    expect(put?.cabeceras.get("idempotency-key")).toBeNull();
    expect(put?.cuerpo).toEqual({
      fecha: "2026-12-05",
      tipo: "GASTO",
      importeCentimos: 1575,
      categoria: "RESTAURANTES",
      metodoPago: "TARJETA",
      naturalezaGasto: "VARIABLE",
      etiquetas: ["viaje"],
      nota: "<b>Cena</b> con Ana",
    });
    expect(screen.queryByRole("form", { name: "Editar movimiento" })).toBeNull();
    expect(await screen.findByText("15,75 €", { exact: false, selector: ".importe" })).toBeInTheDocument();
  });

  it("si cambia la fecha a otro mes, el movimiento sale de la lista", async () => {
    const { api } = preparar();
    const formulario = await abrirEdicion();
    const fecha = within(formulario).getByLabelText("Fecha");
    await userEvent.clear(fecha);
    await userEvent.type(fecha, "2026-11-30");

    await userEvent.click(within(formulario).getByRole("button", { name: "Guardar cambios" }));

    expect(await screen.findByText("Guardado: Restaurantes 12,50 €")).toBeInTheDocument();
    expect(api.transacciones.find((t) => t.id === CENA.id)?.fecha).toBe("2026-11-30");
    await waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(1);
    });
  });

  it("si cambió en otro dispositivo (412), cierra el formulario, lo explica y recarga", async () => {
    const { api } = preparar();
    api.preparar("PUT", /transacciones/, () => problemaFalso(412, "version-distinta"));
    const formulario = await abrirEdicion();
    const antes = rutasGet(api).length;

    await userEvent.click(within(formulario).getByRole("button", { name: "Guardar cambios" }));

    expect(await screen.findByText(/Ha cambiado en otro dispositivo/)).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Editar movimiento" })).toBeNull();
    await waitFor(() => {
      expect(rutasGet(api).length).toBe(antes + 1);
    });
  });

  it("un error de validación (400) se queda en el formulario, campo a campo", async () => {
    const { api } = preparar();
    api.preparar("PUT", /transacciones/, () =>
      problemaFalso(400, "validacion", [{ campo: "nota", mensaje: "Demasiado larga." }]),
    );
    const formulario = await abrirEdicion();

    await userEvent.click(within(formulario).getByRole("button", { name: "Guardar cambios" }));

    expect(await within(formulario).findByText("Demasiado larga.")).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Editar movimiento" })).toBeInTheDocument();
  });

  it("Cancelar cierra el formulario sin enviar nada", async () => {
    const { api } = preparar();
    const formulario = await abrirEdicion();

    await userEvent.click(within(formulario).getByRole("button", { name: "Cancelar" }));

    expect(screen.queryByRole("form", { name: "Editar movimiento" })).toBeNull();
    expect(api.peticionesA("PUT", /transacciones/)).toHaveLength(0);
    expect(api.transacciones).toEqual([CENA, NOMINA]);
  });
});
