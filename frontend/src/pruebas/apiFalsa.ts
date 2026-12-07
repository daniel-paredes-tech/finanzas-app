// Una API falsa en memoria para probar las pantallas: guarda plantillas y transacciones,
// aplica la idempotencia como la real (misma Idempotency-Key → misma respuesta, sin duplicar;
// mismo id con otra clave → 409) y el bloqueo optimista (If-Match → 412 o 404).
//
// No sustituye a la prueba de extremo a extremo contra AWS: solo permite comprobar que la web
// hace las peticiones correctas, y cuántas.

import type { components } from "../api/esquema";

type Plantilla = components["schemas"]["Plantilla"];
type Transaccion = components["schemas"]["Transaccion"];
type ResumenDelMes = components["schemas"]["ResumenDelMes"];
type Proyeccion = components["schemas"]["Proyeccion"];
type FilaDeComparativa = components["schemas"]["FilaDeComparativa"];

/** "2026-12" desplazado `n` meses. */
function desplazarMes(mes: string, n: number): string {
  const [anio, numero] = mes.split("-").map(Number);
  const fecha = new Date(anio ?? 0, (numero ?? 1) - 1 + n, 1);
  return `${String(fecha.getFullYear())}-${String(fecha.getMonth() + 1).padStart(2, "0")}`;
}

export interface PeticionRegistrada {
  metodo: string;
  ruta: string;
  cabeceras: Headers;
  cuerpo: unknown;
}

const AHORA = "2026-12-07T10:00:00Z";

function json(status: number, cuerpo: unknown): Response {
  const tipo = status >= 400 ? "application/problem+json" : "application/json";
  return new Response(JSON.stringify(cuerpo), { status, headers: { "content-type": tipo } });
}

function problema(status: number, codigo: string, errores?: { campo: string; mensaje: string }[]): Response {
  return json(status, { type: `urn:finanzas:problema:${codigo}`, title: codigo, status, ...(errores && { errores }) });
}

export class ApiFalsa {
  plantillas: Plantilla[] = [];
  transacciones: Transaccion[] = [];
  /** Los resúmenes calculados, por mes (en la API real los calcula informes con los eventos). */
  resumenes = new Map<string, ResumenDelMes>();
  /** Las proyecciones, por fecha `hoy`. Sin una preparada: todo a 0 y sin ingresos. */
  proyecciones = new Map<string, Proyeccion>();
  /** Los contadores de usos, por id de plantilla (ADR 0018). Sin contador: 0. */
  usosDePlantillas = new Map<string, number>();
  peticiones: PeticionRegistrada[] = [];
  /** Respuestas preparadas para la siguiente petición que coincida: un fallo de red o una respuesta. */
  private preparadas: { metodo: string; ruta: RegExp; respuesta: "fallo-de-red" | (() => Response) }[] = [];
  private respuestasPorClave = new Map<string, { cuerpo: string; status: number; respuesta: unknown }>();
  private retenidas: (() => void)[] = [];
  private retener = false;

  /** Las siguientes peticiones no responden hasta llamar a soltar(). */
  pausar(): void {
    this.retener = true;
  }

  soltar(): void {
    this.retener = false;
    this.retenidas.splice(0).forEach((seguir) => {
      seguir();
    });
  }

  /** La próxima petición que coincida con el método y la ruta tendrá esta respuesta. */
  preparar(metodo: string, ruta: RegExp, respuesta: "fallo-de-red" | (() => Response)): void {
    this.preparadas.push({ metodo, ruta, respuesta });
  }

  peticionesA(metodo: string, ruta: RegExp): PeticionRegistrada[] {
    return this.peticiones.filter((p) => p.metodo === metodo && ruta.test(p.ruta));
  }

  readonly fetch = async (entrada: RequestInfo | URL): Promise<Response> => {
    const peticion = entrada instanceof Request ? entrada : new Request(entrada);
    const url = new URL(peticion.url);
    const texto = await peticion.text();
    const registrada: PeticionRegistrada = {
      metodo: peticion.method,
      ruta: url.pathname + url.search,
      cabeceras: peticion.headers,
      cuerpo: texto === "" ? null : JSON.parse(texto),
    };
    this.peticiones.push(registrada);
    if (this.retener) {
      await new Promise<void>((seguir) => this.retenidas.push(seguir));
    }
    const indice = this.preparadas.findIndex((p) => p.metodo === registrada.metodo && p.ruta.test(registrada.ruta));
    if (indice >= 0) {
      const [preparada] = this.preparadas.splice(indice, 1);
      if (preparada?.respuesta === "fallo-de-red") throw new TypeError("Failed to fetch");
      if (preparada) return preparada.respuesta();
    }
    return this.responder(registrada, url, texto);
  };

  private responder(p: PeticionRegistrada, url: URL, texto: string): Response {
    const partes = url.pathname.split("/").filter(Boolean); // ["v1", "transacciones", fecha, id]
    if (partes[1] === "plantillas") return this.plantillasRuta(p, partes[2], texto);
    if (partes[1] === "transacciones") return this.transaccionesRuta(p, url, partes[2], partes[3], texto);
    if (partes[1] === "informes" && p.metodo === "GET") return this.informesRuta(url, partes[2]);
    return problema(404, "no-encontrada");
  }

