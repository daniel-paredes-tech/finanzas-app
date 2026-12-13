// Un ServicioAuth falso para probar las pantallas sin Amplify ni Cognito. Cada método es un
// vi.fn: el test decide qué devuelve y comprueba con qué se llamó.
import { type Mock, vi } from "vitest";

import type { ServicioAuth } from "../autenticacion/servicio";

export type ServicioAuthFalso = { [K in keyof ServicioAuth]: Mock<ServicioAuth[K]> };

export function crearServicioAuthFalso(): ServicioAuthFalso {
  return {
    usuarioActual: vi.fn<ServicioAuth["usuarioActual"]>().mockResolvedValue(null),
    iniciarSesion: vi.fn<ServicioAuth["iniciarSesion"]>().mockResolvedValue({ tipo: "dentro" }),
    fijarContrasenaNueva: vi.fn<ServicioAuth["fijarContrasenaNueva"]>().mockResolvedValue({ tipo: "dentro" }),
    confirmarCodigo: vi.fn<ServicioAuth["confirmarCodigo"]>().mockResolvedValue({ tipo: "dentro" }),
    cerrarSesion: vi.fn<ServicioAuth["cerrarSesion"]>().mockResolvedValue(undefined),
    accessToken: vi.fn<ServicioAuth["accessToken"]>().mockResolvedValue("token-de-prueba"),
    mfaActivado: vi.fn<ServicioAuth["mfaActivado"]>().mockResolvedValue(false),
    prepararTotp: vi.fn<ServicioAuth["prepararTotp"]>().mockResolvedValue({
      secreto: "ABCDEFGHIJKLMNOP",
      uri: "otpauth://totp/finanzas-app:yo?secret=ABCDEFGHIJKLMNOP",
    }),
    activarTotp: vi.fn<ServicioAuth["activarTotp"]>().mockResolvedValue(undefined),
    pedirCodigoDeRecuperacion: vi.fn<ServicioAuth["pedirCodigoDeRecuperacion"]>().mockResolvedValue(undefined),
    recuperarContrasena: vi.fn<ServicioAuth["recuperarContrasena"]>().mockResolvedValue(undefined),
    registrar: vi.fn<ServicioAuth["registrar"]>().mockResolvedValue(undefined),
    confirmarRegistro: vi.fn<ServicioAuth["confirmarRegistro"]>().mockResolvedValue(undefined),
    reenviarCodigoDeRegistro: vi.fn<ServicioAuth["reenviarCodigoDeRegistro"]>().mockResolvedValue(undefined),
  };
}
