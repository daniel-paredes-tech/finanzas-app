// Un botón de plantilla: un toque = movimiento registrado (docs/producto.md, 2).
//
// Cada botón tiene su propio envío idempotente (useEnvioIdempotente): un doble toque rápido
// manda una sola petición, con el id y la clave preparados para ese botón (ADR 0013).

import type { Plantilla } from "../api/plantillas";
import type { Transaccion } from "../api/transacciones";
import { formatearImporte } from "../dominio/dinero";
import { useEnvioIdempotente } from "../comun/useEnvioIdempotente";

interface Props {
  plantilla: Plantilla;
  /** Registra con este id y esta clave; null si la plantilla no tiene importe. */
  registrar: (plantilla: Plantilla, id: string, clave: string) => Promise<Transaccion> | null;
  alRegistrar: (transaccion: Transaccion, plantilla: Plantilla) => void;
  alFallar: (error: unknown) => void;
  /** Plantilla sin importe: abrir el formulario con ella. */
  alAbrirFormulario: (plantilla: Plantilla) => void;
}

export function BotonPlantilla({ plantilla, registrar, alRegistrar, alFallar, alAbrirFormulario }: Props) {
  const { enviar, enviando } = useEnvioIdempotente<Transaccion>();

  function tocar() {
    if (plantilla.importeCentimos === null) {
      alAbrirFormulario(plantilla);
      return;
    }
    enviar((id, clave) => registrar(plantilla, id, clave) ?? Promise.reject(new Error("Sin importe."))).then(
      (transaccion) => {
        alRegistrar(transaccion, plantilla);
      },
      alFallar,
    );
  }

  return (
    <button type="button" className="boton-plantilla" onClick={tocar} disabled={enviando} aria-busy={enviando}>
      <span className="nombre">{plantilla.nombre}</span>
      <span className="importe">
        {enviando
          ? "Registrando…"
          : plantilla.importeCentimos === null
            ? "importe al registrar"
            : formatearImporte(plantilla.importeCentimos)}
      </span>
    </button>
  );
}
