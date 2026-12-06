// Campo de contraseña con botón para mostrar lo escrito (Modern Web Guidance: "Keep passwords
// private—but enable users to see them if they want").
//
// - Empieza siempre oculto (type="password"): así lo reconocen los gestores de contraseñas.
// - El botón es un conmutador (aria-pressed): un lector de pantalla anuncia "Mostrar
//   contraseña, pulsado" o "no pulsado", con el mismo nombre en los dos estados.
// - Se puede pegar: impedirlo empuja a contraseñas fáciles de recordar (y de adivinar).

import { useState } from "react";

interface Props {
  id: string;
  name: string;
  etiqueta: string;
  autoComplete: "current-password" | "new-password";
  enterKeyHint: "go" | "done" | "next";
  minLength?: number;
  describedBy?: string;
}

export function CampoContrasena({ id, name, etiqueta, autoComplete, enterKeyHint, minLength, describedBy }: Props) {
  const [visible, setVisible] = useState(false);

  return (
    <>
      <label htmlFor={id}>{etiqueta}</label>
      <div className="campo-contrasena">
        <input
          id={id}
          name={name}
          type={visible ? "text" : "password"}
          autoComplete={autoComplete}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          enterKeyHint={enterKeyHint}
          minLength={minLength}
          aria-describedby={describedBy}
          required
        />
        <button
          type="button"
          className="secundario"
          aria-controls={id}
          aria-pressed={visible}
          aria-label="Mostrar contraseña"
          onClick={() => {
            setVisible((v) => !v);
          }}
        >
          {visible ? "Ocultar" : "Mostrar"}
        </button>
      </div>
    </>
  );
}
