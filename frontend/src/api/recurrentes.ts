// Operaciones de la API de recurrentes (ADR 0023), con idempotencia y bloqueo optimista, como
// las plantillas. Crear los movimientos de cada mes no está aquí: lo hace el ejecutor diario.

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { aEtag } from "./etag";
import {
  crearConReintentos,
  datosOError,
  editarConRelectura,
  eliminarConReintentos,
  mismasEtiquetas,
  type OpcionesEscritura,
} from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

export type Recurrente = components["schemas"]["Recurrente"];
export type RecurrenteNuevo = components["schemas"]["RecurrenteNuevo"];
export type DatosRecurrente = components["schemas"]["DatosRecurrente"];

/** Los datos editables de un recurrente leído, para un PUT (sustitución completa). */
export function datosDe(r: Recurrente): DatosRecurrente {
  return {
    nombre: r.nombre,
    tipo: r.tipo,
    importeCentimos: r.importeCentimos,
    categoria: r.categoria,
    metodoPago: r.metodoPago,
    naturalezaGasto: r.naturalezaGasto,
    diaDelMes: r.diaDelMes,
    activo: r.activo,
    // Un PUT sustituye el recurrente entero: sin las etiquetas, pausarlo las borraría.
    etiquetas: r.etiquetas,
  };
}

export async function listarRecurrentes(cliente: ClienteApi): Promise<Recurrente[]> {
  const { valor } = await conReintentosDeRed(() => cliente.GET("/v1/recurrentes"));
  return datosOError(valor).recurrentes;
}

export async function crearRecurrente(
  cliente: ClienteApi,
  nuevo: RecurrenteNuevo,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<Recurrente> {
  return crearConReintentos(
    () =>
      cliente.POST("/v1/recurrentes", {
        params: { header: { "Idempotency-Key": clave } },
        body: nuevo,
      }),
    opciones,
  );
}

export async function editarRecurrente(
  cliente: ClienteApi,
  { id, version }: { id: string; version: number },
  datos: DatosRecurrente,
  opciones: OpcionesEscritura = {},
): Promise<Recurrente> {
  return editarConRelectura(
    () =>
      cliente.PUT("/v1/recurrentes/{id}", {
        params: { path: { id }, header: { "If-Match": aEtag(version) } },
        body: datos,
      }),
    () => cliente.GET("/v1/recurrentes/{id}", { params: { path: { id } } }),
    (guardado) =>
      guardado.nombre === datos.nombre.trim() &&
      guardado.tipo === datos.tipo &&
      guardado.importeCentimos === datos.importeCentimos &&
      guardado.categoria === datos.categoria &&
      guardado.metodoPago === datos.metodoPago &&
      guardado.naturalezaGasto === (datos.naturalezaGasto ?? null) &&
      guardado.diaDelMes === datos.diaDelMes &&
      guardado.activo === datos.activo &&
      // Sin esto, tras un 412 un cambio que solo tocara las etiquetas se daría por guardado
      // (la marca del ejecutor también sube la versión).
      mismasEtiquetas(guardado.etiquetas, datos.etiquetas),
    version,
    opciones,
  );
}

export async function eliminarRecurrente(
  cliente: ClienteApi,
  { id, version }: { id: string; version: number },
  opciones: OpcionesEscritura = {},
): Promise<void> {
  await eliminarConReintentos(
    () =>
      cliente.DELETE("/v1/recurrentes/{id}", {
        params: { path: { id }, header: { "If-Match": aEtag(version) } },
      }),
    opciones,
  );
}
