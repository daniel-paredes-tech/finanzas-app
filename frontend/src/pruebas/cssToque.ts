// Altura mínima de lo pulsable (mejora 03, tanda 8; plan 3.2: `--alto-toque` = 2,75rem = 44 px).
// Lee `min-height` de `estilos.css` como lo haría el navegador, en lo que importa: resuelve
// `var()`, `max()`, `min()`, `calc()` y las unidades `rem` y `px`; elige la regla ganadora por capa,
// especificidad y orden; y solo mira los selectores que se pueden decidir sin estado (nada de
// `:hover`, `:has()`, `::`). Un valor que no sabe leer cuenta como "no llega".
import { type Declaracion, declaraciones, quitarComentarios } from "./cssTexto";
import { partesDeSelector } from "./cssLista";
import { CAPAS } from "./estructuraCss";

/** 44 px a 16 px por rem: el valor de `--alto-toque`. */
export const MINIMO_DE_TOQUE_REM = 2.75;

// --- valores ------------------------------------------------------------------------------------

interface Valor {
  readonly v: number;
  /** `true` si es una longitud (rem); `false` si es un número sin unidad. */
  readonly largo: boolean;
}

class ValorIlegible extends Error {}

class Lector {
  private pos = 0;
  constructor(
    private readonly texto: string,
    private readonly variables: ReadonlyMap<string, string>,
    private readonly profundidad: number,
  ) {}

  private saltar(): void {
    while (this.texto[this.pos] === " ") this.pos++;
  }

  private siguiente(): string {
    this.saltar();
    return this.texto[this.pos] ?? "";
  }

  expresion(): Valor {
    let acumulado = this.termino();
    for (;;) {
      const op = this.siguiente();
      if (op !== "+" && op !== "-") return acumulado;
      this.pos++;
      const otro = this.termino();
      if (otro.largo !== acumulado.largo) throw new ValorIlegible("suma de longitud y número");
      acumulado = { v: op === "+" ? acumulado.v + otro.v : acumulado.v - otro.v, largo: acumulado.largo };
    }
  }

  private termino(): Valor {
    let acumulado = this.factor();
    for (;;) {
      const op = this.siguiente();
      if (op !== "*" && op !== "/") return acumulado;
      this.pos++;
      const otro = this.factor();
      if (op === "*") {
        if (acumulado.largo && otro.largo) throw new ValorIlegible("longitud por longitud");
        acumulado = { v: acumulado.v * otro.v, largo: acumulado.largo || otro.largo };
      } else {
        if (otro.largo || otro.v === 0) throw new ValorIlegible("división no válida");
        acumulado = { v: acumulado.v / otro.v, largo: acumulado.largo };
      }
    }
  }

