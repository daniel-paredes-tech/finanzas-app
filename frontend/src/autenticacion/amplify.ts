// Adaptador del puerto ServicioAuth con Amplify (solo Auth, sin Amplify Hosting) y el cliente
// público `finanzas-web` del User Pool, con SRP: la contraseña no viaja (ADR 0011).
//
// Tokens en sessionStorage (ADR 0013): mueren al cerrar la pestaña. Amplify usa localStorage
// por defecto, donde un XSS los encontraría también días después.

import { Amplify } from "aws-amplify";
import {
  confirmResetPassword,
  confirmSignIn,
  fetchAuthSession,
  fetchMFAPreference,
  getCurrentUser,
  resetPassword,
  setUpTOTP,
  signIn,
  signOut,
  updateMFAPreference,
  verifyTOTPSetup,
} from "aws-amplify/auth";
import { cognitoUserPoolsTokenProvider } from "aws-amplify/auth/cognito";
import { sessionStorage as almacenDeSesion } from "aws-amplify/utils";

import type { Configuracion } from "../configuracion";
import type { PasoDeEntrada, ServicioAuth } from "./servicio";

const NOMBRE_EN_LA_APP_DE_AUTENTICACION = "finanzas-app";

export function configurarAmplify({ userPoolId, clienteId }: Configuracion): void {
  Amplify.configure({ Auth: { Cognito: { userPoolId, userPoolClientId: clienteId } } });
  cognitoUserPoolsTokenProvider.setKeyValueStorage(almacenDeSesion);
}

export function pasoDesdeAmplify(paso: string): PasoDeEntrada {
  switch (paso) {
    case "DONE":
      return { tipo: "dentro" };
    case "CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED":
      return { tipo: "nueva-contrasena" };
    case "CONFIRM_SIGN_IN_WITH_TOTP_CODE":
      return { tipo: "codigo-totp" };
    default:
      return { tipo: "no-admitido", paso };
  }
}

export const servicioAmplify: ServicioAuth = {
  async usuarioActual() {
    try {
      const usuario = await getCurrentUser();
      return { email: usuario.signInDetails?.loginId ?? usuario.username };
    } catch {
      return null; // sin sesión (o caducada)
    }
  },

  async iniciarSesion(email, contrasena) {
    const { nextStep } = await signIn({ username: email.trim(), password: contrasena });
    return pasoDesdeAmplify(nextStep.signInStep);
  },

  async fijarContrasenaNueva(contrasena) {
    const { nextStep } = await confirmSignIn({ challengeResponse: contrasena });
    return pasoDesdeAmplify(nextStep.signInStep);
  },

  async confirmarCodigo(codigo) {
    const { nextStep } = await confirmSignIn({ challengeResponse: codigo.trim() });
    return pasoDesdeAmplify(nextStep.signInStep);
  },

  async cerrarSesion() {
    // Global: revoca también el refresh token en Cognito, no solo lo borra de este navegador.
    await signOut({ global: true });
  },

  async accessToken() {
    const { tokens } = await fetchAuthSession();
    return tokens?.accessToken.toString() ?? null;
  },

  async mfaActivado() {
    const { enabled } = await fetchMFAPreference();
    return enabled?.includes("TOTP") ?? false;
  },

  async prepararTotp(cuenta) {
    const detalles = await setUpTOTP();
    return {
      secreto: detalles.sharedSecret,
      uri: detalles.getSetupUri(NOMBRE_EN_LA_APP_DE_AUTENTICACION, cuenta).toString(),
    };
  },

  async activarTotp(codigo) {
    await verifyTOTPSetup({ code: codigo.trim() });
    await updateMFAPreference({ totp: "PREFERRED" });
  },

  async pedirCodigoDeRecuperacion(email) {
    await resetPassword({ username: email.trim() });
  },

  async recuperarContrasena(email, codigo, contrasena) {
    await confirmResetPassword({ username: email.trim(), confirmationCode: codigo.trim(), newPassword: contrasena });
  },
};
