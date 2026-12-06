// "He olvidado mi contraseña", desde la pantalla de entrada, con un servicio falso.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { crearServicioAuthFalso } from "../pruebas/servicioAuthFalso";
import { PantallaEntrada } from "./PantallaEntrada";

function errorDeCognito(nombre: string): Error {
  const error = new Error("mensaje en inglés");
  error.name = nombre;
  return error;
}

async function irARecuperar() {
  await userEvent.click(screen.getByRole("button", { name: "¿Has olvidado tu contraseña?" }));
}

async function pedirCodigo(email = " yo@example.com ") {
  await userEvent.type(screen.getByLabelText("Email"), email);
  await userEvent.click(screen.getByRole("button", { name: "Enviar código" }));
}

describe("recuperar la contraseña", () => {
  it("pide el código, fija la contraseña nueva y vuelve a la entrada con un aviso", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARecuperar();
    await pedirCodigo();
    expect(servicio.pedirCodigoDeRecuperacion).toHaveBeenCalledWith("yo@example.com");
    // No dice si la cuenta existe (PreventUserExistenceErrors).
    expect(screen.getByRole("status")).toHaveTextContent("Si ese email tiene cuenta");

    const codigo = screen.getByLabelText("Código del email");
    expect(codigo).toHaveAttribute("autocomplete", "one-time-code");
    expect(codigo).toHaveValue(""); // no hereda el email del formulario anterior
    await userEvent.type(codigo, "123456");
    await userEvent.type(screen.getByLabelText("Contraseña nueva"), "Nueva2026x");
    expect(screen.getByLabelText("Contraseña nueva")).toHaveAttribute("autocomplete", "new-password");
    await userEvent.click(screen.getByRole("button", { name: "Cambiar la contraseña" }));

    expect(servicio.recuperarContrasena).toHaveBeenCalledWith("yo@example.com", "123456", "Nueva2026x");
    expect(screen.getByRole("heading", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Contraseña cambiada. Entra con la nueva.");
  });

  it("un código incorrecto se explica y deja reintentar", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.recuperarContrasena.mockRejectedValueOnce(errorDeCognito("CodeMismatchException"));
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARecuperar();
    await pedirCodigo();
    await userEvent.type(screen.getByLabelText("Código del email"), "000000");
    await userEvent.type(screen.getByLabelText("Contraseña nueva"), "Nueva2026x");
    await userEvent.click(screen.getByRole("button", { name: "Cambiar la contraseña" }));

    expect(screen.getByRole("alert")).toHaveTextContent("El código no es correcto");
    expect(screen.getByLabelText("Código del email")).toBeInTheDocument();
  });

  it("demasiados intentos se explica", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.pedirCodigoDeRecuperacion.mockRejectedValueOnce(errorDeCognito("LimitExceededException"));
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARecuperar();
    await pedirCodigo();

    expect(screen.getByRole("alert")).toHaveTextContent("Demasiados intentos");
  });

  it("Volver lleva a la entrada sin cambiar nada", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARecuperar();
    await userEvent.click(screen.getByRole("button", { name: "Volver" }));

    expect(screen.getByRole("heading", { name: "Entrar" })).toBeInTheDocument();
    expect(servicio.pedirCodigoDeRecuperacion).not.toHaveBeenCalled();
  });
});