  private factor(): Valor {
    const c = this.siguiente();
    if (c === "-") {
      this.pos++;
      const f = this.factor();
      return { v: -f.v, largo: f.largo };
    }
    if (c === "(") {
      this.pos++;
      const dentro = this.expresion();
      this.cerrar();
      return dentro;
    }
    const resto = this.texto.slice(this.pos);
    const numero = /^(\d*\.?\d+)(rem|px|%)?(?![\w%-])/.exec(resto);
    if (numero?.[1] !== undefined) {
      this.pos += numero[0].length;
      const n = Number(numero[1]);
      if (numero[2] === "rem") return { v: n, largo: true };
      if (numero[2] === "px") return { v: n / 16, largo: true };
      if (numero[2] === "%") throw new ValorIlegible("porcentaje");
      return { v: n, largo: false };
    }
    const funcion = /^([a-z][\w-]*)\(/.exec(resto);
    if (funcion?.[1] === undefined) throw new ValorIlegible(`no entiendo "${resto}"`);
    this.pos += funcion[0].length;
    return this.llamada(funcion[1]);
  }

  private cerrar(): void {
    if (this.siguiente() !== ")") throw new ValorIlegible("falta )");
    this.pos++;
  }

  private llamada(nombre: string): Valor {
    if (nombre === "var") return this.variable();
    if (nombre === "calc") {
      const dentro = this.expresion();
      this.cerrar();
      return dentro;
    }
    if (nombre === "max" || nombre === "min") {
      const args: Valor[] = [this.expresion()];
      while (this.siguiente() === ",") {
        this.pos++;
        args.push(this.expresion());
      }
      this.cerrar();
      if (args.some((a) => !a.largo)) throw new ValorIlegible(`${nombre}() con números sin unidad`);
      const numeros = args.map((a) => a.v);
      return { v: nombre === "max" ? Math.max(...numeros) : Math.min(...numeros), largo: true };
    }
    throw new ValorIlegible(`función desconocida: ${nombre}()`); // env(), clamp()...
  }

  private variable(): Valor {
    let profundidad = 1;
    const inicio = this.pos;
    while (this.pos < this.texto.length && profundidad > 0) {
      const c = this.texto[this.pos];
      if (c === "(") profundidad++;
      else if (c === ")") profundidad--;
      this.pos++;
    }
    if (profundidad !== 0) throw new ValorIlegible("var( sin cerrar");
    const dentro = this.texto.slice(inicio, this.pos - 1);
    const coma = dentro.indexOf(",");
    const nombre = (coma === -1 ? dentro : dentro.slice(0, coma)).trim();
    const respaldo = coma === -1 ? undefined : dentro.slice(coma + 1).trim();
    const valor = this.variables.get(nombre) ?? respaldo;
    if (valor === undefined) throw new ValorIlegible(`${nombre} no está declarada`);
    if (this.profundidad > 10) throw new ValorIlegible("var() circular");
    return evaluar(valor, this.variables, this.profundidad + 1);
  }

  fin(): void {
    if (this.siguiente() !== "") throw new ValorIlegible(`sobra "${this.texto.slice(this.pos)}"`);
  }
}

function evaluar(texto: string, variables: ReadonlyMap<string, string>, profundidad: number): Valor {
  const lector = new Lector(texto.trim(), variables, profundidad);
  const valor = lector.expresion();
  lector.fin();
  return valor;
}

/** Las variables `--x` declaradas en `:root` (la última gana). */
export function variablesDeRaiz(css: string): Map<string, string> {
  const mapa = new Map<string, string>();
  for (const d of declaraciones(quitarComentarios(css))) {
    if (d.propiedad.startsWith("--") && d.contexto[d.contexto.length - 1] === ":root") mapa.set(d.propiedad, d.valor);
  }
  return mapa;
}

/** El valor en rem de una longitud (`rem`, `px`, `var()`, `max()`, `min()`, `calc()`), o `null` si no se sabe leer. */
export function aRem(valor: string, variables: ReadonlyMap<string, string> = new Map()): number | null {
  try {
    const r = evaluar(valor, variables, 0);
    if (r.largo) return r.v;
    return r.v === 0 ? 0 : null; // `0` sin unidad es una longitud válida
  } catch (error) {
    if (error instanceof ValorIlegible) return null;
    throw error;
  }
}

// --- selectores ---------------------------------------------------------------------------------

/** Un elemento del DOM descrito lo justo para decidir qué reglas lo alcanzan. */
export interface ElementoDeCss {
  readonly tag: string;
  readonly clases?: readonly string[];
  readonly atributos?: Readonly<Record<string, string>>;
  /** Del más externo al más interno (el último es el padre). */
  readonly ancestros?: readonly ElementoDeCss[];
}

interface Compuesto {
  readonly tag: string | null;
  readonly clases: string[];
  readonly atributos: { nombre: string; valor: string | null }[];
  readonly ids: number;
}

function leerCompuesto(texto: string): Compuesto | null {
  const m = /^([a-z][\w-]*|\*)?((?:[.#][\w-]+|\[[^\]]+\])*)$/i.exec(texto);
  if (m === null) return null; // lleva `:pseudo`, `::pseudo` o algo que no sé leer
  const compuesto: Compuesto = {
    tag: m[1] === undefined || m[1] === "*" ? null : m[1].toLowerCase(),
    clases: [],
    atributos: [],
    ids: 0,
  };
  for (const parte of (m[2] ?? "").match(/[.#][\w-]+|\[[^\]]+\]/g) ?? []) {
    if (parte.startsWith(".")) compuesto.clases.push(parte.slice(1));
    else if (parte.startsWith("#")) return null;
    else {
      const a = /^\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]$/.exec(parte);
      if (a?.[1] === undefined) return null;
      compuesto.atributos.push({ nombre: a[1], valor: a[2] ?? null });
    }
  }
  return compuesto;
}

interface Cadena {
  /** Compuestos de izquierda a derecha, con el combinador que los une al anterior. */
  readonly pasos: { combinador: " " | ">"; compuesto: Compuesto }[];
}

function leerCadena(parte: string): Cadena | null {
  const fichas = parte.trim().replace(/\s*>\s*/g, " > ").split(/\s+/);
  const pasos: Cadena["pasos"] = [];
  let combinador: " " | ">" = " ";
  for (const ficha of fichas) {
    if (ficha === ">") {
      combinador = ">";
      continue;
    }
    if (ficha === "+" || ficha === "~") return null;
    const compuesto = leerCompuesto(ficha);
    if (compuesto === null) return null;
    pasos.push({ combinador, compuesto });
    combinador = " ";
  }
  return pasos.length > 0 ? { pasos } : null;
}

function coincideCompuesto(c: Compuesto, el: ElementoDeCss): boolean {
  if (c.ids > 0) return false;
  if (c.tag !== null && c.tag !== el.tag) return false;
  if (!c.clases.every((clase) => el.clases?.includes(clase) === true)) return false;
  return c.atributos.every((a) => {
    const real = el.atributos?.[a.nombre];
    return real !== undefined && (a.valor === null || a.valor === real);
  });
}

/** `true` si la parte de selector alcanza al elemento (descendiente `a b` e hijo `a > b`). */
export function alcanza(parte: string, el: ElementoDeCss): boolean {
  const cadena = leerCadena(parte);
  if (cadena === null) return false;
  const arbol = [el, ...[...(el.ancestros ?? [])].reverse()]; // el elemento y sus ancestros, de dentro afuera
  const desde = (paso: number, indice: number): boolean => {
    const actual = cadena.pasos[paso];
    const nodo = arbol[indice];
    if (actual === undefined || nodo === undefined || !coincideCompuesto(actual.compuesto, nodo)) return false;
    if (paso === 0) return true;
    const union = actual.combinador;
    if (union === ">") return desde(paso - 1, indice + 1);
    for (let i = indice + 1; i < arbol.length; i++) if (desde(paso - 1, i)) return true;
    return false;
  };
  return desde(cadena.pasos.length - 1, 0);
}

function especificidad(parte: string): number {
  const cadena = leerCadena(parte);
  if (cadena === null) return 0;
  return cadena.pasos.reduce(
    (suma, { compuesto }) => suma + (compuesto.clases.length + compuesto.atributos.length) * 100 + (compuesto.tag === null ? 0 : 1),
    0,
  );
}

// --- altura mínima -------------------------------------------------------------------------------

const capaDe = (d: Declaracion): number => {
  const nombre = (d.contexto[0] ?? "").replace("@layer ", "");
  const indice = (CAPAS as readonly string[]).indexOf(nombre);
  return indice === -1 ? CAPAS.length : indice; // sin capa gana a todas
};

export interface AlturaMinima {
  /** El `min-height` ganador en rem; `null` si no hay regla o su valor no se sabe leer. */
  readonly rem: number | null;
  /** La regla ganadora (`@layer x > selector { min-height: valor }`), o `null`. */
  readonly regla: string | null;
}

/**
 * El `min-height` (o `min-block-size`) que gana para el elemento. Solo cuentan las reglas fuera de
 * `@media` (las de ancho o preferencias no se deciden sin saber la pantalla).
 */
export function alturaMinimaDe(css: string, el: ElementoDeCss): AlturaMinima {
  const todas = declaraciones(quitarComentarios(css));
  const variables = variablesDeRaiz(css);
  const candidatas = todas
    .map((d, orden) => ({ d, orden }))
    .filter(({ d }) => d.propiedad === "min-height" || d.propiedad === "min-block-size")
    .filter(({ d }) => !d.contexto.some((c) => c.startsWith("@media")))
    .flatMap(({ d, orden }) =>
      partesDeSelector(d.contexto[d.contexto.length - 1] ?? "")
        .filter((parte) => alcanza(parte, el))
        .map((parte) => ({ d, orden, capa: capaDe(d), esp: especificidad(parte) })),
    );
  candidatas.sort((a, b) => a.capa - b.capa || a.esp - b.esp || a.orden - b.orden);
  const ganadora = candidatas[candidatas.length - 1];
  if (ganadora === undefined) return { rem: null, regla: null };
  return {
    rem: aRem(ganadora.d.valor, variables),
    regla: `${ganadora.d.contexto.join(" > ")} { ${ganadora.d.propiedad}: ${ganadora.d.valor} }`,
  };
}

/** Los objetivos (por nombre) cuya altura mínima no llega a 2,75rem, con la regla que los deja cortos. */
export function objetivosSinAlturaDeToque(css: string, objetivos: readonly { nombre: string; el: ElementoDeCss }[]): string[] {
  return objetivos
    .map(({ nombre, el }) => ({ nombre, ...alturaMinimaDe(css, el) }))
    .filter(({ rem }) => rem === null || rem < MINIMO_DE_TOQUE_REM - 1e-9)
    .map(({ nombre, rem, regla }) => `${nombre}: ${rem === null ? "sin min-height legible" : `${rem.toString()}rem`} (${regla ?? "ninguna regla"})`);
}
