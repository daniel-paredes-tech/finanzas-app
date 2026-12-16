// La pantalla de recurrentes contra la API falsa en memoria (ADR 0023).
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { Recurrente, RecurrenteNuevo } from "../api/recurrentes";
import { ApiFalsa } from "../pruebas/apiFalsa";
import { leerDiaDelMes } from "./FormularioRecurrente";
import { PantallaRecurrentes } from "./PantallaRecurrentes";

const MES = "2026-12";
const AHORA = "2026-12-09T10:00:00Z";

function recurrente(numero: number, cambios: Partial<Recurrente> = {}): Recurrente {
  return {
    id: `${numero.toString(16).padStart(8, "0")}-0000-4000-8000-000000000000`,
    nombre: `Recurrente ${String(numero)}`,
    tipo: "GASTO",
    importeCentimos: 80000,
    categoria: "VIVIENDA",
    metodoPago: "TRANSFERENCIA",
    naturalezaGasto: "FIJO",
    diaDelMes: numero,
    activo: true,
    etiquetas: [],
    ultimoMesGenerado: null,
    version: 1,
    creadoEn: AHORA,
    actualizadoEn: AHORA,
    ...cambios,
  };
}

const ALQUILER = recurrente(1, { nombre: "Alquiler", ultimoMesGenerado: MES, version: 2, etiquetas: ["casa"] });
const NOMINA = recurrente(28, {
  nombre: "Nómina",
  tipo: "INGRESO",
  importeCentimos: 180000,
  categoria: "NOMINA",
  naturalezaGasto: null,
});

function preparar(recurrentes: Recurrente[] = [ALQUILER, NOMINA]) {
  const api = new ApiFalsa();
  api.recurrentes = [...recurrentes];
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(<PantallaRecurrentes cliente={cliente} mes={MES} />);
  return api;
}

