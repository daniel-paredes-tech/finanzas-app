// La proyección a fin de mes y "cuánto puedo gastar hoy" (ADR 0021). Solo en el mes en curso:
// la pide la pantalla con la fecha local de hoy.
//
// Sin ingresos en el mes no hay cifra de "puedes gastar" (a principio de mes sería un aviso
// falso). Si ya se ha comprometido más de lo ingresado, se avisa con texto, no solo con color.

import type { Proyeccion } from "../api/informes";
import { formatearImporte } from "../dominio/dinero";

function dias(n: number): string {
  return n === 1 ? "1 día" : `${String(n)} días`;
}

export function ProyeccionDelMes({ proyeccion }: { proyeccion: Proyeccion }) {
  const p = proyeccion;
  const puede = p.puedoGastarHoy;
  return (
    <section aria-labelledby="titulo-proyeccion" className="tarjeta proyeccion">
      <h3 id="titulo-proyeccion">Este mes, hasta fin de mes</h3>
      <dl className="cifras">
        <div>
          <dt>Gastos previstos a fin de mes</dt>
          <dd>{formatearImporte(p.proyeccionGastos)}</dd>
        </div>
        {puede !== null && (
          <div>
            <dt>Hoy puedes gastar</dt>
            <dd>{formatearImporte(Math.max(puede, 0))}</dd>
          </div>
        )}
      </dl>
      {puede === null && (
        <p className="ayuda">Apunta los ingresos del mes para saber cuánto puedes gastar cada día.</p>
      )}
      {puede !== null && puede < 0 && (
        <p className="aviso">
          ⚠ Entre gastos fijos y lo que ya tienes apuntado, has comprometido más de lo que has ingresado
          este mes: te faltan {formatearImporte(-puede)} por cada día que queda.
        </p>
      )}
      <p className="ayuda">
        Calculado con lo que llevas gastado en {dias(p.diasTranscurridos)}, los gastos fijos y lo que ya
        tienes apuntado para más adelante. Quedan {dias(p.diasRestantes)}, contando hoy.
      </p>
    </section>
  );
}
