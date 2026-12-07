// Errores de la API, ya tipados. La API responde problem+json (RFC 9457, docs/api.md), también
// el 429 del cupo diario (`cupo-agotado`, ADR 0019), y API Gateway, con su propio formato
// ({"message": ...}), los 401 del authorizer y los 429 del throttling.

export interface ErrorDeCampo {
  campo: string;
  mensaje: string;
}

const PREFIJO = "urn:finanzas:problema:";

export class ErrorDeApi extends Error {
  override name = "ErrorDeApi";

  constructor(
    readonly status: number,
    // El código del problema sin el prefijo (`version-distinta`), o null si no es problem+json.
    readonly tipo: string | null,
    readonly errores: readonly ErrorDeCampo[] = [],
  ) {
    super(`La API respondió ${String(status)}${tipo === null ? "" : ` (${tipo})`}.`);
  }

  static desde(status: number, cuerpo: unknown): ErrorDeApi {
    if (typeof cuerpo !== "object" || cuerpo === null) {
      return new ErrorDeApi(status, null);
    }
    const { type, errores } = cuerpo as { type?: unknown; errores?: unknown };
    const tipo = typeof type === "string" && type.startsWith(PREFIJO) ? type.slice(PREFIJO.length) : null;
    return new ErrorDeApi(status, tipo, Array.isArray(errores) ? errores.filter(esErrorDeCampo) : []);
  }
}

function esErrorDeCampo(valor: unknown): valor is ErrorDeCampo {
  if (typeof valor !== "object" || valor === null) {
    return false;
  }
  const { campo, mensaje } = valor as { campo?: unknown; mensaje?: unknown };
  return typeof campo === "string" && typeof mensaje === "string";
}

/** fetch no llegó a tener respuesta (sin red, DNS, conexión cortada). Se puede reintentar. */
export function esErrorDeRed(error: unknown): boolean {
  return error instanceof TypeError;
}
