import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { crearServicioAuthFalso } from "../pruebas/servicioAuthFalso";
import { PantallaCuenta } from "./PantallaCuenta";

describe("PantallaCuenta", () => {
  it("con el MFA ya activado, lo dice", async () => {
    const servicio = crearServicioAuthFalso();
    servicio.mfaActivado.mockResolvedValue(true);
    render(<PantallaCuenta servicio={servicio} email="yo@example.com" />);

    expect(await screen.findByText(/Activada/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Activar" })).not.toBeInTheDocument();
  });

  it("activa el MFA: clave agrupada, enlace otpauth y primer código", async () => {
    const servicio = crearServicioAuthFalso();
    render(<PantallaCuenta servicio={servicio} email="yo@example.com" />);

    await userEvent.click(await screen.findByRole("button", { name: "Activar" }));
    expect(servicio.prepararTotp).toHaveBeenCalledWith("yo@example.com");
    expect(screen.getByText("ABCD EFGH IJKL MNOP")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir en la app de autenticación" })).toHaveAttribute(
      "href",
      "otpauth://totp/finanzas-app:yo?secret=ABCDEFGHIJKLMNOP",
    );

    await userEvent.type(screen.getByLabelText("Código que muestra la app"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Activar" }));

    expect(servicio.activarTotp).toHaveBeenCalledWith("123456");
    expect(await screen.findByText(/Activada/)).toBeInTheDocument();
  });

  it("un código incorrecto se explica y deja reintentar", async () => {
    const servicio = crearServicioAuthFalso();
    const error = new Error("Code mismatch");
    error.name = "EnableSoftwareTokenMFAException";
    servicio.activarTotp.mockRejectedValueOnce(error);
    render(<PantallaCuenta servicio={servicio} email="yo@example.com" />);

    await userEvent.click(await screen.findByRole("button", { name: "Activar" }));
    await userEvent.type(screen.getByLabelText("Código que muestra la app"), "000000");
    await userEvent.click(screen.getByRole("button", { name: "Activar" }));

    expect(screen.getByRole("alert")).toHaveTextContent("El código no es correcto");
    expect(screen.getByLabelText("Código que muestra la app")).toBeInTheDocument();
  });
});
