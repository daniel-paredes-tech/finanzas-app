// Aviso en línea tras registrar ("Registrado: Café 1,50 €") con Deshacer.
//
// Modern Web Guidance: en lugar de un "toast" flotante (difícil de hacer accesible), un aviso
// en una región fija de la página, que se anuncia con aria-live y se queda hasta cerrarlo o
// hasta el siguiente. Deshacer es solo un atajo: lo mismo se puede borrar desde la lista.

import { useState } from "react";

export interface Aviso {
  /** Distinto en cada aviso (para las claves de React y los tests). */
  numero: number;
  texto: string;
  tipo: "exito" | "error";
  deshacer?: () => Promise<void>;
}

interface Props {
  aviso: Aviso | null;
  alCerrar: () => void;
}

export function AvisoRegistro({ aviso, alCerrar }: Props) {
  const [deshaciendo, setDeshaciendo] = useState(false);

  async function deshacer(accion: () => Promise<void>) {
    setDeshaciendo(true);
    try {
      await accion();
    } finally {
      setDeshaciendo(false);
    }
  }

  // La región existe siempre (vacía): un lector de pantalla solo anuncia los cambios dentro de
  // una región aria-live que ya estaba en la página.
  return (
    <div role="region" aria-label="Avisos" className="avisos">
      <p aria-live="polite" className={aviso?.tipo === "error" ? "error" : undefined}>
        {aviso?.texto}
      </p>
      {aviso && (
        <div className="acciones">
          {aviso.deshacer && (
            <button type="button" className="enlace" disabled={deshaciendo} onClick={() => void deshacer(aviso.deshacer ?? (() => Promise.resolve()))}>
              {deshaciendo ? "Deshaciendo…" : "Deshacer"}
            </button>
          )}
          <button type="button" className="secundario" onClick={alCerrar}>
            Cerrar
          </button>
        </div>
      )}
    </div>
  );
}
