// La pantalla Tickets (ADR 0024) contra la API falsa y su "S3". El compresor es falso: jsdom no
// tiene canvas (y así se comprueba que se sube lo comprimido, no la foto original).
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import { ApiFalsa } from "../pruebas/apiFalsa";
import { PantallaTickets } from "./PantallaTickets";

const HOY = "2026-12-10";
const sinEsperar = () => Promise.resolve();
const comprimirFalso = () => Promise.resolve(new Blob(["jpeg comprimido"], { type: "image/jpeg" }));
const TICKET_EXISTENTE = "7d4e3f2a-1b0c-4d9e-8f7a-6b5c4d3e2f1a";
// 5 s después de crearse el ticket existente: dentro de los 20 s normales.
const AL_POCO = () => new Date("2026-12-09T18:00:05Z");
const UN_MINUTO_DESPUES = () => new Date("2026-12-09T18:01:00Z");

function preparar(api = new ApiFalsa(), comprimir = comprimirFalso, ahora = AL_POCO) {
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(
    <PantallaTickets cliente={cliente} hoy={HOY} comprimir={comprimir} hacerFetch={api.fetch} esperar={sinEsperar} ahora={ahora} />,
  );
  return { api };
}

async function hacerFoto() {
  const foto = new File(["foto original de 4 MB"], "IMG_0001.jpg", { type: "image/jpeg" });
  await userEvent.upload(screen.getByLabelText("Hacer foto del ticket"), foto);
}

function conTicket(api: ApiFalsa, estado: "PENDIENTE" | "FALLIDO" | "PROCESANDO", version = 2, motivo: "PLAZO_AGOTADO" | null = null) {
  api.tickets.set(TICKET_EXISTENTE, {
    id: TICKET_EXISTENTE,
    estado,
    motivo,
    creadoEn: "2026-12-09T18:00:00Z",
    version,
    datosExtraidos: estado === "PENDIENTE" ? { importeCentimos: 2340, comercio: "Farmacia Ejemplo", categoria: "SALUD" } : null,
  });
}

