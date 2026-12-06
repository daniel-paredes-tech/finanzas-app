import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { crearServicioAuthFalso } from "../pruebas/servicioAuthFalso";
import { PantallaEntrada } from "./PantallaEntrada";

function errorDeCognito(nombre: string): Error {
  const error = new Error("mensaje en inglés que no se muestra");
  error.name = nombre;
  return error;
}

async function entrar(email = "yo@example.com", contrasena = "Clave123") {
  await userEvent.type(screen.getByLabelText("Email"), email);
  await userEvent.type(screen.getByLabelText("Contraseña", { selector: "input" }), contrasena);
  await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
}

describe("PantallaEntrada", () => {
  it("entra con email y contraseña", async () => {
    const servicio = crearServicioAuthFalso();
    const alEntrar = vi.fn();
    render(<PantallaEntrada servicio={servicio} alEntrar={alEntrar} />);

    await entrar();

    expect(servicio.iniciarSesion).toHaveBeenCalledWith("yo@example.com", "Clave123");
    expect(alEntrar).toHaveBeenCalledOnce();
  });

  it("los campos ayudan al gestor de contraseñas", () => {
    render(<PantallaEntrada servicio={crearServicioAuthFalso()} alEntrar={vi.fn()} />);

    expect(screen.getByLabelText("Email")).toHaveAttribute("autocomplete", "username");
    expect(screen.getByLabelText("Contraseña", { selector: "input" })).toHaveAttribute("autocomplete", "current-password");
  });

  it("primera entrada: pide la contraseña nueva y entra", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.iniciarSesion.mockResolvedValue({ tipo: "nueva-contrasena" });
    const alEntrar = vi.fn();
    render(<PantallaEntrada servicio={servicio} alEntrar={alEntrar} />);

    await entrar("yo@example.com", "Temporal1");
    await userEvent.type(screen.getByLabelText("Contraseña nueva"), "Definitiva9");
    await userEvent.click(screen.getByRole("button", { name: "Guardar y entrar" }));

    expect(screen.getByLabelText("Contraseña nueva")).toHaveAttribute("autocomplete", "new-password");
    expect(servicio.fijarContrasenaNueva).toHaveBeenCalledWith("Definitiva9");
    expect(alEntrar).toHaveBeenCalledOnce();
  });

  it("la contraseña se puede mostrar y volver a ocultar", async () => {
    render(<PantallaEntrada servicio={crearServicioAuthFalso()} alEntrar={vi.fn()} />);
    const campo = screen.getByLabelText("Contraseña", { selector: "input" });
    const boton = screen.getByRole("button", { name: "Mostrar contraseña" });

    expect(campo).toHaveAttribute("type", "password"); // de partida, oculta
    expect(boton).toHaveAttribute("aria-pressed", "false");
    expect(boton).toHaveAttribute("aria-controls", campo.id);

    await userEvent.type(campo, "Clave123");
    await userEvent.click(boton);
    expect(campo).toHaveAttribute("type", "text");
    expect(campo).toHaveValue("Clave123"); // no se pierde lo escrito
    expect(boton).toHaveAttribute("aria-pressed", "true");
    expect(boton).toHaveTextContent("Ocultar");

    await userEvent.click(boton);
    expect(campo).toHaveAttribute("type", "password");
  });

  it("la contraseña nueva también se puede mostrar, y no se pide dos veces", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.iniciarSesion.mockResolvedValue({ tipo: "nueva-contrasena" });
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await entrar();
    await userEvent.click(screen.getByRole("button", { name: "Mostrar contraseña" }));

    expect(screen.getByLabelText("Contraseña nueva")).toHaveAttribute("type", "text");
    expect(screen.queryByLabelText("Repítela")).not.toBeInTheDocument();
  });

  it("con MFA: pide el código de la app y entra", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.iniciarSesion.mockResolvedValue({ tipo: "codigo-totp" });
    const alEntrar = vi.fn();
    render(<PantallaEntrada servicio={servicio} alEntrar={alEntrar} />);

    await entrar();
    const codigo = screen.getByLabelText("Código");
    await userEvent.type(codigo, "123456");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(codigo).toHaveAttribute("autocomplete", "one-time-code");
    expect(codigo).toHaveAttribute("inputmode", "numeric");
    expect(servicio.confirmarCodigo).toHaveBeenCalledWith("123456");
    expect(alEntrar).toHaveBeenCalledOnce();
  });

  it("un error de Cognito se muestra en español, sin el mensaje original", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.iniciarSesion.mockRejectedValue(errorDeCognito("NotAuthorizedException"));
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await entrar();

    expect(screen.getByRole("alert")).toHaveTextContent("Email o contraseña incorrectos.");
    expect(screen.queryByText(/inglés/)).not.toBeInTheDocument();
  });

  it("un reto que la web no atiende no deja entrar", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.iniciarSesion.mockResolvedValue({ tipo: "no-admitido", paso: "CONFIRM_SIGN_IN_WITH_SMS_CODE" });
    const alEntrar = vi.fn();
    render(<PantallaEntrada servicio={servicio} alEntrar={alEntrar} />);

    await entrar();

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(alEntrar).not.toHaveBeenCalled();
  });

  it("mientras envía, el botón está desactivado y un segundo envío no repite la petición", async () => {
    let terminar = (): void => undefined;
    const servicio = crearServicioAuthFalso();
    servicio.iniciarSesion.mockReturnValue(
      new Promise((resolver) => {
        terminar = () => {
          resolver({ tipo: "dentro" });
        };
      }),
    );
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await entrar();
    expect(screen.getByRole("button", { name: "Entrando…" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Contraseña", { selector: "input" }), "{Enter}");
    terminar();

    expect(servicio.iniciarSesion).toHaveBeenCalledOnce();
  });
});
