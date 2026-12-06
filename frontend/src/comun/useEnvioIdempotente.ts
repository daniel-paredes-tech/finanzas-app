// Un envío que no se duplica (ADR 0013, CLAUDE.md 3.5).
//
// - El id del recurso y la Idempotency-Key se preparan **antes** del primer intento.
// - Un segundo toque mientras la petición está en vuelo no lanza otra: recibe la misma promesa.
//   (El botón también se desactiva, pero esta es una segunda defensa.)
// - Ante la duda, se **conservan** el id y la clave: repetir con ellos nunca duplica. La API no
//   guarda las respuestas de error (Powertools, ADR 0009), así que tras un 400 la misma clave
//   sirve con el cuerpo corregido; y tras un fallo de red, un 409 "en curso" o un 5xx no se sabe
//   si se guardó (revisión de arquitectura de la etapa 4, B1).
// - Solo se preparan otros cuando los actuales están **gastados**:
//   - tras un éxito: el siguiente toque es otro movimiento;
//   - tras un 422: esa clave ya se usó con otro cuerpo (aquello sí se guardó);
//   - tras un 409 "conflicto": ese id ya existe con otra clave.

import { useCallback, useRef, useState } from "react";

import { ErrorDeApi } from "../api/errores";
import { nuevoUuid } from "../api/ids";

interface Preparado {
  id: string;
  clave: string;
}

function preparar(): Preparado {
  return { id: nuevoUuid(), clave: nuevoUuid() };
}

/** ¿El error dice que el id o la clave ya no sirven? (Si no, se conservan.) */
export function dejaGastados(error: unknown): boolean {
  return error instanceof ErrorDeApi && (error.status === 422 || error.tipo === "conflicto");
}

export function useEnvioIdempotente<T>(): {
  enviar: (operacion: (id: string, clave: string) => Promise<T>) => Promise<T>;
  enviando: boolean;
} {
  const preparado = useRef<Preparado>(null);
  const enVuelo = useRef<Promise<T>>(null);
  const [enviando, setEnviando] = useState(false);

  const enviar = useCallback((operacion: (id: string, clave: string) => Promise<T>): Promise<T> => {
    if (enVuelo.current !== null) {
      return enVuelo.current;
    }
    preparado.current ??= preparar();
    const { id, clave } = preparado.current;
    setEnviando(true);
    const promesa = operacion(id, clave)
      .then(
        (resultado) => {
          preparado.current = preparar();
          return resultado;
        },
        (error: unknown) => {
          if (dejaGastados(error)) {
            preparado.current = preparar();
          }
          throw error;
        },
      )
      .finally(() => {
        enVuelo.current = null;
        setEnviando(false);
      });
    enVuelo.current = promesa;
    return promesa;
  }, []);

  return { enviar, enviando };
}
