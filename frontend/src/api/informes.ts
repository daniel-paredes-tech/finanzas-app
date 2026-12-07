// Operaciones de la API de informes (ADR 0017): solo lectura. El resumen se calcula a partir de
// los eventos de transacciones, así que tarda unos segundos en reflejar un cambio.

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { datosOError } from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

export type ResumenDelMes = components["schemas"]["ResumenDelMes"];
export type Evolucion = components["schemas"]["Evolucion"];
export type MesDeLaEvolucion = components["schemas"]["MesDeLaEvolucion"];
export type Proyeccion = components["schemas"]["Proyeccion"];
export type Comparativa = components["schemas"]["Comparativa"];
export type FilaDeComparativa = components["schemas"]["FilaDeComparativa"];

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

/** La proyección del mes de `hoy`, la fecha local del dispositivo (ADR 0021). */
export async function obtenerProyeccion(cliente: ClienteApi, hoy: string): Promise<Proyeccion> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/informes/proyeccion", { params: { query: { hoy } } }),
  );
  return datosOError(valor);
}

/** `mes` frente al anterior y a la media de los 3 anteriores con datos (ADR 0021). */
export async function obtenerComparativa(cliente: ClienteApi, mes: string): Promise<Comparativa> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/informes/comparativa", { params: { query: { mes } } }),
  );
  return datosOError(valor);
}
