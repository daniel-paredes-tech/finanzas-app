// Puerto de autenticación: lo que las pantallas necesitan de la identidad (ADR 0011).
// Las pantallas dependen de esta interfaz, no de Amplify: se prueban con un servicio falso y
// cambiar de proveedor sería escribir otro adaptador (como los puertos del backend).

/** Hacia dónde sigue el inicio de sesión tras cada paso. */
export type PasoDeEntrada =
  | { tipo: "dentro" }
  // Primera entrada de una cuenta creada por el administrador (contraseña temporal).
  | { tipo: "nueva-contrasena" }
  // Cuenta con el MFA activado: falta el código de la app de autenticación.
  | { tipo: "codigo-totp" }
  // Un reto que esta web no atiende (no debería ocurrir con la configuración del pool).
  | { tipo: "no-admitido"; paso: string };

export interface Usuario {
  email: string;
}

export interface ConfiguracionTotp {
  /** La clave secreta, para escribirla a mano en la app de autenticación. */
  secreto: string;
  /** otpauth://...: en el móvil, abre la app de autenticación con la cuenta ya rellena. */
  uri: string;
}

export interface ServicioAuth {
  usuarioActual(): Promise<Usuario | null>;
  iniciarSesion(email: string, contrasena: string): Promise<PasoDeEntrada>;
  fijarContrasenaNueva(contrasena: string): Promise<PasoDeEntrada>;
  confirmarCodigo(codigo: string): Promise<PasoDeEntrada>;
  cerrarSesion(): Promise<void>;
  /** El access token vigente (lo renueva si hace falta), o null sin sesión. */
  accessToken(): Promise<string | null>;
  mfaActivado(): Promise<boolean>;
  prepararTotp(cuenta: string): Promise<ConfiguracionTotp>;
  /** Verifica el primer código y deja el TOTP como MFA de la cuenta. */
  activarTotp(codigo: string): Promise<void>;
  /**
   * "He olvidado mi contraseña": Cognito manda un código al email verificado. Con
   * PreventUserExistenceErrors responde igual exista o no la cuenta (no revela emails).
   */
  pedirCodigoDeRecuperacion(email: string): Promise<void>;
  /** Fija la contraseña nueva con el código recibido por email. */
  recuperarContrasena(email: string, codigo: string, contrasena: string): Promise<void>;
  /**
   * Registro con el código de invitación (ADR 0030). El código viaja como `validationData`: lo
   * comprueba el trigger de Cognito y no se guarda en la cuenta. Después Cognito manda un
   * código de 6 cifras al email.
   */
  registrar(email: string, contrasena: string, codigoInvitacion: string): Promise<void>;
  /** Confirma el email con el código de 6 cifras. Después ya se puede entrar. */
  confirmarRegistro(email: string, codigo: string): Promise<void>;
  reenviarCodigoDeRegistro(email: string): Promise<void>;
}
