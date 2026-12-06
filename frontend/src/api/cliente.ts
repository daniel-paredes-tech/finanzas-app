// Cliente HTTP tipado de la API. Los tipos salen de contratos/api/openapi.yaml (esquema.d.ts,
// generado en cada lint, test y build): si el contrato cambia, el código que no lo cumpla deja
// de compilar. El frontend solo conoce la API, nunca DynamoDB (CLAUDE.md 3.2).

import createClient, { type Client, type Middleware } from "openapi-fetch";

import type { paths } from "./esquema";

export type ClienteApi = Client<paths>;

export interface OpcionesCliente {
  baseUrl: string;
  /** El access token de Cognito (ADR 0011), o null sin sesión (la API responderá 401). */
  obtenerToken: () => Promise<string | null>;
  fetch?: typeof globalThis.fetch;
}

export function crearClienteApi({ baseUrl, obtenerToken, fetch }: OpcionesCliente): ClienteApi {
  const cliente = createClient<paths>(fetch === undefined ? { baseUrl } : { baseUrl, fetch });
  const autenticacion: Middleware = {
    async onRequest({ request }) {
      const token = await obtenerToken();
      if (token !== null) {
        request.headers.set("Authorization", `Bearer ${token}`);
      }
      return request;
    },
  };
  cliente.use(autenticacion);
  return cliente;
}
