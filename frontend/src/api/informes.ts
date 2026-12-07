// Operaciones de la API de informes (ADR 0017): solo lectura. El resumen se calcula a partir de
// los eventos de transacciones, así que tarda unos segundos en reflejar un cambio.

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { datosOError } from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

export type ResumenDelMes = components["schemas"]["ResumenDelMes"];
export type Evolucion = components["schemas"]["Evolucion"];
export type MesDeLaEvolucion = components["schemas"]["MesDeLaEvolucion"];

export async function obtenerResumen(cliente: ClienteApi, mes: string): Promise<ResumenDelMes> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/informes/resumen", { params: { query: { mes } } }),
  );
  return datosOError(valor);
}

/** Los `meses` meses que acaban en `hasta` (el mes local de la persona: ADR 0017). */
export async function obtenerEvolucion(cliente: ClienteApi, hasta: string, meses = 6): Promise<Evolucion> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/informes/evolucion", { params: { query: { hasta, meses } } }),
  );
  return datosOError(valor);
}
