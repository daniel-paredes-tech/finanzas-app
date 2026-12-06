/// <reference types="vite/client" />

// Las variables de entorno de la web (src/configuracion.ts). Opcionales: las valida
// leerConfiguracion al arrancar, con un mensaje claro si falta alguna.
interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  readonly VITE_COGNITO_USER_POOL_ID?: string;
  readonly VITE_COGNITO_CLIENTE_ID?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
