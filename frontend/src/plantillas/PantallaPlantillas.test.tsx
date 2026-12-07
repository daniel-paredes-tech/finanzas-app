// La gestión de plantillas contra la API falsa en memoria.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { Plantilla, PlantillaNueva } from "../api/plantillas";
import { ApiFalsa, problemaFalso } from "../pruebas/apiFalsa";
import { PantallaPlantillas } from "./PantallaPlantillas";

const AHORA = "2026-12-07T09:00:00Z";

function plantilla(numero: number, cambios: Partial<Plantilla> = {}): Plantilla {
  return {
    id: `${numero.toString(16).padStart(8, "0")}-0000-4000-8000-000000000000`,
    nombre: `Plantilla ${String(numero)}`,
    tipo: "GASTO",
    importeCentimos: 150,
    categoria: "RESTAURANTES",
    metodoPago: "TARJETA",
    naturalezaGasto: "VARIABLE",
    etiquetas: [],
    orden: numero,
    version: 1,
    creadoEn: AHORA,
    actualizadoEn: AHORA,
    ...cambios,
  };
}

const CAFE = plantilla(1, { nombre: "Café" });

function preparar(plantillas: Plantilla[] = [CAFE]) {
  const api = new ApiFalsa();
  api.plantillas = [...plantillas];
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(<PantallaPlantillas cliente={cliente} />);
  return api;
}

const POST = /^\/v1\/plantillas$/;

