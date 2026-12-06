// Operaciones de la API de plantillas (docs/api.md, ADR 0012), con idempotencia y bloqueo
// optimista. Registrar desde una plantilla no está aquí: es un alta de transacción con
// `origen = PLANTILLA` (transacciones.ts, ADR 0005).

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

export type Plantilla = components["schemas"]["Plantilla"];
export type PlantillaNueva = components["schemas"]["PlantillaNueva"];
export type DatosPlantilla = components["schemas"]["DatosPlantilla"];

export async function listarPlantillas(cliente: ClienteApi): Promise<Plantilla[]> {
  const { valor } = await conReintentosDeRed(() => cliente.GET("/v1/plantillas"));
  return datosOError(valor).plantillas;
}

export async function crearPlantilla(
  cliente: ClienteApi,
  nueva: PlantillaNueva,
  clave: string,
  opciones: OpcionesEscritura = {},
): Promise<Plantilla> {
  return crearConReintentos(
    () =>
      cliente.POST("/v1/plantillas", {
        params: { header: { "Idempotency-Key": clave } },
        body: nueva,
      }),
    opciones,
  );
}

export async function editarPlantilla(
  cliente: ClienteApi,
  { id, version }: { id: string; version: number },
  datos: DatosPlantilla,
  opciones: OpcionesEscritura = {},
): Promise<Plantilla> {
  return editarConRelectura(
    () =>
      cliente.PUT("/v1/plantillas/{id}", {
        params: { path: { id }, header: { "If-Match": aEtag(version) } },
        body: datos,
      }),
    () => cliente.GET("/v1/plantillas/{id}", { params: { path: { id } } }),
    (guardada) =>
      guardada.nombre === datos.nombre.trim() &&
      guardada.tipo === datos.tipo &&
      guardada.importeCentimos === (datos.importeCentimos ?? null) &&
      guardada.categoria === datos.categoria &&
      guardada.metodoPago === (datos.metodoPago ?? null) &&
      guardada.naturalezaGasto === (datos.naturalezaGasto ?? null) &&
      mismasEtiquetas(guardada.etiquetas, datos.etiquetas) &&
      guardada.orden === (datos.orden ?? 0),
    version,
    opciones,
  );
}

export async function eliminarPlantilla(
  cliente: ClienteApi,
  { id, version }: { id: string; version: number },
  opciones: OpcionesEscritura = {},
): Promise<void> {
  await eliminarConReintentos(
    () =>
      cliente.DELETE("/v1/plantillas/{id}", {
        params: { path: { id }, header: { "If-Match": aEtag(version) } },
      }),
    opciones,
  );
}
