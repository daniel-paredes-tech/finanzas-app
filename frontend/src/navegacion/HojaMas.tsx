// La hoja "Más" (plan de la mejora 03, sección 4.2): un <dialog> modal abierto con showModal(),
// como DialogoConfirmacion. El navegador da el foco, Esc, el fondo inerte y devuelve el foco al
// botón "Más". El destino elegido viaja en returnValue (dialog.close(id)), así que Esc, el clic en
// el fondo y una baldosa pasan todos por el mismo evento `close`.

import { useEffect, useRef } from "react";

export interface Destino {
  id: string;
  nombre: string;
}

interface Props {
  id: string;
  abierta: boolean;
  destinos: readonly Destino[];
  /** El id del destino actual, si está en la hoja. */
  actual: string;
  /** Se llama al cerrarse, con el id elegido o null si se cerró sin elegir. */
  alCerrar: (elegido: string | null) => void;
}

export function HojaMas({ id, abierta, destinos, actual, alCerrar }: Props) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const idTitulo = `${id}-titulo`;

  useEffect(() => {
    if (abierta && dialogo.current?.open === false) {
      dialogo.current.showModal();
      // autoFocus no basta: React lo aplica al montar, no al abrir. Sin destino actual en la hoja,
      // el navegador ya enfoca la primera baldosa.
      dialogo.current.querySelector<HTMLButtonElement>('[aria-current="page"]')?.focus();
    }
  }, [abierta]);

  function cerrado() {
    const valor = dialogo.current?.returnValue ?? "";
    if (dialogo.current) dialogo.current.returnValue = ""; // Esc no pone valor: que no quede el anterior
    alCerrar(valor === "" ? null : valor);
  }

  return (
    <dialog
      ref={dialogo}
      id={id}
      className="hoja-mas"
      aria-labelledby={idTitulo}
      onClose={cerrado}
      onClick={(evento) => {
        // Un <dialog> modal no tiene "toque fuera" nativo en todos los navegadores: el clic en el
        // fondo llega con el propio diálogo como destino.
        if (evento.target === evento.currentTarget) dialogo.current?.close();
      }}
    >
      {/* El relleno va aquí y no en el <dialog>: un toque en él no llega al diálogo como destino. */}
      <div className="hoja-mas-cuerpo">
        <h2 id={idTitulo}>Más secciones</h2>
        <ul>
          {destinos.map(({ id: destino, nombre }) => (
            <li key={destino}>
              <button
                type="button"
                aria-current={actual === destino ? "page" : undefined}
                onClick={() => dialogo.current?.close(destino)}
              >
                {nombre}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </dialog>
  );
}
