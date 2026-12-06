// Tests del adaptador de Amplify, con aws-amplify sustituido por funciones falsas: comprueban
// la traducción de pasos y llamadas, no a Cognito (eso lo prueba la prueba de extremo a extremo).
import { beforeEach, describe, expect, it, vi } from "vitest";

const auth = vi.hoisted(() => ({
  confirmResetPassword: vi.fn(),
  confirmSignIn: vi.fn(),
  fetchAuthSession: vi.fn(),
  fetchMFAPreference: vi.fn(),
  getCurrentUser: vi.fn(),
  resetPassword: vi.fn(),
  setUpTOTP: vi.fn(),
  signIn: vi.fn(),
  signOut: vi.fn(),
  updateMFAPreference: vi.fn(),
  verifyTOTPSetup: vi.fn(),
}));
const configure = vi.hoisted(() => vi.fn());
const setKeyValueStorage = vi.hoisted(() => vi.fn());

vi.mock("aws-amplify/auth", () => auth);
vi.mock("aws-amplify", () => ({ Amplify: { configure } }));
vi.mock("aws-amplify/auth/cognito", () => ({ cognitoUserPoolsTokenProvider: { setKeyValueStorage } }));

const { configurarAmplify, pasoDesdeAmplify, servicioAmplify } = await import("./amplify");
const { sessionStorage: almacenDeSesion } = await import("aws-amplify/utils");

beforeEach(() => {
  vi.clearAllMocks();
});

describe("configurarAmplify", () => {
  it("solo Auth, con el pool y el cliente, y los tokens en sessionStorage (ADR 0013)", () => {
    configurarAmplify({ apiUrl: "https://api", userPoolId: "eu-south-2_X", clienteId: "abc" });

    expect(configure).toHaveBeenCalledWith({
      Auth: { Cognito: { userPoolId: "eu-south-2_X", userPoolClientId: "abc" } },
    });
    expect(setKeyValueStorage).toHaveBeenCalledWith(almacenDeSesion);
  });
});

describe("pasoDesdeAmplify", () => {
  it.each([
    ["DONE", { tipo: "dentro" }],
    ["CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED", { tipo: "nueva-contrasena" }],
    ["CONFIRM_SIGN_IN_WITH_TOTP_CODE", { tipo: "codigo-totp" }],
    ["CONFIRM_SIGN_IN_WITH_SMS_CODE", { tipo: "no-admitido", paso: "CONFIRM_SIGN_IN_WITH_SMS_CODE" }],
  ])("%s", (paso, esperado) => {
    expect(pasoDesdeAmplify(paso)).toEqual(esperado);
  });
});

describe("servicioAmplify", () => {
  it("inicia sesión con el email sin espacios (SRP por defecto)", async () => {
    auth.signIn.mockResolvedValue({ nextStep: { signInStep: "CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED" } });

    await expect(servicioAmplify.iniciarSesion(" yo@example.com ", "Clave123")).resolves.toEqual({
      tipo: "nueva-contrasena",
    });
    expect(auth.signIn).toHaveBeenCalledWith({ username: "yo@example.com", password: "Clave123" });
  });

  it("sin sesión, no hay usuario actual", async () => {
    auth.getCurrentUser.mockRejectedValue(new Error("UserUnAuthenticatedException"));

    await expect(servicioAmplify.usuarioActual()).resolves.toBeNull();
  });

  it("el access token, o null sin sesión", async () => {
    auth.fetchAuthSession.mockResolvedValueOnce({ tokens: { accessToken: { toString: () => "jwt" } } });
    auth.fetchAuthSession.mockResolvedValueOnce({});

    await expect(servicioAmplify.accessToken()).resolves.toBe("jwt");
    await expect(servicioAmplify.accessToken()).resolves.toBeNull();
  });

  it("cerrar sesión es global (revoca el refresh token)", async () => {
    await servicioAmplify.cerrarSesion();

    expect(auth.signOut).toHaveBeenCalledWith({ global: true });
  });

  it("activar el TOTP verifica el código y lo deja como preferido", async () => {
    await servicioAmplify.activarTotp(" 123456 ");

    expect(auth.verifyTOTPSetup).toHaveBeenCalledWith({ code: "123456" });
    expect(auth.updateMFAPreference).toHaveBeenCalledWith({ totp: "PREFERRED" });
  });

  it("prepara el TOTP con la clave y el enlace otpauth", async () => {
    auth.setUpTOTP.mockResolvedValue({
      sharedSecret: "SECRETO",
      getSetupUri: (app: string, cuenta: string) => new URL(`otpauth://totp/${app}:${cuenta}?secret=SECRETO`),
    });

    await expect(servicioAmplify.prepararTotp("yo@example.com")).resolves.toEqual({
      secreto: "SECRETO",
      uri: "otpauth://totp/finanzas-app:yo@example.com?secret=SECRETO",
    });
  });

  it("recuperar la contraseña: pide el código y lo confirma, con el email sin espacios", async () => {
    await servicioAmplify.pedirCodigoDeRecuperacion(" yo@example.com ");
    await servicioAmplify.recuperarContrasena(" yo@example.com ", " 123456 ", "Nueva2026x");

    expect(auth.resetPassword).toHaveBeenCalledWith({ username: "yo@example.com" });
    expect(auth.confirmResetPassword).toHaveBeenCalledWith({
      username: "yo@example.com",
      confirmationCode: "123456",
      newPassword: "Nueva2026x",
    });
  });

  it("sabe si el MFA está activado", async () => {
    auth.fetchMFAPreference.mockResolvedValueOnce({ enabled: ["TOTP"] });
    auth.fetchMFAPreference.mockResolvedValueOnce({});

    await expect(servicioAmplify.mfaActivado()).resolves.toBe(true);
    await expect(servicioAmplify.mfaActivado()).resolves.toBe(false);
  });
});
