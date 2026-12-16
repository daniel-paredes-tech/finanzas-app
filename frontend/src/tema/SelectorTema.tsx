// Elegir el color de la app (ADR 0013, "Tema de color"). Se aplica al momento y se recuerda en
// este dispositivo. Botones de radio nativos: teclado y lector de pantalla sin trabajo extra.

import { useId, useState } from "react";

import { aplicarTema, guardarTema, leerTemaGuardado, type Tema, TEMAS } from "./tema";

interface Props {
  /** Para los tests; por defecto, el localStorage del navegador. */
  almacen?: Storage | null;
}

export function SelectorTema({ almacen }: Props) {
  const nombre = useId();
  const [tema, setTema] = useState<Tema>(() => leerTemaGuardado(almacen));

  function elegir(nuevo: Tema) {
    setTema(nuevo);
    aplicarTema(nuevo);
    guardarTema(nuevo, almacen);
  }

  return (
    <fieldset className="temas">
      <legend>Color de la app</legend>
      {TEMAS.map((t) => (
        <label key={t.valor} className="opcion">
          <input
            type="radio"
            name={nombre}
            value={t.valor}
            checked={tema === t.valor}
            onChange={() => {
              elegir(t.valor);
            }}
          />
          <span className={`muestra muestra-${t.valor}`} aria-hidden="true" />
          {t.nombre}
        </label>
      ))}
      <p className="ayuda">Tiñe toda la app. Se guarda en este dispositivo.</p>
    </fieldset>
  );
}
