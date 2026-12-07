// Columnas agrupadas de ingresos y gastos, mes a mes (dataviz: dos series → categórico, paleta
// validada en claro y oscuro; leyenda siempre; un solo eje). La tasa de ahorro, de otra escala,
// va en su propio gráfico (nunca dos ejes).
//
// Cada mes es un grupo enfocable con su resumen en texto (aria-label y <title>, que es también
// la ayuda al pasar el ratón). Todos los valores están además en la tabla de la pantalla.

import type { MesDeLaEvolucion } from "../api/informes";
import { formatearImporte } from "../dominio/dinero";
import { mesCorto } from "../fechas";
import { importeCompacto, marcasDelEje } from "./formato";

const ANCHO = 340;
const ALTO = 200;
const IZQUIERDA = 52; // las etiquetas del eje
const ABAJO = 24; // los meses
const ARRIBA = 8;
const BARRA = 14; // dos barras de 14 y un hueco de 2: dentro del tope de 24 px
const HUECO = 2;

interface Props {
  meses: readonly MesDeLaEvolucion[];
}

/** Columna con las esquinas de arriba redondeadas (4 px) y la base recta. */
function columna(x: number, base: number, alto: number): string {
  if (alto <= 0) return "";
  const r = Math.min(4, alto, BARRA / 2);
  const y = base - alto;
  return `M${String(x)},${String(base)}V${String(y + r)}Q${String(x)},${String(y)} ${String(x + r)},${String(y)}H${String(x + BARRA - r)}Q${String(x + BARRA)},${String(y)} ${String(x + BARRA)},${String(y + r)}V${String(base)}Z`;
}

export function GraficoIngresosGastos({ meses }: Props) {
  const maximo = Math.max(0, ...meses.flatMap((m) => [m.ingresos, m.gastos]));
  const marcas = marcasDelEje(maximo);
  const tope = marcas.at(-1) ?? 1;
  const base = ALTO - ABAJO;
  const escala = (valor: number) => ((base - ARRIBA) * valor) / tope;
  const banda = (ANCHO - IZQUIERDA) / Math.max(meses.length, 1);

  return (
    <figure className="grafico">
      <ul className="leyenda" aria-label="Leyenda">
        <li>
          <svg aria-hidden="true" width="12" height="12">
            <rect className="serie-ingresos" width="12" height="12" rx="3" />
          </svg>
          Ingresos
        </li>
        <li>
          <svg aria-hidden="true" width="12" height="12">
            <rect className="serie-gastos" width="12" height="12" rx="3" />
          </svg>
          Gastos
        </li>
      </ul>
      <svg viewBox={`0 0 ${String(ANCHO)} ${String(ALTO)}`} role="group" aria-label="Ingresos y gastos por mes">
        {marcas.map((valor) => {
          const y = base - escala(valor);
          return (
            <g key={valor} aria-hidden="true">
              <line className="rejilla" x1={IZQUIERDA} x2={ANCHO} y1={y} y2={y} />
              <text className="eje" x={IZQUIERDA - 6} y={y} textAnchor="end" dominantBaseline="middle">
                {importeCompacto(valor)}
              </text>
            </g>
          );
        })}
        {meses.map((m, i) => {
          const centro = IZQUIERDA + banda * i + banda / 2;
          const descripcion = `${mesCorto(m.mes, true)}: ingresos ${formatearImporte(m.ingresos)}, gastos ${formatearImporte(m.gastos)}`;
          return (
            <g key={m.mes} className="grupo-mes" tabIndex={0} aria-label={descripcion}>
              <title>{descripcion}</title>
              <rect className="zona" x={centro - banda / 2} y={0} width={banda} height={ALTO} />
              <path className="serie-ingresos" d={columna(centro - BARRA - HUECO / 2, base, escala(m.ingresos))} />
              <path className="serie-gastos" d={columna(centro + HUECO / 2, base, escala(m.gastos))} />
              <text className="eje" x={centro} y={ALTO - 6} textAnchor="middle" aria-hidden="true">
                {mesCorto(m.mes)}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
