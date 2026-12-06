// De una plantilla a la transacción que registra un toque (ADR 0005: el cliente compone el alta
// con origen PLANTILLA y el id de la plantilla). Funciones puras: sin red ni React.

import type { Plantilla } from "../api/plantillas";
import type { MetodoPago, Transaccion, TransaccionNueva } from "../api/transacciones";

/**
 * La transacción de un toque, o null si la plantilla no tiene importe (entonces se abre el
 * formulario con lo demás relleno). Sin método en la plantilla, el último usado.
 */
export function transaccionDesdePlantilla(
  plantilla: Plantilla,
  { id, fecha, metodoPorDefecto }: { id: string; fecha: string; metodoPorDefecto: MetodoPago },
): TransaccionNueva | null {
  if (plantilla.importeCentimos === null) {
    return null;
  }
  return {
    id,
    fecha,
    tipo: plantilla.tipo,
    importeCentimos: plantilla.importeCentimos,
    categoria: plantilla.categoria,
    metodoPago: plantilla.metodoPago ?? metodoPorDefecto,
    naturalezaGasto: plantilla.naturalezaGasto,
    etiquetas: plantilla.etiquetas,
    nota: null,
    origen: "PLANTILLA",
    origenId: plantilla.id,
  };
}

export const METODO_INICIAL: MetodoPago = "TARJETA";

/** El método de la transacción más reciente (la lista llega de la más reciente a la más antigua). */
export function ultimoMetodoUsado(transacciones: readonly Transaccion[]): MetodoPago {
  return transacciones[0]?.metodoPago ?? METODO_INICIAL;
}
