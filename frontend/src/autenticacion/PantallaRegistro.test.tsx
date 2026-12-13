// Crear una cuenta con el código de invitación (ADR 0030), desde la pantalla de entrada.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { crearServicioAuthFalso } from "../pruebas/servicioAuthFalso";
import { PantallaEntrada } from "./PantallaEntrada";

function errorDeCognito(nombre: string, mensaje = "mensaje en inglés"): Error {
  const error = new Error(mensaje);
  error.name = nombre;
  return error;
}

async function irARegistro() {
  await userEvent.click(screen.getByRole("button", { name: /Crear una con tu código de invitación/ }));
}

async function rellenar({ aceptar = true } = {}) {
  await userEvent.type(screen.getByLabelText("Email"), " yo@example.com ");
  await userEvent.type(screen.getByLabelText("Contraseña"), "Clave2026x");
  await userEvent.type(screen.getByLabelText("Código de invitación"), "pino-azul-rio-42");
  if (aceptar) await userEvent.click(screen.getByLabelText("He leído cómo se tratan mis datos"));
  await userEvent.click(screen.getByRole("button", { name: "Crear la cuenta" }));
}

describe("crear una cuenta", () => {
  it("registra con el código, confirma el email y vuelve a la entrada con un aviso", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    expect(screen.getByRole("heading", { name: "Tus datos" })).toBeInTheDocument();
    await rellenar();
    expect(servicio.registrar).toHaveBeenCalledWith("yo@example.com", "Clave2026x", "pino-azul-rio-42");

    const codigo = screen.getByLabelText("Código del email");
    expect(codigo).toHaveAttribute("autocomplete", "one-time-code");
    expect(codigo).toHaveValue("");
    await userEvent.type(codigo, "123456");
    await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));

    expect(servicio.confirmarRegistro).toHaveBeenCalledWith("yo@example.com", "123456");
    expect(await screen.findByText(/Cuenta creada. Ya puedes entrar/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Entrar" })).toBeInTheDocument();
  });

  it("sin aceptar la nota de privacidad no se envía", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    await rellenar({ aceptar: false });

    expect(servicio.registrar).not.toHaveBeenCalled();
  });

  it.each([
    ["El código de invitación no es válido."],
    ["Ahora mismo no quedan plazas. Habla con quien te invitó."],
  ])("muestra el motivo del rechazo del trigger: %s", async (motivo) => {
    const servicio = crearServicioAuthFalso();
    servicio.registrar.mockRejectedValue(
      errorDeCognito("UserLambdaValidationException", `PreSignUp failed with error ${motivo}.`),
    );
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    await rellenar();

    expect(await screen.findByRole("alert")).toHaveTextContent(motivo);
  });

  it("un mensaje del trigger que no es nuestro no se enseña", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.registrar.mockRejectedValue(
      errorDeCognito("UserLambdaValidationException", "PreSignUp failed with error Task timed out."),
    );
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    await rellenar();

    expect(await screen.findByRole("alert")).not.toHaveTextContent(/timed out/);
  });

  it("un código del email mal escrito da un mensaje del email, no de la app de autenticación", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.confirmarRegistro.mockRejectedValue(errorDeCognito("CodeMismatchException"));
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    await rellenar();
    await userEvent.type(screen.getByLabelText("Código del email"), "000000");
    await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Copia el del último email");
  });

  it("reenvía el código", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    await rellenar();
    await userEvent.click(screen.getByRole("button", { name: "Reenviar el código" }));

    expect(servicio.reenviarCodigoDeRegistro).toHaveBeenCalledWith("yo@example.com");
    expect(await screen.findByText("Te hemos enviado otro código.")).toBeInTheDocument();
  });

  it("quien vuelve otro día confirma con su email y el código", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    await userEvent.click(screen.getByRole("button", { name: "Ya tengo el código del email" }));
    await userEvent.type(screen.getByLabelText("Email"), "yo@example.com");
    await userEvent.type(screen.getByLabelText("Código del email"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));

    expect(servicio.confirmarRegistro).toHaveBeenCalledWith("yo@example.com", "123456");
    expect(servicio.registrar).not.toHaveBeenCalled();
  });

  it("quien vuelve otro día puede pedir otro código con el email que escribe", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaEntrada servicio={servicio} alEntrar={vi.fn()} />);

    await irARegistro();
    await userEvent.click(screen.getByRole("button", { name: "Ya tengo el código del email" }));
    await userEvent.click(screen.getByRole("button", { name: "Reenviar el código" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Escribe tu email");
    expect(servicio.reenviarCodigoDeRegistro).not.toHaveBeenCalled();

    await userEvent.type(screen.getByLabelText("Email"), " yo@example.com ");
    await userEvent.click(screen.getByRole("button", { name: "Reenviar el código" }));

    expect(servicio.reenviarCodigoDeRegistro).toHaveBeenCalledWith("yo@example.com");
  });

  it("la nota de privacidad no promete que nadie más pueda ver los datos", async () => {
    render(<PantallaEntrada servicio={crearServicioAuthFalso()} alEntrar={vi.fn()} />);

    await irARegistro();

    expect(screen.getByText(/como administrador podría acceder a ellos/)).toBeInTheDocument();
    expect(screen.getByText(/IA de AWS en la Unión Europea/)).toBeInTheDocument();
  });
});
