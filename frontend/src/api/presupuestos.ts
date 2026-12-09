// Operaciones de la API de presupuestos (ADR 0022): uno por categoría de gasto. El PUT crea con
// `If-None-Match: *` o cambia el límite con `If-Match` (bloqueo optimista, CLAUDE.md 3.4).

import type { ClienteApi } from "./cliente";
import type { components } from "./esquema";
import { aEtag } from "./etag";
import { datosOError, editarConRelectura, eliminarConReintentos, type OpcionesEscritura } from "./escrituras";
import { conReintentosDeRed } from "./reintentos";

export type Presupuesto = components["schemas"]["Presupuesto"];
export type CategoriaGasto = components["schemas"]["CategoriaGasto"];

export async function listarPresupuestos(cliente: ClienteApi): Promise<Presupuesto[]> {
  const { valor } = await conReintentosDeRed(() => cliente.GET("/v1/presupuestos"));
  return datosOError(valor).presupuestos;
}

/**
 * Crea el presupuesto de una categoría. Si un reintento tras un fallo de red recibe 412, el
 * primer intento pudo guardarse: se relee y, si lo guardado es lo enviado en la versión 1, era
 * nuestra escritura. Si no, el 412 es de verdad (ya existía: hay que editarlo).
 */
export async function crearPresupuesto(
  cliente: ClienteApi,
  categoria: CategoriaGasto,
  limiteMensualCentimos: number,
  opciones: OpcionesEscritura = {},
): Promise<Presupuesto> {
  const ruta = { path: { categoria } };
  const { valor, intento } = await conReintentosDeRed(
    () =>
      cliente.PUT("/v1/presupuestos/{categoria}", {
        params: { ...ruta, header: { "If-None-Match": "*" } },
        body: { limiteMensualCentimos },
      }),
    opciones,
  );
  if (valor.response.status === 412 && intento > 1) {
    const guardado = datosOError(await cliente.GET("/v1/presupuestos/{categoria}", { params: ruta }));
    if (guardado.version === 1 && guardado.limiteMensualCentimos === limiteMensualCentimos) {
      return guardado;
    }
  }
  return datosOError(valor);
}

export async function cambiarLimite(
  cliente: ClienteApi,
  { categoria, version }: { categoria: CategoriaGasto; version: number },
  limiteMensualCentimos: number,
  opciones: OpcionesEscritura = {},
): Promise<Presupuesto> {
  const ruta = { path: { categoria } };
  return editarConRelectura(
    () =>
      cliente.PUT("/v1/presupuestos/{categoria}", {
        params: { ...ruta, header: { "If-Match": aEtag(version) } },
        body: { limiteMensualCentimos },
      }),
    () => cliente.GET("/v1/presupuestos/{categoria}", { params: ruta }),
    (guardado) => guardado.limiteMensualCentimos === limiteMensualCentimos,
    version,
    opciones,
  );
}

export async function eliminarPresupuesto(
  cliente: ClienteApi,
  { categoria, version }: { categoria: CategoriaGasto; version: number },
  opciones: OpcionesEscritura = {},
): Promise<void> {
  await eliminarConReintentos(
    () =>
      cliente.DELETE("/v1/presupuestos/{categoria}", {
        params: { path: { categoria }, header: { "If-Match": aEtag(version) } },
      }),
    opciones,
  );
}