describe("PantallaTickets", () => {
  it("abre la cámara trasera y avisa de la privacidad junto al botón", () => {
    preparar();

    const entrada = screen.getByLabelText("Hacer foto del ticket");
    expect(entrada).toHaveAttribute("type", "file");
    expect(entrada).toHaveAttribute("accept", "image/*");
    expect(entrada).toHaveAttribute("capture", "environment");
    expect(entrada).toHaveAccessibleDescription(/IA de Amazon dentro de la UE.*30 días/);
  });

  it("comprime, pide la URL, sube a S3, espera la lectura y abre la revisión rellena", async () => {
    const api = new ApiFalsa();
    api.consultasHastaLeer = 2;
    preparar(api);

    await hacerFoto();

    expect(await screen.findByRole("heading", { name: "Revisar el ticket" })).toBeInTheDocument();
    const [pedida] = api.peticionesA("POST", /^\/v1\/tickets\/url-subida$/);
    expect(pedida?.cabeceras.get("idempotency-key")).toMatch(/^[0-9a-f-]{36}$/);
    const id = (pedida?.cuerpo as { id: string }).id;
    // A S3 va la foto comprimida, con los campos de la presigned POST tal cual.
    expect(api.subidas).toEqual([
      { campos: { key: `usuario/${id}.jpg`, "Content-Type": "image/jpeg", policy: "e30=" }, archivo: "jpeg comprimido" },
    ]);
    expect(api.peticionesA("GET", new RegExp(`/v1/tickets/${id}$`))).toHaveLength(3);
    // Relleno con lo leído: importe, fecha, categoría, método y el comercio como nota.
    expect(screen.getByLabelText("Importe (€)")).toHaveValue("15,79");
    expect(screen.getByLabelText("Fecha")).toHaveValue("2026-12-05");
    expect(screen.getByLabelText("Nota (opcional)")).toHaveValue("SUPERMERCADO EJEMPLO S.L.");
  });

  it("al registrar, la transacción lleva origen TICKET y el id del ticket", async () => {
    const { api } = preparar();
    await hacerFoto();
    await screen.findByRole("heading", { name: "Revisar el ticket" });
    const id = [...api.tickets.keys()][0];

    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Movimiento registrado desde el ticket.");
    const [registrada] = api.peticionesA("POST", /^\/v1\/transacciones$/);
    expect(registrada?.cuerpo).toMatchObject({
      id,
      origen: "TICKET",
      origenId: id,
      importeCentimos: 1579,
      fecha: "2026-12-05",
      categoria: "ALIMENTACION",
      metodoPago: "TARJETA",
      tipo: "GASTO",
    });
    // Se quita de la lista al momento (la API lo confirma unos segundos después, por evento).
    expect(screen.getByText("No hay tickets por revisar.")).toBeInTheDocument();
  });

  it("si no se puede leer, lo dice y ofrece rellenarlo a mano", async () => {
    const api = new ApiFalsa();
    api.lecturaTrasSubir = { estado: "FALLIDO", datosExtraidos: null };
    preparar(api);

    await hacerFoto();

    expect(await screen.findByRole("status")).toHaveTextContent(/No se ha podido leer el ticket/);
    await userEvent.click(screen.getByRole("button", { name: "Rellenar a mano" }));
    expect(screen.getByRole("heading", { name: "Revisar el ticket" })).toBeInTheDocument();
    expect(screen.getByLabelText("Importe (€)")).toHaveValue("");
    expect(screen.getByLabelText("Fecha")).toHaveValue(HOY);
  });

  it("si tarda más de 20 segundos, ofrece rellenarlo a mano o descartarlo", async () => {
    // Mantenimiento 01 (B2): la IA tarda unos segundos; si no, algo va mal y no hay que esperar.
    const api = new ApiFalsa();
    api.consultasHastaLeer = 100;
    preparar(api);

    await hacerFoto();

    expect(await screen.findByRole("status")).toHaveTextContent(/tardando más de lo normal/);
    expect(api.peticionesA("GET", /\/v1\/tickets\/[0-9a-f-]{36}$/)).toHaveLength(10);
    const fila = screen.getByText(/tardando más de lo normal/, { selector: "span" }).closest("li");
    expect(fila).not.toBeNull();
    expect(within(fila as HTMLElement).getByRole("button", { name: "Rellenar a mano" })).toBeInTheDocument();
    expect(within(fila as HTMLElement).getByRole("button", { name: "Descartar" })).toBeInTheDocument();
  });

  it("con el cupo de 10 fotos gastado, lo explica sin subir nada", async () => {
    const api = new ApiFalsa();
    for (let n = 0; n < 10; n++) {
      api.tickets.set(`id-${String(n)}`, { id: `id-${String(n)}`, estado: "CONFIRMADO", creadoEn: "2026-12-10T08:00:00Z", version: 3, datosExtraidos: {} });
    }
    preparar(api);

    await hacerFoto();

    expect(await screen.findByRole("alert")).toHaveTextContent("Ya has subido las 10 fotos de hoy");
    expect(api.subidas).toEqual([]);
  });

  it("una foto que pasa de 2 MB comprimida no se sube", async () => {
    const enorme = () => Promise.resolve(new Blob([new Uint8Array(2 * 1024 * 1024 + 1)], { type: "image/jpeg" }));
    const { api } = preparar(new ApiFalsa(), enorme);

    await hacerFoto();

    expect(await screen.findByRole("alert")).toHaveTextContent(/ocupa demasiado/);
    expect(api.peticionesA("POST", /url-subida/)).toEqual([]);
  });

  it("lista los tickets por revisar con lo leído", async () => {
    const api = new ApiFalsa();
    conTicket(api, "PENDIENTE");
    preparar(api);

    const lista = await screen.findByRole("list", { name: "Por revisar" });
    expect(within(lista).getByText(/23,40\s€ · Farmacia Ejemplo · Salud/)).toBeInTheDocument();
  });

  it("descartar pide confirmación y borra con la versión leída (If-Match)", async () => {
    const api = new ApiFalsa();
    conTicket(api, "PENDIENTE", 2);
    preparar(api);

    await userEvent.click(await screen.findByRole("button", { name: "Descartar" }));
    const dialogo = screen.getByRole("dialog", { name: "¿Descartar el ticket?" });
    await userEvent.click(within(dialogo).getByRole("button", { name: "Descartar" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Ticket descartado y foto borrada.");
    const [borrado] = api.peticionesA("DELETE", new RegExp(`/v1/tickets/${TICKET_EXISTENTE}$`));
    expect(borrado?.cabeceras.get("if-match")).toBe('"2"');
    expect(api.tickets.has(TICKET_EXISTENTE)).toBe(false);
  });

  it("si el ticket cambió antes de descartarlo (412), lo dice y recarga", async () => {
    const api = new ApiFalsa();
    conTicket(api, "PENDIENTE", 2);
    preparar(api);
    await screen.findByRole("button", { name: "Descartar" });
    conTicket(api, "PENDIENTE", 3); // otro dispositivo lo ha cambiado

    await userEvent.click(screen.getByRole("button", { name: "Descartar" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Descartar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/ha cambiado/);
    expect(api.tickets.has(TICKET_EXISTENTE)).toBe(true);
  });

  it("un ticket que se está leyendo no tiene botones", async () => {
    const api = new ApiFalsa();
    conTicket(api, "PROCESANDO", 1);
    preparar(api);

    expect(await screen.findByText(/leyendo…/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Descartar" })).not.toBeInTheDocument();
  });

  it("un ticket que lleva más de 20 segundos leyéndose se puede rellenar a mano", async () => {
    const api = new ApiFalsa();
    conTicket(api, "PROCESANDO", 1);
    preparar(api, comprimirFalso, UN_MINUTO_DESPUES);

    expect(await screen.findByText(/tardando más de lo normal/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Rellenar a mano" }));

    expect(screen.getByLabelText("Fecha")).toHaveValue(HOY);
  });

  it("un ticket que no se leyó a tiempo lo dice y se puede rellenar o descartar", async () => {
    const api = new ApiFalsa();
    conTicket(api, "FALLIDO", 1, "PLAZO_AGOTADO");
    preparar(api);

    expect(await screen.findByText(/no se ha leído a tiempo/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Rellenar a mano" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Descartar" })).toBeInTheDocument();
  });
});
