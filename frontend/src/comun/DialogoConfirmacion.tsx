// Confirmación antes de una acción destructiva, con un <dialog> nativo abierto con showModal()
// (Modern Web Guidance): el navegador da el foco, Esc, el fondo inerte y devuelve el foco al
// botón que lo abrió. El foco empieza en la acción segura (Cancelar).
//
// Se cierra con dialog.close(valor), la misma API que usa <form method="dialog"> (que jsdom no
// implementa): así se comporta igual en el navegador y en los tests.

import { type ReactNode, useEffect, useId, useRef } from "react";

interface Props {
  abierto: boolean;
  titulo: string;
  detalle?: ReactNode;
  /** El texto del botón que confirma ("Borrar"). */
  accion: string;
  alDecidir: (confirmado: boolean) => void;
}

const CONFIRMAR = "confirmar";

export function DialogoConfirmacion({ abierto, titulo, detalle, accion, alDecidir }: Props) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const idTitulo = useId();

  useEffect(() => {
    if (abierto && dialogo.current?.open === false) {
      dialogo.current.showModal();
    }
  }, [abierto]);

  function alCerrar() {
    const valor = dialogo.current?.returnValue ?? "";
    if (dialogo.current) dialogo.current.returnValue = ""; // Esc no pone valor: que no quede el anterior
    alDecidir(valor === CONFIRMAR);
  }

  return (
    <dialog ref={dialogo} aria-labelledby={idTitulo} onClose={alCerrar}>
      <h1 id={idTitulo}>{titulo}</h1>
      {detalle !== undefined && <p>{detalle}</p>}
      <div className="acciones">
        <button type="button" className="secundario" autoFocus onClick={() => dialogo.current?.close("cancelar")}>
          Cancelar
        </button>
        <button type="button" onClick={() => dialogo.current?.close(CONFIRMAR)}>
          {accion}
        </button>
      </div>
    </dialog>
  );
}
