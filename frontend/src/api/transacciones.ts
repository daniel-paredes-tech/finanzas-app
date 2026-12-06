// Operaciones de la API de transacciones (docs/api.md), con idempotencia y bloqueo optimista.

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { aEtag } from "./etag";
import {
  datosOError,
  editarConRelectura,
  eliminarConReintentos,
  type OpcionesEscritura,
  textoNormalizado,
} from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

export type Transaccion = components["schemas"]["Transaccion"];
export type TransaccionNueva = components["schemas"]["TransaccionNueva"];
export type DatosTransaccion = components["schemas"]["DatosTransaccion"];
export type ListaDeTransacciones = components["schemas"]["ListaDeTransacciones"];
export type MetodoPago = components["schemas"]["MetodoPago"];

export interface FiltrosDelMes {
  etiqueta?: string;
  metodoPago?: MetodoPago;
}

export async function listarMes(
  cliente: ClienteApi,
  mes: string,
  filtros: FiltrosDelMes = {},
): Promise<ListaDeTransacciones> {
  const { valor } = await conReintentosDeRed(() =>
    cliente.GET("/v1/transacciones", { params: { query: { mes, ...filtros } } }),
  );
  return datosOError(valor);
}

/**
 * Registra una transacción. `nueva.id` y `clave` los prepara quien llama **antes** del primer
 * intento y los repite en cualquier reintento (también en un doble toque): así nunca duplica.
 */
export async function registrar(
  cliente: ClienteApi,
  nueva: TransaccionNueva,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<Transaccion> {
  const { valor } = await conReintentosDeRed(
    () =>
      cliente.POST("/v1/transacciones", {
        params: { header: { "Idempotency-Key": clave } },
        body: nueva,
      }),
    opciones,
  );
  return datosOError(valor);
}

export interface Referencia {
  fecha: string;
  id: string;
  version: number;
}

export async function editar(
  cliente: ClienteApi,
  { fecha, id, version }: Referencia,
  datos: DatosTransaccion,
  opciones: OpcionesEscritura = {},
): Promise<Transaccion> {
  return editarConRelectura(
    () =>
      cliente.PUT("/v1/transacciones/{fecha}/{id}", {
        params: { path: { fecha, id }, header: { "If-Match": aEtag(version) } },
        body: datos,
      }),
    // Si la edición cambió la fecha, la transacción vive ya en la ruta nueva (ADR 0002).
    () => cliente.GET("/v1/transacciones/{fecha}/{id}", { params: { path: { fecha: datos.fecha, id } } }),
    (guardada) => mismosDatos(guardada, datos),
    version,
    opciones,
  );
}

export async function eliminar(
  cliente: ClienteApi,
  { fecha, id, version }: Referencia,
  opciones: OpcionesEscritura = {},
): Promise<void> {
  await eliminarConReintentos(
    () =>
      cliente.DELETE("/v1/transacciones/{fecha}/{id}", {
        params: { path: { fecha, id }, header: { "If-Match": aEtag(version) } },
      }),
    opciones,
  );
}

// Comparación prudente: si algo no coincide (p. ej. etiquetas que la API normalizó de otra
// forma), se trata como conflicto y la persona decide. Mejor un aviso de más que pisar un
// cambio de otro dispositivo.
function mismosDatos(guardada: Transaccion, datos: DatosTransaccion): boolean {
  return (
    guardada.fecha === datos.fecha &&
    guardada.tipo === datos.tipo &&
    guardada.importeCentimos === datos.importeCentimos &&
    guardada.categoria === datos.categoria &&
    guardada.metodoPago === datos.metodoPago &&
    guardada.naturalezaGasto === (datos.naturalezaGasto ?? null) &&
    guardada.nota === textoNormalizado(datos.nota) &&
    guardada.etiquetas.length === new Set(datos.etiquetas).size
  );
}
