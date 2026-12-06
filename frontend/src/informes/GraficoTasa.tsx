// La tasa de ahorro mes a mes: una línea (una sola serie: el título la nombra, sin leyenda) con
// una línea de referencia en el 0 %. Un mes sin ingresos no tiene tasa: la línea se corta ahí.
// Solo se etiqueta el último valor; el resto, en la ayuda de cada punto y en la tabla.

import type { MesDeLaEvolucion } from "../api/informes";
import { mesCorto } from "../fechas";
import { formatearTasa } from "./formato";

const ANCHO = 340;
const ALTO = 140;
const IZQUIERDA = 52;
const DERECHA = 44; // la etiqueta del último punto
const ARRIBA = 12;
const ABAJO = 24;

interface Props {
  meses: readonly MesDeLaEvolucion[];
}

export function GraficoTasa({ meses }: Props) {
  const valores = meses.map((m) => m.tasaAhorroPuntosBasicos);
  const conDatos = valores.filter((v): v is number => v !== null);
  if (conDatos.length === 0) {
    return <p className="ayuda">Sin ingresos en estos meses: no hay tasa de ahorro que mostrar.</p>;
  }
  // Siempre con el 0 a la vista: la referencia de "ni ahorro ni pérdida".
  const minimo = Math.min(0, ...conDatos);
  const maximo = Math.max(0, ...conDatos);
  const margen = Math.max((maximo - minimo) * 0.1, 500);
  const [bajo, alto] = [minimo - (minimo < 0 ? margen : 0), maximo + margen];
  const base = ALTO - ABAJO;
  const y = (pb: number) => base - ((base - ARRIBA) * (pb - bajo)) / (alto - bajo);
  const banda = (ANCHO - IZQUIERDA - DERECHA) / Math.max(meses.length, 1);
  const x = (i: number) => IZQUIERDA + banda * i + banda / 2;

  // Tramos continuos: un mes sin tasa corta la línea.
  const tramos: { i: number; pb: number }[][] = [];
  valores.forEach((pb, i) => {
    if (pb === null) {
      tramos.push([]);
      return;
    }
    if (tramos.length === 0) tramos.push([]);
    tramos.at(-1)?.push({ i, pb });
  });
  const indiceUltimo = valores.findLastIndex((pb) => pb !== null);
  const ultimoValor = valores[indiceUltimo] ?? null;

  return (
    <figure className="grafico">
      <svg viewBox={`0 0 ${String(ANCHO)} ${String(ALTO)}`} role="group" aria-label="Tasa de ahorro por mes">
        <g aria-hidden="true">
          <line className="rejilla" x1={IZQUIERDA} x2={ANCHO - DERECHA} y1={y(maximo)} y2={y(maximo)} />
          <line className="referencia" x1={IZQUIERDA} x2={ANCHO - DERECHA} y1={y(0)} y2={y(0)} />
          <text className="eje" x={IZQUIERDA - 6} y={y(0)} textAnchor="end" dominantBaseline="middle">
            0 %
          </text>
          {maximo > 0 && (
            <text className="eje" x={IZQUIERDA - 6} y={y(maximo)} textAnchor="end" dominantBaseline="middle">
              {formatearTasa(maximo)}
            </text>
          )}
          {tramos
            .filter((t) => t.length > 1)
            .map((t) => (
              <polyline
                key={t[0]?.i}
                className="linea-tasa"
                points={t.map(({ i, pb }) => `${String(x(i))},${String(y(pb))}`).join(" ")}
              />
            ))}
        </g>
        {meses.map((m, i) => {
          const pb = m.tasaAhorroPuntosBasicos;
          const descripcion = `${mesCorto(m.mes, true)}: ${pb === null ? "sin ingresos" : formatearTasa(pb)}`;
          return (
            <g key={m.mes} className="grupo-mes" tabIndex={0} aria-label={descripcion}>
              <title>{descripcion}</title>
              <rect className="zona" x={x(i) - banda / 2} y={0} width={banda} height={ALTO} />
              {pb !== null && <circle className="punto-tasa" cx={x(i)} cy={y(pb)} r={4} />}
              <text className="eje" x={x(i)} y={ALTO - 6} textAnchor="middle" aria-hidden="true">
                {mesCorto(m.mes)}
              </text>
            </g>
          );
        })}
        {ultimoValor !== null && (
          <text className="valor" x={x(indiceUltimo) + 8} y={y(ultimoValor)} dominantBaseline="middle" aria-hidden="true">
            {formatearTasa(ultimoValor)}
          </text>
        )}
      </svg>
    </figure>
  );
}
