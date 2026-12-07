// Los gastos del mes por categoría frente al mes anterior y a la media de los 3 anteriores con
// datos (ADR 0021). Una tabla, no un gráfico: son cifras para comparar una a una.
//
// La diferencia con la media lleva flecha Y palabra ("▲ 30,00 € más"): nunca solo color ni
// solo símbolo. Sin meses anteriores con datos no hay media: se dice, no se inventa.

import type { Comparativa, FilaDeComparativa } from "../api/informes";
import { CATEGORIAS_INGRESO, nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { nombreDelMes } from "../fechas";

const INGRESOS = new Set<string>(CATEGORIAS_INGRESO.map((c) => c.valor));

function frenteALaMedia({ actual, media }: FilaDeComparativa): string {
  if (media === null) return "—";
  const diferencia = actual - media;
  if (diferencia === 0) return "= igual";
  return diferencia > 0
    ? `▲ ${formatearImporte(diferencia)} más`
    : `▼ ${formatearImporte(-diferencia)} menos`;
}

function Celdas({ fila }: { fila: FilaDeComparativa }) {
  return (
    <>
      <td>{formatearImporte(fila.actual)}</td>
      <td>{formatearImporte(fila.anterior)}</td>
      <td>{fila.media === null ? "—" : formatearImporte(fila.media)}</td>
      <td>{frenteALaMedia(fila)}</td>
    </>
  );
}

export function ComparativaDelMes({ comparativa }: { comparativa: Comparativa }) {
  const c = comparativa;
  const filas = c.categorias
    .filter((f) => !INGRESOS.has(f.categoria))
    .filter((f) => f.actual > 0 || f.anterior > 0 || (f.media ?? 0) > 0)
    .sort((a, b) => b.actual - a.actual || nombreDe(a.categoria).localeCompare(nombreDe(b.categoria), "es"));
  const media =
    c.mesesEnLaMedia === 0 ? "Media" : `Media (${c.mesesEnLaMedia === 1 ? "1 mes" : `${String(c.mesesEnLaMedia)} meses`})`;
  return (
    <>
      <h3>Comparado con meses anteriores</h3>
      {c.mesesEnLaMedia === 0 && (
        <p className="ayuda">Aún no hay meses anteriores con datos: la media aparecerá cuando los haya.</p>
      )}
      <div className="tabla-datos">
        <table>
          <caption>Gastos de {nombreDelMes(c.mes)} frente a meses anteriores</caption>
          <thead>
            <tr>
              <th scope="col">Categoría</th>
              <th scope="col">Este mes</th>
              <th scope="col">Mes anterior</th>
              <th scope="col">{media}</th>
              <th scope="col">Frente a la media</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.categoria}>
                <th scope="row">{nombreDe(f.categoria)}</th>
                <Celdas fila={f} />
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Total de gastos</th>
              <Celdas fila={c.gastos} />
            </tr>
          </tfoot>
        </table>
      </div>
    </>
  );
}
