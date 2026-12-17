// Mejora 03, tanda 2 (sección 4.7, punto 1): cada una de las 6 vistas sin maquetar lleva la clase
// `tarjeta` en su `<section>` o `<form>` de siempre. No se añaden `<div>` envoltorios.
//
// Es un test de marcado, no de aspecto (jsdom no pinta CSS): comprueba que la clase está puesta.
// Que `.tarjeta` exista y use los tokens lo comprueba `estilos.test.ts`. Un solo test parametrizado
// y con la API falsa: sin depender de textos ni de la estructura interior de cada pantalla.
import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "./api/cliente";
import { PantallaCuenta } from "./autenticacion/PantallaCuenta";
import { PantallaImportar } from "./importacion/PantallaImportar";
import { PantallaPlantillas } from "./plantillas/PantallaPlantillas";
import { PantallaPresupuestos } from "./presupuestos/PantallaPresupuestos";
import { ApiFalsa } from "./pruebas/apiFalsa";
import { crearServicioAuthFalso } from "./pruebas/servicioAuthFalso";
import { PantallaRecurrentes } from "./recurrentes/PantallaRecurrentes";
import { PantallaTickets } from "./tickets/PantallaTickets";

const MES = "2026-12";

function cliente() {
  const api = new ApiFalsa();
  return crearClienteApi({ baseUrl: "https://api.ejemplo", obtenerToken: () => Promise.resolve("t"), fetch: api.fetch });
}

interface Vista {
  nombre: string;
  pantalla: () => ReactElement;
  /** Algo que solo aparece cuando la carga ha terminado (para no dejar estados sin esperar). */
  cargada: () => Promise<unknown>;
}

const VISTAS: Vista[] = [
  {
    nombre: "Presupuestos",
    pantalla: () => <PantallaPresupuestos cliente={cliente()} mes={MES} />,
    cargada: () => screen.findByText("Aún no tienes ninguno."),
  },
  {
    nombre: "Plantillas",
    pantalla: () => <PantallaPlantillas cliente={cliente()} />,
    cargada: () => screen.findByText("Aún no tienes ninguna."),
  },
  {
    nombre: "Recurrentes",
    pantalla: () => <PantallaRecurrentes cliente={cliente()} mes={MES} />,
    cargada: () => screen.findByText("Aún no tienes ninguno."),
  },
  {
    nombre: "Tickets",
    pantalla: () => <PantallaTickets cliente={cliente()} hoy="2026-12-10" />,
    cargada: () => screen.findByText("No hay tickets por revisar."),
  },
  {
    nombre: "Importar",
    pantalla: () => <PantallaImportar cliente={cliente()} />,
    cargada: () => screen.findByLabelText("Archivo CSV"),
  },
  {
    nombre: "Mi cuenta",
    pantalla: () => <PantallaCuenta servicio={crearServicioAuthFalso()} email="yo@example.com" />,
    cargada: () => screen.findByRole("button", { name: "Activar" }),
  },
];

describe("las 6 vistas sin maquetar llevan la clase tarjeta (sección 4.7, punto 1)", () => {
  it.each(VISTAS)("$nombre: su bloque principal es una section o form con la clase tarjeta", async (vista) => {
    const { container } = render(vista.pantalla());
    await vista.cargada();

    const titulo = screen.getAllByRole("heading", { level: 2 })[0];
    expect(titulo).toBeDefined();
    const bloque = titulo?.closest("section, form");
    expect(bloque).not.toBeNull();
    expect(bloque).toHaveClass("tarjeta");

    // Sin envoltorios nuevos: ningún <div class="tarjeta">.
    expect(container.querySelectorAll("div.tarjeta")).toHaveLength(0);
  });
});
