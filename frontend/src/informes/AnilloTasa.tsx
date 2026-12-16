// La tasa de ahorro en un anillo (mejora 03, plan 4.6). La tasa llega en puntos básicos enteros
// (ADR 0017: 2340 = 23,4 %). El largo del arco va en el atributo `stroke-dasharray`, con
// `pathLength="100"`, y no en `style`: así lo pintan los tokens y no lo pisa ningún estilo en línea.
// Con 0 % o menos no se dibuja el arco: con `stroke-linecap: round`, un trazo de largo 0 pinta un
// punto. El svg es decorativo: el dato lo dice la cifra en texto (con un nombre, se leería dos veces).

import { formatearTasa } from "./formato";

const SIN_INGRESOS = "Sin ingresos este mes";

export function AnilloTasa({ puntosBasicos }: { puntosBasicos: number | null }) {
  const texto = puntosBasicos === null ? SIN_INGRESOS : formatearTasa(puntosBasicos);
  // Una frase no cabe en el tamaño de una cifra.
  const clase = puntosBasicos === null ? "cifra-valor cifra-valor-menor" : "cifra-valor";
  const porcentaje = Math.min(Math.max((puntosBasicos ?? 0) / 100, 0), 100);

  return (
    <div className="anillo">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <circle className="anillo-pista" cx="60" cy="60" r="52" />
        {porcentaje > 0 && (
          // Rotado -90° para que el arco empiece arriba.
          <circle
            className="anillo-arco"
            cx="60"
            cy="60"
            r="52"
            pathLength={100}
            strokeDasharray={`${String(porcentaje)} 100`}
            transform="rotate(-90 60 60)"
          />
        )}
      </svg>
      <p className={clase}>{texto}</p>
    </div>
  );
}