  /** Como la API: un mes sin resumen es todo cero; la evolución, de más antiguo a más reciente. */
  private informesRuta(url: URL, recurso?: string): Response {
    const resumen = (mes: string): ResumenDelMes =>
      this.resumenes.get(mes) ?? {
        mes,
        ingresos: 0,
        gastos: 0,
        fijos: 0,
        variables: 0,
        porCategoria: {},
        porMetodoPago: {},
        tasaAhorroPuntosBasicos: null,
        numTransacciones: 0,
        recalculadoEn: null,
      };
    if (recurso === "resumen") return json(200, resumen(url.searchParams.get("mes") ?? ""));
    if (recurso === "evolucion") {
      const [anio, numero] = (url.searchParams.get("hasta") ?? "").split("-").map(Number);
      const cuantos = Number(url.searchParams.get("meses") ?? "6");
      const meses = Array.from({ length: cuantos }, (_, i) => {
        const fecha = new Date(anio ?? 0, (numero ?? 1) - 1 - (cuantos - 1 - i), 1);
        const mes = `${String(fecha.getFullYear())}-${String(fecha.getMonth() + 1).padStart(2, "0")}`;
        const { ingresos, gastos, tasaAhorroPuntosBasicos } = resumen(mes);
        return { mes, ingresos, gastos, tasaAhorroPuntosBasicos };
      });
      return json(200, { meses });
    }
    if (recurso === "proyeccion") {
      const hoy = url.searchParams.get("hoy") ?? "";
      return json(200, this.proyecciones.get(hoy) ?? proyeccionVacia(hoy));
    }
    if (recurso === "comparativa") return json(200, comparativa(url.searchParams.get("mes") ?? "", resumen));
    return problema(404, "no-encontrada");
  }

  /** `crear` devuelve un Response (error) o el recurso creado (201), que se guarda con la clave. */
  private conIdempotencia(p: PeticionRegistrada, texto: string, crear: () => Response | object): Response {
    const clave = p.cabeceras.get("idempotency-key") ?? "";
    const previa = this.respuestasPorClave.get(`${p.ruta}#${clave}`);
    if (previa) {
      return previa.cuerpo === texto ? json(previa.status, previa.respuesta) : problema(422, "clave-de-idempotencia-reutilizada");
    }
    const resultado = crear();
    if (resultado instanceof Response) {
      return resultado; // los errores no se guardan: se puede corregir y reintentar
    }
    this.respuestasPorClave.set(`${p.ruta}#${clave}`, { cuerpo: texto, status: 201, respuesta: resultado });
    return json(201, resultado);
  }

