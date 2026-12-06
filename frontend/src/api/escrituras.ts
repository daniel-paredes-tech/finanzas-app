// Escrituras con bloqueo optimista y reintentos, comunes a todos los recursos (ADR 0009).
//
// Un reintento tras un fallo de red puede encontrarse su propia escritura ya aplicada:
// - PUT: la versión ya no es la esperada → 412. Se relee con GET y, si lo guardado es lo que
//   se mandó en la versión siguiente, era nuestra edición: no es un conflicto.
// - DELETE: ya no existe → 404. Tras un reintento, es nuestro borrado.
// En el primer intento, un 412 o un 404 sí son lo que dicen (otro dispositivo, o no existe).

import { ErrorDeApi } from "./errores";
import { conReintentosDeRed, type Esperar, esperarDeVerdad } from "./reintentos";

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

/** Reintentos del 409 "peticion-en-curso" en un alta, tras el primer intento. */
const REINTENTOS_EN_CURSO = 2;

/**
 * Un alta (POST con Idempotency-Key): reintenta los fallos de red y, además, el 409
 * "peticion-en-curso", que llega cuando un reintento encuentra la primera petición aún
 * guardándose (p. ej. una Lambda que arranca en frío). Con la misma clave, la API devuelve al
 * final la respuesta de la primera: no duplica (revisión de arquitectura de la etapa 4, B1).
 */
export async function crearConReintentos<T>(
  enviar: () => Promise<Resultado<T>>,
  opciones: OpcionesEscritura = {},
): Promise<T> {
  const esperar = opciones.esperar ?? esperarDeVerdad;
  for (let vez = 0; ; vez++) {
    const { valor } = await conReintentosDeRed(enviar, opciones);
    const enCurso = valor.response.status === 409 && ErrorDeApi.desde(409, valor.error).tipo === "peticion-en-curso";
    if (!enCurso || vez >= REINTENTOS_EN_CURSO) {
      return datosOError(valor);
    }
    await esperar(1000 * 2 ** vez); // 1 s, 2 s
  }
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

/**
 * ¿Las etiquetas guardadas son las enviadas? Se normalizan como la API (NFC, minúsculas, sin "#"
 * inicial, espacios como guiones) solo para comparar. Si la API las normalizara de otra forma,
 * no coinciden y se trata como conflicto: mejor un aviso de más (revisión de la etapa 4, R6).
 */
export function mismasEtiquetas(guardadas: readonly string[], enviadas: readonly string[]): boolean {
  const normalizar = (e: string) =>
    e.normalize("NFC").trim().toLowerCase().replace(/^#/, "").trim().replace(/\s+/g, "-");
  const esperadas = new Set(enviadas.map(normalizar));
  return guardadas.length === esperadas.size && guardadas.every((e) => esperadas.has(e));
}

/** Texto como lo guarda la API (sin espacios a los lados; en blanco es null), para comparar. */
export function textoNormalizado(texto: string | null | undefined): string | null {
  const limpio = texto?.trim() ?? "";
  return limpio === "" ? null : limpio;
}
