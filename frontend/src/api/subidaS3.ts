// Subida directa del navegador a S3 con una presigned POST (ADR 0020 y 0024). La usan la
// importación de CSV y las fotos de tickets: el archivo no pasa por la API.

/** S3 rechazó la subida (p. ej. archivo demasiado grande, de otro tipo o URL caducada). */
export class ErrorDeSubida extends Error {
  override name = "ErrorDeSubida";

  constructor(readonly status: number) {
    super(`S3 respondió ${String(status)} a la subida.`);
  }
}

/**
 * Sube el archivo con la presigned POST: todos los campos tal cual y el archivo el último (S3
 * ignora lo que venga después de `file`). Sin cabecera Authorization: la firma va en los campos.
 */
export async function subirArchivo(
  subida: { url: string; campos: Record<string, string> },
  archivo: Blob,
  hacerFetch: typeof fetch = fetch,
): Promise<void> {
  const formulario = new FormData();
  for (const [nombre, valor] of Object.entries(subida.campos)) formulario.append(nombre, valor);
  formulario.append("file", archivo);
  const respuesta = await hacerFetch(subida.url, { method: "POST", body: formulario });
  if (!respuesta.ok) throw new ErrorDeSubida(respuesta.status);
}
