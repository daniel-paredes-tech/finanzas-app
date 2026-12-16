// Los chips de categoría del formulario rápido (mejora 03, plan 4.4). Función pura: sin red ni React.
//
// Salen en el orden del catálogo, no en el de frecuencia: así un chip no salta de sitio cuando
// cambia el recuento y el pulgar lo encuentra donde siempre.

import type { Transaccion } from "../api/transacciones";
import { type Categoria, categoriasDe, type Tipo } from "./catalogos";

const CHIPS = 4;
// Con 5 categorías o menos (los ingresos), todas son chips.
const MAXIMO_SIN_OTRAS = 5;

export function categoriasFrecuentes(transacciones: readonly Pick<Transaccion, "tipo" | "categoria">[], tipo: Tipo): Categoria[] {
  const catalogo = categoriasDe(tipo).map((c) => c.valor);
  if (catalogo.length <= MAXIMO_SIN_OTRAS) return [...catalogo];

  const cuenta = new Map<Categoria, number>();
  for (const t of transacciones) {
    if (t.tipo === tipo && catalogo.includes(t.categoria)) {
      cuenta.set(t.categoria, (cuenta.get(t.categoria) ?? 0) + 1);
    }
  }
  // Más movimientos primero; el empate lo gana la que va antes en el catálogo (sort es estable).
  const usadas = catalogo.filter((c) => cuenta.has(c)).sort((a, b) => (cuenta.get(b) ?? 0) - (cuenta.get(a) ?? 0));
  // Si hay menos de 4 usadas, se completan con las primeras del catálogo, sin repetir.
  const elegidas = new Set([...new Set([...usadas, ...catalogo])].slice(0, CHIPS));
  return catalogo.filter((c) => elegidas.has(c));
}
