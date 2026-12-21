// Textos de los motivos por los que un elemento no se importa (D10; ADR 0036, "Catálogo de
// motivos"). Tipado con el código generado del contrato: si el contrato añade uno, TypeScript
// obliga a darle texto. `parte-no-encontrada` no va entre paréntesis: tiene su propia alerta.

import type { components } from "../api/esquema";

export type Motivo = components["schemas"]["MotivoDePortabilidad"];

export const TEXTO_DE_MOTIVO: Record<Motivo, string> = {
  "datos-no-validos": "no cumplen las reglas de la app",
  repetido: "estaban repetidos en el archivo",
  "mes-posterior": "tenían meses posteriores a la exportación",
  "limite-alcanzado": "superan el máximo que admite la app",
  "parte-no-encontrada": "no se ha podido leer esta parte",
};

/** Los textos unidos por "; ", sin `parte-no-encontrada` (va en una alerta aparte). */
export function textosDeMotivos(motivos: readonly Motivo[]): string {
  return motivos
    .filter((m) => m !== "parte-no-encontrada")
    .map((m) => TEXTO_DE_MOTIVO[m])
    .join("; ");
}
