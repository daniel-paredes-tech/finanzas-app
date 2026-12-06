/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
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
  },
});
