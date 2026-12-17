// Punto de entrada: lee la configuración, prepara la autenticación y el cliente de la API, y
// pinta la aplicación. Aquí, y solo aquí, se elige la implementación real (Amplify y fetch),
// como en el `entrada/` del backend.

import "./estilos.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { crearClienteApi } from "./api/cliente";
import { App } from "./App";
import { configurarAmplify, servicioAmplify } from "./autenticacion/amplify";
import { ConfiguracionInvalida, leerConfiguracion } from "./configuracion";
import { entornoDelDocumento, tituloDe } from "./entorno";
import { aplicarTema, leerTemaGuardado } from "./tema/tema";

// El tema, antes de pintar nada: así no se ve un instante el verde al entrar (ADR 0013).
aplicarTema(leerTemaGuardado());
// El entorno lo marca el build solo en index.html (ADR 0033, enmienda): el JS es el mismo en los dos.
const entorno = entornoDelDocumento(document.documentElement);
document.title = tituloDe(entorno);

const raiz = document.getElementById("raiz");
if (raiz === null) {
  throw new Error("Falta el elemento #raiz en index.html.");
}

try {
  const configuracion = leerConfiguracion({
    VITE_API_URL: import.meta.env.VITE_API_URL,
    VITE_COGNITO_USER_POOL_ID: import.meta.env.VITE_COGNITO_USER_POOL_ID,
    VITE_COGNITO_CLIENTE_ID: import.meta.env.VITE_COGNITO_CLIENTE_ID,
  });
  configurarAmplify(configuracion);
  const cliente = crearClienteApi({
    baseUrl: configuracion.apiUrl,
    obtenerToken: () => servicioAmplify.accessToken(),
  });
  createRoot(raiz).render(
    <StrictMode>
      <App servicio={servicioAmplify} cliente={cliente} entorno={entorno} />
    </StrictMode>,
  );
} catch (error) {
  // Una web mal construida (sin sus variables) lo dice, en lugar de fallar en silencio.
  if (!(error instanceof ConfiguracionInvalida)) {
    throw error;
  }
  raiz.textContent = `La web no está bien configurada: ${error.message}`;
}
