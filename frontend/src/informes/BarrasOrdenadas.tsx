// Barras horizontales ordenadas de mayor a menor, de un solo tono (dataviz: comparar partes de un
// todo). Cada fila es texto (nombre e importe) y la barra es solo un apoyo visual (aria-hidden).
//
// La barra es un <rect> con `width` en porcentaje dentro de un <svg> sin viewBox: así las
// esquinas de 4 px no se deforman, y no hace falta ningún estilo en línea (CSP style-src 'self').

import type { ReactNode } from "react";

import { nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";

export interface Parte {
  codigo: string;
  centimos: number;
}

interface Props {
  partes: readonly Parte[];
  /** El id del título que nombra la lista. */
  etiquetadaPor: string;
  vacio: string;
  /** Si se da, cada fila es un botón que abre y cierra su detalle. */
  desplegable?: {
    abierta: string | null;
    alPulsar: (codigo: string) => void;
    detalle: (codigo: string) => ReactNode;
  };
}

export function ordenarPartes(partes: readonly Parte[]): Parte[] {
  return [...partes].sort((a, b) => b.centimos - a.centimos || nombreDe(a.codigo).localeCompare(nombreDe(b.codigo), "es"));
}

export function BarrasOrdenadas({ partes, etiquetadaPor, vacio, desplegable }: Props) {
  const ordenadas = ordenarPartes(partes);
  const maximo = ordenadas[0]?.centimos ?? 0;
  if (ordenadas.length === 0 || maximo === 0) {
    return <p className="ayuda">{vacio}</p>;
  }
  return (
    <ol className="barras" aria-labelledby={etiquetadaPor}>
      {ordenadas.map(({ codigo, centimos }) => {
        const fila = (
          <>
            <span className="barras-nombre">{nombreDe(codigo)}</span>
            <svg className="barras-pista" aria-hidden="true" focusable="false" height="12" width="100%">
              <rect className="barra-grafico" height="12" rx="4" width={`${String((centimos / maximo) * 100)}%`} />
            </svg>
            <span className="barras-valor">{formatearImporte(centimos)}</span>
          </>
        );
        if (desplegable === undefined) {
          return (
            <li key={codigo} className="barras-fila">
              {fila}
            </li>
          );
        }
        const abierta = desplegable.abierta === codigo;
        return (
          <li key={codigo}>
            <button type="button" className="barras-fila" aria-expanded={abierta} onClick={() => { desplegable.alPulsar(codigo); }}>
              {fila}
            </button>
            {abierta && desplegable.detalle(codigo)}
          </li>
        );
      })}
    </ol>
  );
}
