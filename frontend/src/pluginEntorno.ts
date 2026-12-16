// Plugin de Vite finanzas-entorno (ADR 0033, enmienda; plan 03, sección 5.2): con
// VITE_ENTORNO=staging marca solo index.html. El valor se lee de la configuración resuelta (que
// incluye las VITE_* del proceso), nunca del entorno del bundle, para que no acabe en el JavaScript.

import type { Plugin } from "vite";

import { type Entorno, entornoDesdeVariable, marcarEntornoEnHtml } from "./entorno";

export function pluginEntorno(): Plugin {
  let entorno: Entorno = "produccion";
  return {
    name: "finanzas-entorno",
    configResolved(configuracion) {
      const valor: unknown = configuracion.env.VITE_ENTORNO;
      entorno = entornoDesdeVariable(typeof valor === "string" ? valor : undefined);
    },
    transformIndexHtml(html) {
      return marcarEntornoEnHtml(html, entorno);
    },
  };
}
