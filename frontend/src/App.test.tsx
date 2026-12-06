// La aplicación completa con un servicio de autenticación falso y una API falsa en memoria.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "./api/cliente";
import { App } from "./App";
import { ApiFalsa } from "./pruebas/apiFalsa";
import { crearFetchFalso, respuestaJson } from "./pruebas/fetchFalso";
import { crearServicioAuthFalso } from "./pruebas/servicioAuthFalso";

const HOY = () => new Date(2026, 11, 7, 10, 0);

function preparar(fetch: typeof globalThis.fetch) {
  const servicio = crearServicioAuthFalso();
  const cliente = crearClienteApi({
    baseUrl: "https://api.ejemplo",
    obtenerToken: () => servicio.accessToken(),
    fetch,
  });
  return { servicio, cliente };
}

describe("App", () => {
  it("sin sesión, pide entrar; al entrar, carga plantillas y mes con el token", async () => {
    const api = new ApiFalsa();
    const { servicio, cliente } = preparar(api.fetch);
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();

    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    await userEvent.type(screen.getByLabelText("Email"), "yo@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña", { selector: "input" }), "Clave123");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("heading", { name: "Registrar con un toque" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Nuevo movimiento" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Movimientos de diciembre de 2026" })).toBeInTheDocument();
    // Plantillas y mes para el registro (último método usado), y el mes para la lista.
    expect(api.peticiones.map((p) => `${p.metodo} ${p.ruta}`).sort()).toEqual([
      "GET /v1/plantillas",
      "GET /v1/transacciones?mes=2026-12",
      "GET /v1/transacciones?mes=2026-12",
    ]);
    expect(api.peticiones.every((p) => p.cabeceras.get("authorization") === "Bearer token-de-prueba")).toBe(true);
  });

  it("con la sesión caducada, lo dice", async () => {
    const noAutorizado = () => respuestaJson(401, { message: "Unauthorized" });
    const falso = crearFetchFalso(noAutorizado(), noAutorizado(), noAutorizado());
    const { servicio, cliente } = preparar(falso.fetch);
    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);

    const alertas = await screen.findAllByRole("alert");
    expect(alertas.every((a) => a.textContent.includes("Tu sesión ha caducado"))).toBe(true);
  });

  it("va a Plantillas y a Mi cuenta, y sale", async () => {
    const { servicio, cliente } = preparar(new ApiFalsa().fetch);
    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);

    await userEvent.click(await screen.findByRole("button", { name: "Plantillas" }));
    expect(screen.getByRole("heading", { name: "Plantillas" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Plantillas" })).toHaveAttribute("aria-current", "page");

    await userEvent.click(screen.getByRole("button", { name: "Mi cuenta" }));
    expect(screen.getByRole("heading", { name: "Mi cuenta" })).toBeInTheDocument();
    expect(screen.getByText("yo@example.com")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Salir" }));
    expect(servicio.cerrarSesion).toHaveBeenCalledOnce();
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();
  });
});
