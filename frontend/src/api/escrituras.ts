// Escrituras con bloqueo optimista y reintentos, comunes a todos los recursos (ADR 0009).
//
// Un reintento tras un fallo de red puede encontrarse su propia escritura ya aplicada:
// - PUT: la versión ya no es la esperada → 412. Se relee con GET y, si lo guardado es lo que
//   se mandó en la versión siguiente, era nuestra edición: no es un conflicto.
// - DELETE: ya no existe → 404. Tras un reintento, es nuestro borrado.
// En el primer intento, un 412 o un 404 sí son lo que dicen (otro dispositivo, o no existe).

import { ErrorDeApi } from "./errores";
import { conReintentosDeRed, type Esperar } from "./reintentos";

/** Lo que devuelve openapi-fetch: datos o error, y la respuesta HTTP. */
export interface Resultado<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

export function datosOError<T>({ data, error, response }: Resultado<T>): T {
  if (data === undefined || error !== undefined) {
    throw ErrorDeApi.desde(response.status, error);
  }
  return data;
}

export interface OpcionesEscritura {
  esperar?: Esperar;
}

export async function editarConRelectura<T extends { version: number }>(
  enviar: () => Promise<Resultado<T>>,
  releer: () => Promise<Resultado<T>>,
  esLoEnviado: (guardado: T) => boolean,
  versionEsperada: number,
  opciones: OpcionesEscritura = {},
): Promise<T> {
  const { valor, intento } = await conReintentosDeRed(enviar, opciones);
  if (valor.response.status === 412 && intento > 1) {
    const guardado = datosOError(await releer());
    if (guardado.version === versionEsperada + 1 && esLoEnviado(guardado)) {
      return guardado;
    }
  }
  return datosOError(valor);
}

export async function eliminarConReintentos(
  enviar: () => Promise<{ error?: unknown; response: Response }>,
  opciones: OpcionesEscritura = {},
): Promise<void> {
  const { valor, intento } = await conReintentosDeRed(enviar, opciones);
  if (valor.response.status === 204 || (valor.response.status === 404 && intento > 1)) {
    return;
  }
  throw ErrorDeApi.desde(valor.response.status, valor.error);
}

/** Texto como lo guarda la API (sin espacios a los lados; en blanco es null), para comparar. */
export function textoNormalizado(texto: string | null | undefined): string | null {
  const limpio = texto?.trim() ?? "";
  return limpio === "" ? null : limpio;
}
