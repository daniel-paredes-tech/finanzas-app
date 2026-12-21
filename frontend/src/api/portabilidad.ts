// Operaciones de la portabilidad de datos (mejora 05, ADR 0036).
//
// Exportar: pedirExportacion (con Idempotency-Key; gasta una de las 3 del día) y
// obtenerExportacion hasta que está LISTA, con la URL firmada de descarga (15 minutos).
// Importar: pedirUrlDeSubidaDePortabilidad (presigned POST de S3), subida directa con
// subirArchivo (subidaS3.ts), obtenerImportacionDePortabilidad hasta BORRADOR y
// confirmarImportacionDePortabilidad (sin cuerpo, naturalmente idempotente).
// Un 429 (cupo del día) llega como ErrorDeApi, sin reintento automático.

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { crearConReintentos, datosOError, type OpcionesEscritura } from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

export type Exportacion = components["schemas"]["Exportacion"];
export type UrlDeSubidaDePortabilidad = components["schemas"]["UrlDeSubidaDePortabilidad"];
export type ImportacionDePortabilidad = components["schemas"]["ImportacionDePortabilidad"];

export const TAMANO_MAXIMO_BYTES = 5 * 1024 * 1024;

export async function pedirExportacion(
  cliente: ClienteApi,
  id: string,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<Exportacion> {
  return crearConReintentos(
    () =>
      cliente.POST("/v1/portabilidad/exportaciones", {
        params: { header: { "Idempotency-Key": clave } },
        body: { id },
      }),
    opciones,
  );
}

export async function obtenerExportacion(cliente: ClienteApi, id: string): Promise<Exportacion> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/portabilidad/exportaciones/{id}", { params: { path: { id } } }),
  );
  return datosOError(valor);
}

export async function pedirUrlDeSubidaDePortabilidad(
  cliente: ClienteApi,
  id: string,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<UrlDeSubidaDePortabilidad> {
  return crearConReintentos(
    () =>
      cliente.POST("/v1/portabilidad/importaciones/url-subida", {
        params: { header: { "Idempotency-Key": clave } },
        body: { id },
      }),
    opciones,
  );
}

export async function obtenerImportacionDePortabilidad(
  cliente: ClienteApi,
  id: string,
): Promise<ImportacionDePortabilidad> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/portabilidad/importaciones/{id}", { params: { path: { id } } }),
  );
  return datosOError(valor);
}

export async function confirmarImportacionDePortabilidad(
  cliente: ClienteApi,
  id: string,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<ImportacionDePortabilidad> {
  return crearConReintentos(
    () =>
      cliente.POST("/v1/portabilidad/importaciones/{id}/confirmar", {
        params: { path: { id }, header: { "Idempotency-Key": clave } },
      }),
    opciones,
  );
}
