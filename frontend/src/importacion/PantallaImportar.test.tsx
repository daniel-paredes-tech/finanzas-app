// La pantalla Importar (ADR 0020) contra la API falsa y su "S3".
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import { ApiFalsa } from "../pruebas/apiFalsa";
import { PantallaImportar } from "./PantallaImportar";

const CSV = "fecha;concepto;importe\n28/11/2026;SUPERMERCADO;-23,40\n";
const sinEsperar = () => Promise.resolve();

function preparar(api = new ApiFalsa()) {
  const cliente = crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
  render(<PantallaImportar cliente={cliente} hacerFetch={api.fetch} esperar={sinEsperar} />);
  return { api };
}

async function importar(contenido: string | Blob = CSV, nombre = "extracto.csv") {
  const archivo = contenido instanceof Blob ? new File([contenido], nombre) : new File([contenido], nombre, { type: "text/csv" });
  await userEvent.upload(screen.getByLabelText("Archivo CSV"), archivo);
  await userEvent.click(screen.getByRole("button", { name: "Importar" }));
}

describe("PantallaImportar", () => {
  it("explica el formato y ofrece un ejemplo para descargar", () => {
    preparar();

    expect(screen.getByText(/fecha;concepto;importe/)).toBeInTheDocument();
    const ejemplo = screen.getByRole("link", { name: /ejemplo/i });
    expect(ejemplo).toHaveAttribute("href", "/ejemplo-importacion.csv");
    expect(ejemplo).toHaveAttribute("download");
  });

  it("pide la URL, sube el archivo a S3 y muestra el informe", async () => {
    const { api } = preparar();

    await importar();

    expect(await screen.findByRole("status")).toHaveTextContent(/1 movimiento nuevo/);
    const [pedida] = api.peticionesA("POST", /^\/v1\/importaciones\/url-subida$/);
    expect(pedida?.cabeceras.get("idempotency-key")).toMatch(/^[0-9a-f-]{36}$/);
    const id = (pedida?.cuerpo as { id: string }).id;
    // A S3: los campos tal cual, el archivo con su contenido.
    expect(api.subidas).toEqual([{ campos: { key: `usuario/${id}.csv`, policy: "e30=" }, archivo: CSV }]);
    expect(api.peticionesA("GET", new RegExp(`/v1/importaciones/${id}$`)).length).toBeGreaterThanOrEqual(1);
  });

  it("espera mientras se procesa", async () => {
    const api = new ApiFalsa();
    api.consultasHastaTerminar = 2;
    preparar(api);

    await importar();

    expect(await screen.findByRole("status")).toHaveTextContent(/1 movimiento nuevo/);
    expect(api.peticionesA("GET", /\/v1\/importaciones\//)).toHaveLength(3);
  });

  it("si tarda demasiado, ofrece volver a subir el archivo sin miedo a duplicar", async () => {
    // Mantenimiento 01 (B2): 500 filas tardan unos 2 s; a los 3 minutos algo va mal.
    const api = new ApiFalsa();
    api.consultasHastaTerminar = 1000;
    preparar(api);

    await importar();

    const aviso = await screen.findByRole("status");
    expect(aviso).toHaveTextContent(/tardando más de lo normal/);
    expect(aviso).toHaveTextContent(/vuelve a subir el archivo/);
    expect(aviso).toHaveTextContent(/no se duplica/);
  });

  it("el informe dice lo nuevo, lo ya importado, las posibles duplicadas y los errores", async () => {
    const api = new ApiFalsa();
    api.informeTrasSubir = {
      estado: "COMPLETADA",
      filasTotales: 4,
      nuevas: 2,
      yaImportadas: 1,
      posiblesDuplicadas: [
        { fila: 2, fecha: "2026-11-28", importeCentimos: 2340, concepto: "SUPERMERCADO", parecidaA: "tx-1" },
      ],
      errores: [{ fila: 5, motivo: "La fecha no es válida (formato dd/mm/aaaa)." }],
    };
    preparar(api);

    await importar();

    const informe = await screen.findByRole("status");
    expect(informe).toHaveTextContent(/2 movimientos nuevos/);
    expect(informe).toHaveTextContent(/1 ya estaba importado/);
    const duplicadas = screen.getByRole("list", { name: /posibles duplicados/i });
    expect(within(duplicadas).getByText(/Fila 2/)).toHaveTextContent(/28 nov.*23,40 €.*SUPERMERCADO/);
    const errores = screen.getByRole("list", { name: /no se han importado/i });
    expect(within(errores).getByText(/Fila 5/)).toHaveTextContent(/La fecha no es válida/);
  });

  it("si el archivo se rechaza entero, dice por qué", async () => {
    const api = new ApiFalsa();
    api.informeTrasSubir = { estado: "RECHAZADA", motivoRechazo: "El archivo tiene más de 500 filas." };
    preparar(api);

    await importar();

    expect(await screen.findByRole("alert")).toHaveTextContent("El archivo tiene más de 500 filas.");
  });

  it("un archivo de más de 1 MB no se envía", async () => {
    const { api } = preparar();

    await importar(new Blob(["x".repeat(1024 * 1024 + 1)]), "grande.csv");

    expect(await screen.findByRole("alert")).toHaveTextContent(/1 MB/);
    expect(api.peticiones).toHaveLength(0);
  });

  it("la cuarta importación del día lo explica", async () => {
    const api = new ApiFalsa();
    for (const id of ["a", "b", "c"]) api.importaciones.set(id, vacia(id));
    preparar(api);

    await importar();

    expect(await screen.findByRole("alert")).toHaveTextContent(/3 importaciones de hoy/);
  });

  it("si S3 rechaza la subida, lo dice", async () => {
    const api = new ApiFalsa();
    api.preparar("POST", /^\/$/, () => new Response("<Error/>", { status: 403 }));
    preparar(api);

    await importar();

    expect(await screen.findByRole("alert")).toHaveTextContent(/No se ha podido subir el archivo/);
  });
});

function vacia(id: string) {
  return {
    id,
    estado: "COMPLETADA" as const,
    creadaEn: "2026-12-07T09:00:00Z",
    filasTotales: 0,
    nuevas: 0,
    yaImportadas: 0,
    posiblesDuplicadas: [],
    errores: [],
    motivoRechazo: null,
  };
}

