// Operaciones de la importación de extractos en CSV (ADR 0020).
//
// 1. pedirUrlDeSubida: la API crea la importación (gasta una de las 3 del día) y devuelve una
//    presigned POST de S3. Con Idempotency-Key: un reintento no gasta otra.
// 2. subirArchivo: el navegador sube el CSV directo a S3 con un formulario (no pasa por la API).
//    S3 rechaza un archivo de más de 1 MB.
// 3. obtenerImportacion: se consulta hasta que termina, y trae el informe.

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { crearConReintentos, datosOError, type OpcionesEscritura } from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

// La subida a S3 es común con los tickets (subidaS3.ts); se reexporta para no romper a quien la usa.
export { ErrorDeSubida, subirArchivo } from "./subidaS3";

export type UrlDeSubida = components["schemas"]["UrlDeSubida"];
export type Importacion = components["schemas"]["Importacion"];

export const TAMANO_MAXIMO_BYTES = 1024 * 1024;

export async function pedirUrlDeSubida(
  cliente: ClienteApi,
  id: string,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<UrlDeSubida> {
  return crearConReintentos(
    () =>
      cliente.POST("/v1/importaciones/url-subida", {
        params: { header: { "Idempotency-Key": clave } },
        body: { id },
      }),
    opciones,
  );
}

export async function obtenerImportacion(cliente: ClienteApi, id: string): Promise<Importacion> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/importaciones/{id}", { params: { path: { id } } }),
  );
  return datosOError(valor);
}

export function terminada(importacion: Importacion): boolean {
  return importacion.estado === "COMPLETADA" || importacion.estado === "RECHAZADA";
}
