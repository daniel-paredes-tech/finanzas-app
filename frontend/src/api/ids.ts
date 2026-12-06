// IDs y claves de idempotencia que genera el cliente (CLAUDE.md 3.5): UUID v4 en minúsculas,
// como exige la API. crypto.randomUUID ya los da así, y solo existe en contextos seguros
// (https o localhost), que es donde corre la web.

export function nuevoUuid(): string {
  return crypto.randomUUID();
}
