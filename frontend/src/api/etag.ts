// ETag fuerte con la versión entre comillas ("3"), como lo da la API (ADR 0009). El cliente
// lo devuelve tal cual en If-Match para editar o borrar.

const ETAG = /^"([1-9]\d{0,9})"$/;

export function aEtag(version: number): string {
  return `"${String(version)}"`;
}

export function versionDeEtag(etag: string | null): number | null {
  const encontrado = etag === null ? null : ETAG.exec(etag);
  return encontrado?.[1] === undefined ? null : Number(encontrado[1]);
}
