// Configuración de la web, por variables de entorno (CLAUDE.md 3.3). Vite las incrusta al
// compilar (import.meta.env.VITE_*): son IDs públicos, no secretos. Las prepara
// scripts/config-frontend.sh leyéndolas de AWS; nada queda escrito a mano.
//
// Se valida al arrancar: con una variable que falta, la web falla con un mensaje claro en
// lugar de hacer peticiones a "undefined".

export interface Configuracion {
  apiUrl: string;
  userPoolId: string;
  clienteId: string;
}

export class ConfiguracionInvalida extends Error {
  override name = "ConfiguracionInvalida";
}

type Entorno = Partial<Record<string, string | undefined>>;

const VARIABLES = ["VITE_API_URL", "VITE_COGNITO_USER_POOL_ID", "VITE_COGNITO_CLIENTE_ID"] as const;

// https siempre, salvo una API local en desarrollo.
const URL_API = /^(https:\/\/[^\s/]+|http:\/\/localhost(:\d+)?)\/?$/;
const USER_POOL = /^[a-z]{2}-[a-z]+-\d_[A-Za-z0-9]+$/;
const CLIENTE = /^[a-z0-9]{20,128}$/;

export function leerConfiguracion(entorno: Entorno): Configuracion {
  const faltan = VARIABLES.filter((nombre) => !entorno[nombre]);
  if (faltan.length > 0) {
    throw new ConfiguracionInvalida(`Faltan variables de entorno: ${faltan.join(", ")}.`);
  }
  const apiUrl = entorno.VITE_API_URL ?? "";
  const userPoolId = entorno.VITE_COGNITO_USER_POOL_ID ?? "";
  const clienteId = entorno.VITE_COGNITO_CLIENTE_ID ?? "";
  if (!URL_API.test(apiUrl)) {
    throw new ConfiguracionInvalida("VITE_API_URL debe ser una URL https sin ruta.");
  }
  if (!USER_POOL.test(userPoolId)) {
    throw new ConfiguracionInvalida("VITE_COGNITO_USER_POOL_ID no tiene formato de User Pool.");
  }
  if (!CLIENTE.test(clienteId)) {
    throw new ConfiguracionInvalida("VITE_COGNITO_CLIENTE_ID no tiene formato de App Client.");
  }
  return { apiUrl: apiUrl.replace(/\/$/, ""), userPoolId, clienteId };
}
