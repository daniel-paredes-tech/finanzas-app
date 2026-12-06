// Reintentos ante fallos de red (CLAUDE.md 3.5, ADR 0009).
//
// La operación se repite **idéntica**: misma Idempotency-Key, mismo id, mismo cuerpo. Si la
// primera llegó a aplicarse y solo se perdió la respuesta, la API la reconoce y no duplica.
// Solo se reintentan los fallos de red: un 4xx o un 5xx ya es una respuesta y se devuelve.

import { esErrorDeRed } from "./errores";

export interface Intentado<T> {
  valor: T;
  /** 1 en el primer intento. Con más de 1, la operación pudo aplicarse en un intento anterior. */
  intento: number;
}

export type Esperar = (milisegundos: number) => Promise<void>;

export const esperarDeVerdad: Esperar = (milisegundos) =>
  new Promise((resolver) => setTimeout(resolver, milisegundos));

export async function conReintentosDeRed<T>(
  operacion: () => Promise<T>,
  { intentos = 3, esperar = esperarDeVerdad }: { intentos?: number; esperar?: Esperar } = {},
): Promise<Intentado<T>> {
  for (let intento = 1; ; intento++) {
    try {
      return { valor: await operacion(), intento };
    } catch (error) {
      if (!esErrorDeRed(error) || intento >= intentos) {
        throw error;
      }
      await esperar(300 * 2 ** (intento - 1)); // 300 ms, 600 ms...
    }
  }
}
