// Un fetch falso para probar el cliente de API sin red: responde, en orden, lo que el test le
// prepara (una respuesta o un fallo de red) y guarda cada petición para comprobarla.

export type Guion = Response | "fallo-de-red";

export interface PeticionVista {
  metodo: string;
  url: string;
  cabeceras: Headers;
  cuerpo: string;
}

export function respuestaJson(status: number, cuerpo: unknown): Response {
  const tipo = status >= 400 ? "application/problem+json" : "application/json";
  return new Response(JSON.stringify(cuerpo), { status, headers: { "content-type": tipo } });
}

export function sinContenido(): Response {
  return new Response(null, { status: 204 });
}

export function problema(status: number, codigo: string): Response {
  return respuestaJson(status, {
    type: `urn:finanzas:problema:${codigo}`,
    title: codigo,
    status,
  });
}

export function crearFetchFalso(...guion: Guion[]): {
  fetch: typeof globalThis.fetch;
  peticiones: PeticionVista[];
} {
  const peticiones: PeticionVista[] = [];
  const pendientes = [...guion];
  const fetch = async (entrada: RequestInfo | URL): Promise<Response> => {
    const peticion = entrada instanceof Request ? entrada : new Request(entrada);
    peticiones.push({
      metodo: peticion.method,
      url: peticion.url,
      cabeceras: peticion.headers,
      cuerpo: await peticion.text(),
    });
    const siguiente = pendientes.shift();
    if (siguiente === undefined) {
      throw new Error("El fetch falso no tiene más respuestas preparadas.");
    }
    if (siguiente === "fallo-de-red") {
      throw new TypeError("Failed to fetch");
    }
    return siguiente;
  };
  return { fetch, peticiones };
}
