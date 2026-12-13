// Mensajes en español para los errores de Cognito (Amplify los lanza con su `name`).
// Nunca se muestra el mensaje original: va en inglés y a veces da detalles que no hacen falta.

const MENSAJES: Record<string, string> = {
  // Con PreventUserExistenceErrors, Cognito no dice si el email existe: un solo mensaje.
  NotAuthorizedException: "Email o contraseña incorrectos.",
  UserNotFoundException: "Email o contraseña incorrectos.",
  InvalidPasswordException:
    "La contraseña debe tener al menos 8 caracteres, con mayúscula, minúscula y número.",
  CodeMismatchException: "El código no es correcto. Prueba con el que muestra ahora la app.",
  EnableSoftwareTokenMFAException: "El código no es correcto. Prueba con el que muestra ahora la app.",
  ExpiredCodeException: "El código ha caducado. Prueba con el siguiente.",
  LimitExceededException: "Demasiados intentos. Espera unos minutos.",
  TooManyRequestsException: "Demasiados intentos. Espera unos minutos.",
  TooManyFailedAttemptsException: "Demasiados intentos. Espera unos minutos.",
  PasswordResetRequiredException: "Tienes que restablecer la contraseña. Habla con quien te dio acceso.",
  UserNotConfirmedException:
    "Falta confirmar tu email. Ve a «Crear una cuenta» y pulsa «Ya tengo el código del email».",
  NetworkError: "No hay conexión. Comprueba la red y vuelve a intentarlo.",
  // Registro (ADR 0030).
  UsernameExistsException: "Ya hay una cuenta con ese email. Entra o recupera la contraseña.",
  InvalidParameterException: "Revisa el email: no parece válido.",
};

// Los únicos mensajes del trigger de registro que se enseñan tal cual: son los nuestros
// (backend/plataforma/alta/dominio/errores.py). Cualquier otro, el genérico.
export const MENSAJES_DEL_REGISTRO = [
  "El código de invitación no es válido.",
  "Ahora mismo no quedan plazas. Habla con quien te invitó.",
  "El registro no está disponible. Habla con quien te invitó.",
];

export const MENSAJE_GENERICO = "No se ha podido completar. Vuelve a intentarlo.";

export function mensajeDeError(error: unknown): string {
  const nombre = error instanceof Error ? error.name : "";
  if (error instanceof Error && nombre === "UserLambdaValidationException") {
    return MENSAJES_DEL_REGISTRO.find((m) => error.message.includes(m)) ?? MENSAJE_GENERICO;
  }
  return MENSAJES[nombre] ?? MENSAJE_GENERICO;
}
