// Un envío que no se duplica (ADR 0013, CLAUDE.md 3.5).
//
// - El id del recurso y la Idempotency-Key se preparan **antes** del primer intento.
// - Un segundo toque mientras la petición está en vuelo no lanza otra: recibe la misma promesa.
//   (El botón también se desactiva, pero un doble toque rápido llega antes de que React pinte.)
// - Tras un éxito, se preparan otros: el siguiente toque es otro movimiento.
// - Tras una respuesta de error (4xx o 5xx: no se guardó nada), también, para que corregir el
//   formulario y volver a enviar no choque con la clave anterior (422).
// - Tras un fallo de red sin respuesta, se **conservan**: no se sabe si llegó, y repetir con la
//   misma clave es justo lo que evita duplicar.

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
          if (error instanceof ErrorDeApi) {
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