describe("PantallaPlantillas", () => {
  it("lista las plantillas con su importe, o 'sin importe'", async () => {
    preparar([CAFE, plantilla(2, { nombre: "Súper", importeCentimos: null, metodoPago: null, categoria: "ALIMENTACION" })]);

    const filas = await screen.findAllByRole("listitem");
    expect(within(filas[0] ?? document.body).getByText("1,50 €")).toBeInTheDocument();
    expect(within(filas[1] ?? document.body).getByText("sin importe")).toBeInTheDocument();
    expect(within(filas[1] ?? document.body).getByText(/Alimentación · último método usado/)).toBeInTheDocument();
  });

  // ADR 0018 y decisión C1: el número se muestra, pero no cambia el orden.
  it("dice cuántas veces se ha usado cada plantilla, sin cambiar el orden", async () => {
    const api = new ApiFalsa();
    api.plantillas = [CAFE, plantilla(2, { nombre: "Súper" })];
    api.usosDePlantillas.set(plantilla(2).id, 12);
    const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
    render(<PantallaPlantillas cliente={cliente} />);

    const filas = await screen.findAllByRole("listitem");
    expect(within(filas[0] ?? document.body).getByText("Café")).toBeInTheDocument();
    expect(within(filas[0] ?? document.body).getByText(/sin usar todavía/)).toBeInTheDocument();
    expect(within(filas[1] ?? document.body).getByText(/usada 12 veces/)).toBeInTheDocument();
  });

  it("crea una plantilla sin importe ni método, con el orden siguiente", async () => {
    const api = preparar();
    await userEvent.click(await screen.findByRole("button", { name: "Nueva plantilla" }));

    expect(screen.getByLabelText("Nombre")).toHaveFocus();
    expect(screen.getByLabelText("Orden")).toHaveValue("2");
    await userEvent.type(screen.getByLabelText("Nombre"), "Súper");
    await userEvent.selectOptions(screen.getByLabelText("Categoría"), "ALIMENTACION");
    await userEvent.type(screen.getByLabelText("Etiquetas (separadas por comas)"), "casa, comida");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Guardada: Súper")).toBeInTheDocument();
    const [peticion] = api.peticionesA("POST", POST);
    expect(peticion?.cabeceras.get("idempotency-key")).toMatch(/^[0-9a-f-]{36}$/);
    expect(peticion?.cuerpo).toEqual(
      expect.objectContaining({
        nombre: "Súper",
        importeCentimos: null,
        metodoPago: null,
        categoria: "ALIMENTACION",
        etiquetas: ["casa", "comida"],
        orden: 2,
      } satisfies Partial<PlantillaNueva>),
    );
    await waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(2);
    });
  });

  it("un doble envío del formulario crea una sola plantilla", async () => {
    const api = preparar([]);
    await userEvent.click(await screen.findByRole("button", { name: "Nueva plantilla" }));
    await userEvent.type(screen.getByLabelText("Nombre"), "Café");
    api.pausar();

    const formulario = screen.getByRole("form", { name: "Nueva plantilla" });
    fireEvent.submit(formulario);
    fireEvent.submit(formulario);
    api.soltar();

    expect(await screen.findByText("Guardada: Café")).toBeInTheDocument();
    expect(api.peticionesA("POST", POST)).toHaveLength(1);
    expect(api.plantillas).toHaveLength(1);
  });

  it("en una plantilla de ingreso pregunta cómo se recibe, por defecto transferencia", async () => {
    preparar();
    await userEvent.click(await screen.findByRole("button", { name: "Nueva plantilla" }));

    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));

    const metodo = screen.getByLabelText("Cómo lo recibes");
    expect(within(metodo).getByRole("option", { name: "Transferencia (por defecto)" })).toBeInTheDocument();
  });

  it("sin nombre o con un orden raro, lo dice y no envía", async () => {
    const api = preparar();
    await userEvent.click(await screen.findByRole("button", { name: "Nueva plantilla" }));
    await userEvent.clear(screen.getByLabelText("Orden"));
    await userEvent.type(screen.getByLabelText("Orden"), "-3");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(screen.getByLabelText("Nombre")).toHaveAccessibleDescription("Ponle un nombre (lo que verás en el botón).");
    expect(screen.getByLabelText("Orden")).toHaveAccessibleDescription(/Un número de 0 a 999/);
    expect(api.peticionesA("POST", POST)).toHaveLength(0);
  });

  it("edita con If-Match y la versión leída", async () => {
    const api = preparar();
    await userEvent.click(await screen.findByRole("button", { name: "Editar Café" }));

    expect(screen.getByLabelText("Importe (€, opcional)")).toHaveValue("1,50");
    await userEvent.clear(screen.getByLabelText("Importe (€, opcional)"));
    await userEvent.type(screen.getByLabelText("Importe (€, opcional)"), "1,80");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Guardada: Café")).toBeInTheDocument();
    const [peticion] = api.peticionesA("PUT", /plantillas/);
    expect(peticion?.cabeceras.get("if-match")).toBe('"1"');
    expect(peticion?.cuerpo).toEqual(expect.objectContaining({ importeCentimos: 180 }));
    expect(await screen.findByText("1,80 €")).toBeInTheDocument();
  });

  it("si cambió en otro dispositivo (412), lo explica y recarga", async () => {
    const api = preparar();
    api.preparar("PUT", /plantillas/, () => problemaFalso(412, "version-distinta"));
    await userEvent.click(await screen.findByRole("button", { name: "Editar Café" }));
    const lecturas = api.peticionesA("GET", /plantillas/).length;

    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Ha cambiado en otro dispositivo/);
    await waitFor(() => {
      expect(api.peticionesA("GET", /plantillas/).length).toBe(lecturas + 1);
    });
  });

  it("borra tras confirmar", async () => {
    const api = preparar();
    await userEvent.click(await screen.findByRole("button", { name: "Borrar Café" }));

    const dialogo = screen.getByRole("dialog", { name: "¿Borrar esta plantilla?" });
    expect(dialogo).toHaveTextContent("Los movimientos ya registrados con ella no cambian.");
    await userEvent.click(within(dialogo).getByRole("button", { name: "Borrar" }));

    expect(await screen.findByText("Borrada: Café")).toBeInTheDocument();
    expect(api.plantillas).toHaveLength(0);
    expect(await screen.findByText("Aún no tienes ninguna.")).toBeInTheDocument();
  });

  it("con 30, no deja crear otra y lo explica", async () => {
    preparar(Array.from({ length: 30 }, (_, n) => plantilla(n + 1)));

    expect(await screen.findByText(/máximo de 30 plantillas/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nueva plantilla" })).toBeDisabled();
  });

  it("si la API dice que se llegó al límite (409), lo explica", async () => {
    const api = preparar([]);
    api.preparar("POST", POST, () => problemaFalso(409, "limite-alcanzado"));
    await userEvent.click(await screen.findByRole("button", { name: "Nueva plantilla" }));
    await userEvent.type(screen.getByLabelText("Nombre"), "La 31");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Has llegado al máximo de 30 plantillas");
  });
});
