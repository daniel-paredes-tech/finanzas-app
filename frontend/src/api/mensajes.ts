// Mensajes en español para los errores de la API (ErrorDeApi) y de red.

import { ErrorDeApi, esErrorDeRed } from "./errores";

export function mensajeDeErrorDeApi(error: unknown): string {
  if (esErrorDeRed(error)) {
    return "No hay conexión con el servidor. Comprueba la red y vuelve a intentarlo.";
  }
  if (!(error instanceof ErrorDeApi)) {
    return "Algo ha fallado. Vuelve a intentarlo.";
  }
  if (error.status === 401) return "Tu sesión ha caducado. Vuelve a entrar.";
  // ADR 0019: el cupo diario se renueva al cambiar el día; el throttling, en segundos.
  if (error.tipo === "cupo-agotado") {
    return "Has llegado al límite diario de operaciones. Vuelve a intentarlo mañana.";
  }
  if (error.status === 429) return "Demasiadas peticiones seguidas. Espera un momento.";
  switch (error.tipo) {
    case "validacion":
      return "Revisa los campos marcados.";
    case "version-distinta":
      return "Ha cambiado en otro dispositivo. La lista se ha actualizado: revísalo.";
    case "no-encontrada":
      return "Ya no existe (quizá se borró en otro dispositivo).";
    case "limite-alcanzado":
      return "Has llegado al máximo de 30 plantillas. Borra alguna para crear otra.";
    case "clave-de-idempotencia-reutilizada":
      return "Ya se había registrado (con otros datos). Revisa la lista antes de volver a intentarlo.";
    case "conflicto":
      return "Ya estaba registrado (seguramente se guardó tu intento anterior). Revisa la lista.";
    case "peticion-en-curso":
      return "Ya se estaba guardando. Espera un momento y comprueba la lista.";
    default:
      return "El servidor no ha podido completarlo. Vuelve a intentarlo.";
  }
}

/** Errores de validación de la API, por nombre de campo de la API (`importeCentimos`). */
export function erroresPorCampo(error: unknown): Map<string, string> {
  const errores = new Map<string, string>();
  if (error instanceof ErrorDeApi) {
    for (const { campo, mensaje } of error.errores) {
      const base = campo.replace(/\[\d+\]$/, ""); // etiquetas[2] → etiquetas
      if (!errores.has(base)) errores.set(base, mensaje);
    }
  }
  return errores;
}
