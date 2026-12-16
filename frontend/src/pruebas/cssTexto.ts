// Lectura mínima de CSS como texto para los tests de estilos (mejora 03, secciones 8.2 A y B).
// No es un analizador de CSS completo: entiende comentarios, llaves, `@layer`, `@media` y
// declaraciones, que es todo lo que usa `estilos.css`.

export function quitarComentarios(css: string): string {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
}

export function normalizarEspacios(texto: string): string {
  return texto.replace(/\s+/g, " ").trim();
}

/** Índice de la `}` que cierra la `{` de la posición `abre`. Lanza si no se cierra. */
export function cierreDeLlave(css: string, abre: number): number {
  let profundidad = 0;
  for (let i = abre; i < css.length; i++) {
    if (css[i] === "{") profundidad++;
    else if (css[i] === "}") {
      profundidad--;
      if (profundidad === 0) return i;
    }
  }
  throw new Error("CSS con llaves sin cerrar");
}

export interface Elemento {
  /** Lo que va antes de la llave o del punto y coma: el selector o la regla `@...`. */
  readonly preludio: string;
  /** El contenido del bloque, o `null` si es una sentencia (`@layer a, b;`). */
  readonly cuerpo: string | null;
}

/** Los elementos de primer nivel de un CSS (sin comentarios). */
export function elementosDeNivelSuperior(css: string): Elemento[] {
  const elementos: Elemento[] = [];
  let i = 0;
  while (i < css.length) {
    const llave = css.indexOf("{", i);
    const punto = css.indexOf(";", i);
    if (punto !== -1 && (llave === -1 || punto < llave)) {
      elementos.push({ preludio: normalizarEspacios(css.slice(i, punto)), cuerpo: null });
      i = punto + 1;
    } else if (llave !== -1) {
      const cierre = cierreDeLlave(css, llave);
      elementos.push({
        preludio: normalizarEspacios(css.slice(i, llave)),
        cuerpo: css.slice(llave + 1, cierre),
      });
      i = cierre + 1;
    } else {
      const resto = normalizarEspacios(css.slice(i));
      if (resto) elementos.push({ preludio: resto, cuerpo: null });
      break;
    }
  }
  return elementos;
}

/** Los contenidos de todos los bloques `@layer <capa> { ... }` del CSS (sin comentarios). */
export function cuerposDeCapa(css: string, capa: string): string[] {
  return elementosDeNivelSuperior(css)
    .filter((e) => e.cuerpo !== null && e.preludio === `@layer ${capa}`)
    .map((e) => e.cuerpo ?? "");
}

/** El texto sin los bloques de las reglas `@...` de primer nivel (`@media`, etc.). */
export function sinBloquesArroba(css: string): string {
  return elementosDeNivelSuperior(css)
    .filter((e) => !(e.cuerpo !== null && e.preludio.startsWith("@")))
    .map((e) => (e.cuerpo === null ? `${e.preludio};` : `${e.preludio} {${e.cuerpo}}`))
    .join("\n");
}

export interface Declaracion {
  readonly propiedad: string;
  readonly valor: string;
  /** Los preludios de los bloques que la contienen, de fuera adentro. */
  readonly contexto: readonly string[];
}

/** Todas las declaraciones `propiedad: valor` con la cadena de bloques en la que están. */
export function declaraciones(css: string): Declaracion[] {
  const resultado: Declaracion[] = [];
  const pila: string[] = [];
  let inicio = 0;
  for (let i = 0; i < css.length; i++) {
    const ch = css[i];
    if (ch === "{") {
      pila.push(normalizarEspacios(css.slice(inicio, i)));
      inicio = i + 1;
    } else if (ch === ";" || ch === "}") {
      const texto = css.slice(inicio, i).trim();
      const m = /^(--[\w-]+|[a-zA-Z-]+)\s*:\s*([\s\S]*)$/.exec(texto);
      if (m?.[1] !== undefined && m[2] !== undefined && pila.length > 0) {
        resultado.push({
          propiedad: m[1],
          valor: normalizarEspacios(m[2]),
          contexto: [...pila],
        });
      }
      if (ch === "}") pila.pop();
      inicio = i + 1;
    }
  }
  return resultado;
}