  private transaccionesRuta(p: PeticionRegistrada, url: URL, fecha?: string, id?: string, texto = ""): Response {
    if (p.metodo === "GET" && fecha === undefined) {
      const mes = url.searchParams.get("mes") ?? "";
      // Los filtros, como la API: la etiqueta se normaliza igual que al guardar (simplificado).
      const etiqueta = url.searchParams.get("etiqueta")?.replace(/^#/, "").trim().toLowerCase();
      const metodo = url.searchParams.get("metodoPago");
      const delMes = this.transacciones
        .filter((t) => t.fecha.startsWith(mes))
        .filter((t) => etiqueta === undefined || t.etiquetas.includes(etiqueta))
        .filter((t) => metodo === null || t.metodoPago === metodo)
        .sort((a, b) => b.fecha.localeCompare(a.fecha) || b.creadoEn.localeCompare(a.creadoEn));
      return json(200, { mes, transacciones: delMes, truncado: false });
    }
    if (p.metodo === "POST") {
      return this.conIdempotencia(p, texto, () => {
        const nueva = p.cuerpo as components["schemas"]["TransaccionNueva"];
        // Más estricta que la real (que comprueba fecha e id): aquí basta el id. Los tests no ven,
        // por tanto, el caso raro del mismo id en otra fecha (ADR 0013, decisión 10).
        if (this.transacciones.some((t) => t.id === nueva.id)) return problema(409, "conflicto");
        const creada: Transaccion = {
          id: nueva.id,
          fecha: nueva.fecha,
          tipo: nueva.tipo,
          importeCentimos: nueva.importeCentimos,
          categoria: nueva.categoria as Transaccion["categoria"],
          metodoPago: nueva.metodoPago,
          naturalezaGasto: nueva.naturalezaGasto ?? null,
          etiquetas: nueva.etiquetas.map((e) => e.replace(/^#/, "").trim().toLowerCase()),
          nota: nueva.nota?.trim() ? nueva.nota.trim() : null,
          origen: nueva.origen ?? "MANUAL",
          origenId: nueva.origenId ?? null,
          version: 1,
          creadoEn: `${AHORA.slice(0, -1)}.${String(this.transacciones.length).padStart(3, "0")}Z`,
          actualizadoEn: AHORA,
        };
        this.transacciones.push(creada);
        return creada;
      });
    }
    const actual = this.transacciones.find((t) => t.id === id && t.fecha === fecha);
    if (!actual) return problema(404, "no-encontrada");
    if (p.metodo === "GET") return json(200, actual);
    if (p.cabeceras.get("if-match") !== `"${String(actual.version)}"`) return problema(412, "version-distinta");
    if (p.metodo === "DELETE") {
      this.transacciones = this.transacciones.filter((t) => t !== actual);
      return new Response(null, { status: 204 });
    }
    return problema(400, "validacion");
  }

  private plantillasRuta(p: PeticionRegistrada, id?: string, texto = ""): Response {
    if (p.metodo === "GET" && id === undefined) {
      const ordenadas = [...this.plantillas].sort((a, b) => a.orden - b.orden || a.nombre.localeCompare(b.nombre));
      // Como la API: `usos` solo en el listado.
      return json(200, { plantillas: ordenadas.map((x) => ({ ...x, usos: this.usosDePlantillas.get(x.id) ?? 0 })) });
    }
    if (p.metodo === "POST") {
      return this.conIdempotencia(p, texto, () => {
        const nueva = p.cuerpo as components["schemas"]["PlantillaNueva"];
        if (this.plantillas.length >= 30) return problema(409, "limite-alcanzado");
        if (this.plantillas.some((x) => x.id === nueva.id)) return problema(409, "conflicto");
        const creada = this.aPlantilla(nueva.id, nueva, 1);
        this.plantillas.push(creada);
        return creada;
      });
    }
    const actual = this.plantillas.find((x) => x.id === id);
    if (!actual) return problema(404, "no-encontrada");
    if (p.metodo === "GET") return json(200, actual);
    if (p.cabeceras.get("if-match") !== `"${String(actual.version)}"`) return problema(412, "version-distinta");
    if (p.metodo === "DELETE") {
      this.plantillas = this.plantillas.filter((x) => x !== actual);
      return new Response(null, { status: 204 });
    }
    const editada = this.aPlantilla(actual.id, p.cuerpo as components["schemas"]["DatosPlantilla"], actual.version + 1);
    this.plantillas = this.plantillas.map((x) => (x === actual ? editada : x));
    return json(200, editada);
  }

  private aPlantilla(id: string, datos: components["schemas"]["DatosPlantilla"], version: number): Plantilla {
    return {
      id,
      nombre: datos.nombre.trim(),
      tipo: datos.tipo,
      importeCentimos: datos.importeCentimos ?? null,
      categoria: datos.categoria as Plantilla["categoria"],
      metodoPago: datos.metodoPago ?? null,
      naturalezaGasto: datos.naturalezaGasto ?? null,
      etiquetas: datos.etiquetas,
      orden: datos.orden ?? 0,
      version,
      creadoEn: AHORA,
      actualizadoEn: AHORA,
    };
  }
}

export { problema as problemaFalso };

/** Una proyección sin movimientos, como la de la API (ADR 0021). */
export function proyeccionVacia(hoy: string): Proyeccion {
  const [anio, numero, dia] = hoy.split("-").map(Number);
  const diasDelMes = new Date(anio ?? 0, numero ?? 1, 0).getDate();
  return {
    mes: hoy.slice(0, 7),
    hoy,
    diasDelMes,
    diasTranscurridos: dia ?? 1,
    diasRestantes: diasDelMes - (dia ?? 1) + 1,
    ingresos: 0,
    fijos: 0,
    recurrentesPendientes: 0,
    variablesHastaHoy: 0,
    variablesFuturos: 0,
    proyeccionGastos: 0,
    puedoGastarHoy: null,
    motivoSinPuedoGastar: "SIN_INGRESOS",
  };
}

/** La comparativa calculada con los resúmenes, con las mismas reglas que la API (ADR 0021). */
function comparativa(mes: string, resumen: (mes: string) => ResumenDelMes) {
  const actual = resumen(mes);
  const anterior = resumen(desplazarMes(mes, -1));
  const conDatos = [1, 2, 3].map((n) => resumen(desplazarMes(mes, -n))).filter((r) => r.numTransacciones > 0);
  const fila = (valor: (r: ResumenDelMes) => number): FilaDeComparativa => ({
    actual: valor(actual),
    anterior: valor(anterior),
    // Solo importes positivos: Math.round redondea los ,5 hacia arriba, como la API.
    media: conDatos.length === 0 ? null : Math.round(conDatos.reduce((s, r) => s + valor(r), 0) / conDatos.length),
  });
  const nombres = [...new Set([actual, ...conDatos].flatMap((r) => Object.keys(r.porCategoria)))].sort();
  return {
    mes,
    mesAnterior: desplazarMes(mes, -1),
    mesesEnLaMedia: conDatos.length,
    ingresos: fila((r) => r.ingresos),
    gastos: fila((r) => r.gastos),
    categorias: nombres.map((categoria) => ({ categoria, ...fila((r) => r.porCategoria[categoria] ?? 0) })),
  };
}
