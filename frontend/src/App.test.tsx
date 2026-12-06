// La aplicación completa con un servicio de autenticación falso y la API con un fetch falso.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "./api/cliente";
import { App } from "./App";
import { crearFetchFalso, type Guion, respuestaJson } from "./pruebas/fetchFalso";
import { crearServicioAuthFalso } from "./pruebas/servicioAuthFalso";

const HOY = () => new Date(2026, 11, 7, 10, 0);

function preparar(...guion: Guion[]) {
  const servicio = crearServicioAuthFalso();
  const falso = crearFetchFalso(...guion);
  const cliente = crearClienteApi({
    baseUrl: "https://api.ejemplo",
    obtenerToken: () => servicio.accessToken(),
    fetch: falso.fetch,
  });
  return { servicio, cliente, peticiones: falso.peticiones };
}

const DOS_PLANTILLAS = respuestaJson(200, { plantillas: [{}, {}] });
const TRES_MOVIMIENTOS = respuestaJson(200, { mes: "2026-12", transacciones: [{}, {}, {}], truncado: false });

describe("App", () => {
  it("sin sesión, pide entrar; al entrar, carga el mes con el token", async () => {
    const { servicio, cliente, peticiones } = preparar(DOS_PLANTILLAS, TRES_MOVIMIENTOS);
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();

    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    await userEvent.type(screen.getByLabelText("Email"), "yo@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña"), "Clave123");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByText("3 movimientos en 2026-12 · 2 plantillas")).toBeInTheDocument();
    expect(peticiones.map((p) => p.url).sort()).toEqual([
      "https://api.ejemplo/v1/plantillas",
      "https://api.ejemplo/v1/transacciones?mes=2026-12",
    ]);
    expect(peticiones.every((p) => p.cabeceras.get("authorization") === "Bearer token-de-prueba")).toBe(true);
  });

  it("con la sesión caducada, lo dice", async () => {
    const caducada = respuestaJson(401, { message: "Unauthorized" });
    const { servicio, cliente } = preparar(caducada, respuestaJson(401, { message: "Unauthorized" }));
    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Tu sesión ha caducado");
  });

  it("va a Mi cuenta y sale", async () => {
    const { servicio, cliente } = preparar(DOS_PLANTILLAS, TRES_MOVIMIENTOS);
    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);

    await userEvent.click(await screen.findByRole("button", { name: "Mi cuenta" }));
    expect(screen.getByRole("heading", { name: "Mi cuenta" })).toBeInTheDocument();
    expect(screen.getByText("yo@example.com")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Salir" }));
    expect(servicio.cerrarSesion).toHaveBeenCalledOnce();
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();
  });
});
