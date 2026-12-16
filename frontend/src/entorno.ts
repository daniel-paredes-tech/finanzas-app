// El entorno de la web (ADR 0033, enmienda; plan 03, sección 5). El build marca solo index.html
// con data-entorno="staging" y la app lo lee del DOM al arrancar: así el JavaScript y el CSS son
// idénticos en staging y en producción. Puro: no toca el DOM al importarse (lo usa el plugin de
// Vite desde Node).

export type Entorno = "produccion" | "staging";

const ATRIBUTO = "data-entorno";
const MARCA = `${ATRIBUTO}="staging"`;

/** Traduce el valor de VITE_ENTORNO del build. Un valor raro es un error: mejor que falle el build. */
export function entornoDesdeVariable(valor: string | undefined): Entorno {
  if (valor === undefined || valor === "" || valor === "produccion") return "produccion";
  if (valor === "staging") return "staging";
  throw new Error(
    `VITE_ENTORNO no es válida: ${JSON.stringify(valor)}. Valores admitidos: "staging", "produccion" o sin definir.`,
  );
}

/** Añade data-entorno="staging" a la etiqueta <html> (una sola vez). En producción no toca nada. */
export function marcarEntornoEnHtml(html: string, entorno: Entorno): string {
  if (entorno === "produccion") return html;
  const etiqueta = /<html\b[^>]*>/i.exec(html);
  if (etiqueta === null) throw new Error("El HTML no tiene etiqueta <html> que marcar.");
  // Solo cuenta la marca dentro de la propia etiqueta, no en un comentario de antes.
  if (etiqueta[0].includes(MARCA)) return html;
  const fin = etiqueta.index + etiqueta[0].length - 1;
  return `${html.slice(0, fin)} ${MARCA}${html.slice(fin)}`;
}

/** Lee el entorno de la raíz del documento. Nunca lanza: lo que no sea "staging" es producción. */
export function entornoDelDocumento(raiz: HTMLElement): Entorno {
  return raiz.getAttribute(ATRIBUTO) === "staging" ? "staging" : "produccion";
}

export function tituloDe(entorno: Entorno): string {
  return entorno === "staging" ? "[staging] finanzas-app" : "finanzas-app";
}
