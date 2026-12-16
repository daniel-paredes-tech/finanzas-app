/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { pluginEntorno } from "./src/pluginEntorno";

export default defineConfig({
  // finanzas-entorno (ADR 0033, enmienda; plan 03, sección 5): con VITE_ENTORNO=staging marca
  // solo index.html con data-entorno="staging". El JS y el CSS salen idénticos en los dos entornos.
  plugins: [react(), pluginEntorno()],
  server: {
    // CORS de la API solo admite este origen en desarrollo (ADR 0008): ni otro puerto ni el
    // siguiente libre si este está ocupado.
    port: 5173,
    strictPort: true,
  },
  build: {
    target: "es2023",
    // Sin polyfill de modulepreload: los navegadores de destino lo traen, y así no hay ningún
    // script que no salga de nuestros archivos (CSP del paso 7).
    modulePreload: { polyfill: false },
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/pruebas/preparacion.ts"],
    restoreMocks: true,
    // Vitest no procesa los CSS por defecto y los cambia por "" (también con ?raw). Los tests de
    // contraste y de estructura (ADR 0034) leen estilos.css con ?raw. Solo main.tsx lo importa, y
    // ningún test importa main.tsx: el resto de tests no cambia.
    css: { include: [/estilos\.css/] },
  },
});
