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

function preparar(transacciones: Transaccion[] = [CENA, NOMINA]) {
  const api = new ApiFalsa();
  api.transacciones = [...transacciones];
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  const vista = render(<ListaDelMes cliente={cliente} mesInicial="2026-12" />);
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

  it("filtra por método (al elegirlo) y por etiqueta (al buscar)", async () => {
    const { api } = preparar();
    await screen.findAllByRole("listitem");

    await userEvent.selectOptions(screen.getByLabelText("Método de pago"), "EFECTIVO");
    await userEvent.type(screen.getByLabelText("Etiqueta"), " viaje ");
    await userEvent.click(screen.getByRole("button", { name: "Filtrar" }));

    await waitFor(() => {
      expect(rutasGet(api)).toContain("/v1/transacciones?mes=2026-12&etiqueta=viaje&metodoPago=EFECTIVO");
    });
    expect(rutasGet(api)).toContain("/v1/transacciones?mes=2026-12&metodoPago=EFECTIVO");
    expect(await screen.findByText("No hay movimientos con estos filtros.")).toBeInTheDocument();
  });

  it("una etiqueta de filtro no válida se explica", async () => {
    const { api } = preparar();
    await screen.findAllByRole("listitem");
    api.preparar("GET", /etiqueta=/, () => problemaFalso(400, "validacion"));

    await userEvent.type(screen.getByLabelText("Etiqueta"), "mal_formada");
    await userEvent.click(screen.getByRole("button", { name: "Filtrar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("La etiqueta del filtro no es válida.");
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

    vista.rerender(<ListaDelMes cliente={cliente} mesInicial="2026-12" version={1} />);

    await waitFor(() => {
      expect(rutasGet(api).length).toBe(antes + 1);
    });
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
