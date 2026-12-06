// Página principal mínima del paso 5: demuestra que la web llega a la API con el token. Las
// plantillas, el formulario rápido y la lista del mes llegan en el paso 6.

import { useEffect, useState } from "react";

import type { ClienteApi } from "./api/cliente";
import { ErrorDeApi } from "./api/errores";
import { listarPlantillas } from "./api/plantillas";
import { listarMes } from "./api/transacciones";

type Estado =
  | { fase: "cargando" }
  | { fase: "lista"; plantillas: number; movimientos: number }
  | { fase: "error"; mensaje: string };

interface Props {
  cliente: ClienteApi;
  mes: string;
}

export function Inicio({ cliente, mes }: Props) {
  const [estado, setEstado] = useState<Estado>({ fase: "cargando" });

  useEffect(() => {
    let vigente = true;
    Promise.all([listarPlantillas(cliente), listarMes(cliente, mes)]).then(
      ([plantillas, lista]) => {
        if (vigente) {
          setEstado({ fase: "lista", plantillas: plantillas.length, movimientos: lista.transacciones.length });
        }
      },
      (e: unknown) => {
        if (vigente) setEstado({ fase: "error", mensaje: mensajeDeErrorDeApi(e) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, mes]);

  return (
    <section aria-labelledby="titulo-inicio">
      <h2 id="titulo-inicio">Este mes</h2>
      {estado.fase === "cargando" && <p>Cargando…</p>}
      {estado.fase === "lista" && (
        <p>
          {estado.movimientos} movimientos en {mes} · {estado.plantillas} plantillas
        </p>
      )}
      {estado.fase === "error" && (
        <p role="alert" className="error">
          {estado.mensaje}
        </p>
      )}
    </section>
  );
}

function mensajeDeErrorDeApi(error: unknown): string {
  if (error instanceof ErrorDeApi && error.status === 401) {
    return "Tu sesión ha caducado. Vuelve a entrar.";
  }
  if (error instanceof ErrorDeApi && error.status === 429) {
    return "Demasiadas peticiones seguidas. Espera un momento.";
  }
  return "No se ha podido cargar. Comprueba la conexión y vuelve a intentarlo.";
}
