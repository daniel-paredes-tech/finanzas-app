// Operaciones de los tickets con IA (ADR 0024).
//
// 1. pedirUrlDeSubida: la API crea el ticket (gasta una de las 10 fotos del día) y devuelve una
//    presigned POST de S3. Con Idempotency-Key: un reintento no gasta otra.
// 2. subirArchivo (subidaS3.ts): el navegador sube la foto (JPEG, como mucho 2 MB) directo a S3.
// 3. obtenerTicket: se consulta hasta que deja de estar PROCESANDO.
// 4. Confirmar NO es una operación de tickets: el cliente registra la transacción con
//    `POST /v1/transacciones` (origen TICKET y el id del ticket, ADR 0005 y 0024).

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { aEtag } from "./etag";
import { crearConReintentos, datosOError, eliminarConReintentos, type OpcionesEscritura } from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

export type Ticket = components["schemas"]["Ticket"];
export type DatosExtraidos = components["schemas"]["DatosExtraidos"];
export type UrlDeSubidaDeTicket = components["schemas"]["UrlDeSubidaDeTicket"];

export const TAMANO_MAXIMO_BYTES = 2 * 1024 * 1024;

export async function pedirUrlDeSubida(
  cliente: ClienteApi,
  id: string,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<UrlDeSubidaDeTicket> {
  return crearConReintentos(
    () =>
      cliente.POST("/v1/tickets/url-subida", {
        params: { header: { "Idempotency-Key": clave } },
        body: { id },
      }),
    opciones,
  );
}

/** Los tickets abiertos (por revisar, en proceso o fallidos), los más recientes primero. */
export async function listarTickets(cliente: ClienteApi): Promise<Ticket[]> {
  const { valor } = await conReintentosDeRed(() => cliente.GET("/v1/tickets"));
  return datosOError(valor).tickets;
}

export async function obtenerTicket(cliente: ClienteApi, id: string): Promise<Ticket> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/tickets/{id}", { params: { path: { id } } }),
  );
  return datosOError(valor);
}

/** Descarta el ticket y borra su foto. Con la versión leída (If-Match): 412 si ha cambiado. */
export async function eliminarTicket(
  cliente: ClienteApi,
  { id, version }: { id: string; version: number },
  opciones: OpcionesEscritura = {},
): Promise<void> {
  await eliminarConReintentos(
    () =>
      cliente.DELETE("/v1/tickets/{id}", {
        params: { path: { id }, header: { "If-Match": aEtag(version) } },
      }),
    opciones,
  );
}
