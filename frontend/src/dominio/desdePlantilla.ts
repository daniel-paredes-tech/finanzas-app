// De una plantilla a la transacción que registra un toque (ADR 0005: el cliente compone el alta
// con origen PLANTILLA y el id de la plantilla). Funciones puras: sin red ni React.

import type { Plantilla } from "../api/plantillas";
import type { MetodoPago, Transaccion, TransaccionNueva } from "../api/transacciones";
import { METODO_INGRESO_POR_DEFECTO } from "./catalogos";

/**
 * La transacción de un toque, o null si la plantilla no tiene importe (entonces se abre el
 * formulario con lo demás relleno). Sin método en la plantilla: en un gasto, el último usado;
 * en un ingreso, transferencia.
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
    metodoPago: plantilla.metodoPago ?? metodoParaTipo(plantilla.tipo, metodoPorDefecto),
    naturalezaGasto: plantilla.naturalezaGasto,
    etiquetas: plantilla.etiquetas,
    nota: null,
    origen: "PLANTILLA",
    origenId: plantilla.id,
  };
}

export const METODO_INICIAL: MetodoPago = "TARJETA";

/**
 * El método del **gasto** más reciente (la lista llega de la más reciente a la más antigua).
 * Los ingresos no cuentan: tras cobrar la nómina por transferencia, el café sigue con tarjeta.
 */
export function ultimoMetodoUsado(transacciones: readonly Transaccion[]): MetodoPago {
  return transacciones.find((t) => t.tipo === "GASTO")?.metodoPago ?? METODO_INICIAL;
}

/** El método que se propone para un tipo: el último gasto, o transferencia en un ingreso. */
export function metodoParaTipo(tipo: Transaccion["tipo"], ultimoGasto: MetodoPago): MetodoPago {
  return tipo === "GASTO" ? ultimoGasto : METODO_INGRESO_POR_DEFECTO;
}