describe("PantallaRecurrentes", () => {
  it("lista por día, con su importe y si ya se creó este mes", async () => {
    preparar();

    const filas = await screen.findAllByRole("listitem");
    expect(within(filas[0] ?? document.body).getByText("Día 1")).toBeInTheDocument();
    expect(within(filas[0] ?? document.body).getByText(/ya creado en diciembre de 2026/)).toBeInTheDocument();
    expect(within(filas[1] ?? document.body).getByText("+1800,00 €")).toBeInTheDocument();
    expect(within(filas[1] ?? document.body).getByText(/pendiente este mes/)).toBeInTheDocument();
  });

  it("uno en pausa lleva la marca de texto 'En pausa' junto al nombre, una sola vez; uno activo no", async () => {
    preparar([{ ...ALQUILER, activo: false }, NOMINA]);

    const filas = await screen.findAllByRole("listitem");
    const enPausa = filas[0] ?? document.body;
    const activa = filas[1] ?? document.body;

    // Texto exacto en su propio elemento (no un "en pausa" suelto dentro de otra frase) y sin
    // duplicar: ni la marca ni el detalle repiten la palabra.
    const marca = within(enPausa).getByText("En pausa");
    expect(within(enPausa).getAllByText(/en pausa/i)).toHaveLength(1);
    // Junto al nombre: comparten el elemento que los contiene dentro de la fila.
    const nombre = within(enPausa).getByText("Alquiler");
    const juntos = [marca.parentElement?.contains(nombre), nombre.parentElement?.contains(marca)];
    expect(juntos).toContain(true);
    expect(marca).not.toBe(nombre.closest("li"));

    expect(within(activa).queryByText(/en pausa/i)).not.toBeInTheDocument();
  });

  it("crea uno con Idempotency-Key y el id del cliente", async () => {
    const usuario = userEvent.setup();
    const api = preparar([]);

    await usuario.click(await screen.findByRole("button", { name: "Nuevo recurrente" }));
    await usuario.type(screen.getByLabelText("Nombre"), "Gimnasio");
    await usuario.type(screen.getByLabelText("Importe (€)"), "39,90");
    await usuario.selectOptions(screen.getByLabelText("Categoría"), "OCIO");
    await usuario.selectOptions(screen.getByLabelText("Método de pago"), "TARJETA");
    await usuario.clear(screen.getByLabelText("Día del mes"));
    await usuario.type(screen.getByLabelText("Día del mes"), "31");
    await usuario.type(screen.getByLabelText("Etiquetas (separadas por comas)"), "#Salud, deporte");
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Guardado: Gimnasio")).toBeInTheDocument();
    const [post] = api.peticionesA("POST", /^\/v1\/recurrentes$/);
    const cuerpo = post?.cuerpo as RecurrenteNuevo;
    expect(post?.cabeceras.get("idempotency-key")).toMatch(/^[0-9a-f-]{36}$/);
    expect(cuerpo).toMatchObject({
      nombre: "Gimnasio",
      importeCentimos: 3990,
      categoria: "OCIO",
      metodoPago: "TARJETA",
      naturalezaGasto: "FIJO",
      diaDelMes: 31,
      activo: true,
      etiquetas: ["#Salud", "deporte"], // las normaliza la API
    });
    expect(cuerpo.id).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("valida el día y el importe antes de enviar", async () => {
    const usuario = userEvent.setup();
    const api = preparar([]);

    await usuario.click(await screen.findByRole("button", { name: "Nuevo recurrente" }));
    await usuario.type(screen.getByLabelText("Nombre"), "Luz");
    await usuario.clear(screen.getByLabelText("Día del mes"));
    await usuario.type(screen.getByLabelText("Día del mes"), "32");
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));

    expect(screen.getByLabelText("Día del mes")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Importe (€)")).toHaveAttribute("aria-invalid", "true");
    expect(api.peticionesA("POST", /recurrentes/)).toHaveLength(0);
  });

  it("un ingreso no envía naturaleza del gasto", async () => {
    const usuario = userEvent.setup();
    const api = preparar([]);

    await usuario.click(await screen.findByRole("button", { name: "Nuevo recurrente" }));
    await usuario.type(screen.getByLabelText("Nombre"), "Nómina");
    await usuario.type(screen.getByLabelText("Importe (€)"), "1800");
    await usuario.click(screen.getByRole("radio", { name: "Ingreso" }));
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));

    await screen.findByText("Guardado: Nómina");
    expect(api.peticionesA("POST", /recurrentes/)[0]?.cuerpo).toMatchObject({
      tipo: "INGRESO",
      categoria: "NOMINA",
      naturalezaGasto: null,
    });
  });

  it("pausar es un PUT con If-Match y activo a false", async () => {
    const usuario = userEvent.setup();
    const api = preparar();

    await usuario.click(await screen.findByRole("button", { name: "Pausar Alquiler" }));

    expect(await screen.findByText("En pausa: Alquiler")).toBeInTheDocument();
    const [put] = api.peticionesA("PUT", /^\/v1\/recurrentes\//);
    expect(put?.cabeceras.get("if-match")).toBe('"2"');
    // Un PUT sustituye el recurrente entero: las etiquetas tienen que ir, o se perderían.
    expect(put?.cuerpo).toMatchObject({ activo: false, diaDelMes: 1, nombre: "Alquiler", etiquetas: ["casa"] });
    expect(await screen.findByRole("button", { name: "Reanudar Alquiler" })).toBeInTheDocument();
  });

  it("editar conserva la marca del mes y usa If-Match", async () => {
    const usuario = userEvent.setup();
    const api = preparar();

    await usuario.click(await screen.findByRole("button", { name: "Editar Alquiler" }));
    await usuario.clear(screen.getByLabelText("Día del mes"));
    await usuario.type(screen.getByLabelText("Día del mes"), "5");
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByText("Guardado: Alquiler")).toBeInTheDocument();
    expect(api.peticionesA("PUT", /recurrentes/)[0]?.cabeceras.get("if-match")).toBe('"2"');
    expect(api.recurrentes.find((r) => r.nombre === "Alquiler")).toMatchObject({
      diaDelMes: 5,
      ultimoMesGenerado: MES,
      etiquetas: ["casa"],
    });
  });

  it("si cambió en otro dispositivo (412), avisa y recarga", async () => {
    const usuario = userEvent.setup();
    const api = preparar();

    await usuario.click(await screen.findByRole("button", { name: "Editar Alquiler" }));
    api.recurrentes = api.recurrentes.map((r) => (r.nombre === "Alquiler" ? { ...r, version: 3 } : r));
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Ha cambiado en otro dispositivo");
    await waitFor(() => {
      expect(api.peticionesA("GET", /^\/v1\/recurrentes$/)).toHaveLength(2);
    });
  });

  it("borra tras confirmar", async () => {
    const usuario = userEvent.setup();
    const api = preparar();

    await usuario.click(await screen.findByRole("button", { name: "Borrar Nómina" }));
    await usuario.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar" }));

    expect(await screen.findByText("Borrado: Nómina")).toBeInTheDocument();
    expect(api.recurrentes.map((r) => r.nombre)).toEqual(["Alquiler"]);
  });

  it("con 30 no ofrece crear otro", async () => {
    preparar(Array.from({ length: 30 }, (_, n) => recurrente(n + 1, { diaDelMes: (n % 31) + 1 })));

    expect(await screen.findByRole("button", { name: "Nuevo recurrente" })).toBeDisabled();
    expect(screen.getByText(/máximo de 30 recurrentes/)).toBeInTheDocument();
  });
});

describe("leerDiaDelMes", () => {
  it.each([
    ["1", 1],
    [" 31 ", 31],
    ["0", null],
    ["32", null],
    ["3,5", null],
    ["", null],
    ["-1", null],
  ])("%j → %j", (texto, dia) => {
    expect(leerDiaDelMes(texto)).toBe(dia);
  });
});
