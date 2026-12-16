// La aplicación completa con un servicio de autenticación falso y una API falsa en memoria.
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { crearClienteApi } from "./api/cliente";
import { App } from "./App";
import type { Entorno } from "./entorno";
import { ApiFalsa } from "./pruebas/apiFalsa";
import { crearFetchFalso, respuestaJson } from "./pruebas/fetchFalso";
import { crearServicioAuthFalso } from "./pruebas/servicioAuthFalso";

const HOY = () => new Date(2026, 11, 7, 10, 0);

function preparar(fetch: typeof globalThis.fetch) {
  const servicio = crearServicioAuthFalso();
  const cliente = crearClienteApi({
    baseUrl: "https://api.ejemplo",
    obtenerToken: () => servicio.accessToken(),
    fetch,
  });
  return { servicio, cliente };
}

describe("App", () => {
  it("sin sesión, pide entrar; al entrar, carga plantillas y mes con el token", async () => {
    const api = new ApiFalsa();
    const { servicio, cliente } = preparar(api.fetch);
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();

    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    await userEvent.type(screen.getByLabelText("Email"), "yo@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña", { selector: "input" }), "Clave123");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("heading", { name: "Registrar con un toque" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Nuevo movimiento" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Movimientos de diciembre de 2026" })).toBeInTheDocument();
    // Plantillas y mes para el registro (último método usado), y el mes para la lista.
    expect(api.peticiones.map((p) => `${p.metodo} ${p.ruta}`).sort()).toEqual([
      "GET /v1/plantillas",
      "GET /v1/transacciones?mes=2026-12",
      "GET /v1/transacciones?mes=2026-12",
    ]);
    expect(api.peticiones.every((p) => p.cabeceras.get("authorization") === "Bearer token-de-prueba")).toBe(true);
  });

  it("con la sesión caducada, lo dice", async () => {
    const noAutorizado = () => respuestaJson(401, { message: "Unauthorized" });
    const falso = crearFetchFalso(noAutorizado(), noAutorizado(), noAutorizado());
    const { servicio, cliente } = preparar(falso.fetch);
    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);

    const alertas = await screen.findAllByRole("alert");
    expect(alertas.every((a) => a.textContent.includes("Tu sesión ha caducado"))).toBe(true);
  });

  it("Mi cuenta enseña el email de la sesión", async () => {
    const { servicio, cliente } = preparar(new ApiFalsa().fetch);
    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);

    await irPorMas("Mi cuenta");
    expect(screen.getByRole("heading", { name: "Mi cuenta" })).toBeInTheDocument();
    expect(screen.getByText("yo@example.com")).toBeInTheDocument();
  });
});

// --- Navegación (mejora 03, test C) --------------------------------------------------------------
// jsdom no vuelve inerte el fondo al abrir un <dialog> modal: eso solo se ve en el navegador. El
// foco sí se simula: `pruebas/preparacion.ts` hace que showModal() lo lleve al `[autofocus]` o al
// primer enfocable, como el navegador. Estos tests comprueban lo que es del componente: el marcado,
// los estados, que la hoja se abra con showModal() (no con el atributo `open`) y adónde lleva el
// foco la app.

const VISTAS_EN_BARRA = ["Inicio", "Resumen", "Tickets", "Más"];
const VISTAS_EN_HOJA = ["Presupuestos", "Plantillas", "Recurrentes", "Importar", "Mi cuenta", "Salir"];

async function entrar() {
  const { servicio, cliente } = preparar(new ApiFalsa().fetch);
  servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
  render(<App servicio={servicio} cliente={cliente} hoy={HOY} />);
  await screen.findByRole("heading", { name: "Nuevo movimiento" });
  return { servicio };
}

const barra = () => screen.getByRole("navigation", { name: "Principal" });
const botonesDeBarra = () => within(barra()).getAllByRole("button");
/** El botón "Más", con su nombre sea cual sea (puede ser "Más (ahora: X)"). */
const botonMas = () => within(barra()).getByRole("button", { name: /^Más( \(ahora: .+\))?$/ });
const hoja = () => screen.getByRole("dialog", { name: "Más secciones" });

/** Lo que hace Escape en el navegador: llama a close() del <dialog>, que quita `open` y lanza `close`. */
function pulsarEscape(dialogo: HTMLElement) {
  if (!(dialogo instanceof HTMLDialogElement)) throw new Error("La hoja «Más» debe ser un <dialog>.");
  act(() => {
    dialogo.close();
  });
}

async function abrirMas() {
  // Espera la barra: justo tras render() la app aún enseña "Cargando…" (la sesión es una promesa).
  await screen.findByRole("navigation", { name: "Principal" });
  await userEvent.click(botonMas());
  return hoja();
}

async function irPorMas(destino: string) {
  const dialogo = await abrirMas();
  await userEvent.click(within(dialogo).getByRole("button", { name: destino }));
}

describe("navegación: barra y cabecera (C1)", () => {
  it("la barra tiene 4 botones, en orden, e Inicio es la página actual", async () => {
    await entrar();

    expect(botonesDeBarra().map((b) => b.textContent.trim())).toEqual(VISTAS_EN_BARRA);
    const actuales = botonesDeBarra().filter((b) => b.getAttribute("aria-current") === "page");
    expect(actuales.map((b) => b.textContent.trim())).toEqual(["Inicio"]);
  });

  it("Resumen y Tickets mueven aria-current y cambian el contenido", async () => {
    await entrar();
    expect(botonesDeBarra()).toHaveLength(4);

    await userEvent.click(within(barra()).getByRole("button", { name: "Resumen" }));
    expect(screen.getByRole("button", { name: "Resumen" })).toHaveAttribute("aria-current", "page");
    expect(within(barra()).getByRole("button", { name: "Inicio" })).not.toHaveAttribute("aria-current");
    expect(await screen.findByRole("heading", { name: "Resumen de diciembre de 2026" })).toBeInTheDocument();

    await userEvent.click(within(barra()).getByRole("button", { name: "Tickets" }));
    expect(within(barra()).getByRole("button", { name: "Tickets" })).toHaveAttribute("aria-current", "page");
    expect(within(barra()).getByRole("button", { name: "Resumen" })).not.toHaveAttribute("aria-current");
  });

  it("la cabecera tiene un h1 «finanzas-app» que no cambia al cambiar de vista", async () => {
    await entrar();
    const cabecera = screen.getByRole("banner");
    expect(within(cabecera).getByRole("heading", { level: 1, name: "finanzas-app" })).toBeInTheDocument();

    await userEvent.click(within(barra()).getByRole("button", { name: "Tickets" }));
    await irPorMas("Plantillas");

    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(within(screen.getByRole("banner")).getByRole("heading", { level: 1, name: "finanzas-app" })).toBeInTheDocument();
  });
});

describe("navegación: la hoja «Más» (C2)", () => {
  it("«Más» avisa de que abre un diálogo, y la hoja está cerrada al entrar", async () => {
    await entrar();

    const mas = botonMas();
    expect(mas).toHaveAttribute("aria-haspopup", "dialog");
    expect(mas).toHaveAttribute("aria-expanded", "false");
    expect(mas).toHaveAttribute("aria-controls");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("al pulsarlo se abre con showModal(), con 6 botones en orden, y «Más» queda expandido", async () => {
    await entrar();
    const showModal = vi.spyOn(HTMLDialogElement.prototype, "showModal");

    const dialogo = await abrirMas();

    // Con showModal() el navegador hace inerte el fondo y mueve el foco; con el atributo `open`
    // o con show(), no. Es lo único que jsdom permite vigilar de eso.
    expect(showModal).toHaveBeenCalledTimes(1);
    expect(dialogo).toHaveAttribute("open");
    expect(botonMas()).toHaveAttribute("aria-expanded", "true");
    expect(botonMas().getAttribute("aria-controls")).toBe(dialogo.id);
    expect(within(dialogo).getAllByRole("button").map((b) => b.textContent.trim())).toEqual(VISTAS_EN_HOJA);
    expect(within(dialogo).getByText("Más secciones")).toBeInTheDocument();
    showModal.mockRestore();
  });

  it("sin vista de la hoja activa, ninguna baldosa lleva aria-current", async () => {
    await entrar();
    const dialogo = await abrirMas();

    expect(within(dialogo).getAllByRole("button").filter((b) => b.hasAttribute("aria-current"))).toEqual([]);
    expect(botonMas()).not.toHaveClass("activo");
  });

  // El foco al abrir la hoja. `preparacion.ts` imita al navegador: showModal() lleva el foco al
  // `[autofocus]` del diálogo o, si no hay, al primer enfocable. React no escribe el atributo
  // `autofocus` en un componente que ya estaba montado (solo enfoca al montar), así que la baldosa
  // actual no lo recibe sola: la hoja tiene que enfocarla ella.
  it("en Inicio (sin vista de la hoja), el foco va a la primera baldosa", async () => {
    await entrar();

    const dialogo = await abrirMas();

    expect(within(dialogo).getByRole("button", { name: "Presupuestos" })).toHaveFocus();
  });

  it.each(["Plantillas", "Recurrentes", "Importar", "Mi cuenta"])(
    "estando en %s, al abrir la hoja el foco va a su baldosa (la de aria-current), no a la primera",
    async (vista) => {
      await entrar();
      await irPorMas(vista);

      const dialogo = await abrirMas();

      const actual = within(dialogo).getByRole("button", { name: vista });
      expect(actual).toHaveAttribute("aria-current", "page");
      expect(actual).toHaveFocus();
      expect(within(dialogo).getByRole("button", { name: "Presupuestos" })).not.toHaveFocus();
    },
  );

  it("el foco sigue a la vista: de Plantillas a Recurrentes, la segunda vez que se abre va a Recurrentes", async () => {
    await entrar();
    await irPorMas("Plantillas");
    await irPorMas("Recurrentes");

    const dialogo = await abrirMas();

    expect(within(dialogo).getByRole("button", { name: "Recurrentes" })).toHaveFocus();
    expect(within(dialogo).getByRole("button", { name: "Plantillas" })).not.toHaveFocus();
  });

  it("tras volver a Inicio con la barra, la hoja vuelve a enfocar la primera baldosa", async () => {
    await entrar();
    await irPorMas("Plantillas");
    await userEvent.click(within(barra()).getByRole("button", { name: "Inicio" }));

    const dialogo = await abrirMas();

    expect(within(dialogo).getByRole("button", { name: "Presupuestos" })).toHaveFocus();
  });
});

describe("navegación: elegir un destino de la hoja (C3)", () => {
  it("Plantillas: cierra la hoja, enseña la vista, lleva el foco a <main> y marca «Más»", async () => {
    await entrar();

    await irPorMas("Plantillas");

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Plantillas" })).toBeInTheDocument();
    const principal = screen.getByRole("main", { name: "Plantillas" });
    await waitFor(() => {
      expect(principal).toHaveFocus();
    });
    expect(botonesDeBarra().filter((b) => b.hasAttribute("aria-current"))).toEqual([]);
    const mas = within(barra()).getByRole("button", { name: "Más (ahora: Plantillas)" });
    expect(mas).toHaveClass("activo");
    expect(mas).not.toHaveAttribute("aria-current");
    expect(mas).toHaveAttribute("aria-expanded", "false");
  });

  it("al reabrir la hoja, Plantillas es la página actual", async () => {
    await entrar();
    await irPorMas("Plantillas");

    const dialogo = await abrirMas();

    const baldosas = within(dialogo).getAllByRole("button");
    expect(baldosas.filter((b) => b.getAttribute("aria-current") === "page").map((b) => b.textContent.trim())).toEqual([
      "Plantillas",
    ]);
  });

  it("el nombre del foco sigue a la vista: de Plantillas a Recurrentes", async () => {
    await entrar();
    await irPorMas("Plantillas");
    await irPorMas("Recurrentes");

    const principal = screen.getByRole("main", { name: "Recurrentes" });
    await waitFor(() => {
      expect(principal).toHaveFocus();
    });
    expect(within(barra()).getByRole("button", { name: "Más (ahora: Recurrentes)" })).toHaveClass("activo");
  });

  it("cambiar de vista con la barra también lleva el foco a <main>", async () => {
    await entrar();

    await userEvent.click(within(barra()).getByRole("button", { name: "Resumen" }));

    const principal = screen.getByRole("main", { name: "Resumen" });
    await waitFor(() => {
      expect(principal).toHaveFocus();
    });
  });
});

describe("navegación: cerrar la hoja sin elegir (C4 y C5)", () => {
  it("el evento close (lo que lanza Escape) la cierra: aria-expanded vuelve a false y la vista no cambia", async () => {
    await entrar();
    const dialogo = await abrirMas();

    pulsarEscape(dialogo);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(botonMas()).toHaveAttribute("aria-expanded", "false");
    expect(botonMas()).not.toHaveClass("activo");
    expect(within(barra()).getByRole("button", { name: "Inicio" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("heading", { name: "Nuevo movimiento" })).toBeInTheDocument();
  });

  it("se puede reabrir tras cerrarla con close (aria-expanded no se queda atascado)", async () => {
    await entrar();
    const dialogo = await abrirMas();
    pulsarEscape(dialogo);

    await abrirMas();

    expect(botonMas()).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("dialog", { name: "Más secciones" })).toBeInTheDocument();
  });

  it("un clic en el propio <dialog> (el fondo) la cierra sin cambiar de vista", async () => {
    await entrar();
    const dialogo = await abrirMas();

    await userEvent.click(dialogo);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(botonMas()).toHaveAttribute("aria-expanded", "false");
    expect(within(barra()).getByRole("button", { name: "Inicio" })).toHaveAttribute("aria-current", "page");
  });

  it("un clic dentro de la hoja que no es un destino (el título) no la cierra", async () => {
    await entrar();
    const dialogo = await abrirMas();

    await userEvent.click(within(dialogo).getByText("Más secciones"));

    expect(screen.getByRole("dialog", { name: "Más secciones" })).toBeInTheDocument();
    expect(botonMas()).toHaveAttribute("aria-expanded", "true");
  });
});

describe("navegación: Salir desde la hoja (C6)", () => {
  it("cierra la sesión y vuelve a Entrar", async () => {
    const { servicio } = await entrar();

    await irPorMas("Salir");

    expect(servicio.cerrarSesion).toHaveBeenCalledOnce();
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();
  });

  it("tras salir y volver a entrar, se empieza en Inicio con la hoja cerrada", async () => {
    const { servicio } = await entrar();
    await irPorMas("Mi cuenta");
    await irPorMas("Salir");
    await screen.findByRole("heading", { name: "Entrar" });

    servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
    await userEvent.type(screen.getByLabelText("Email"), "yo@example.com");
    await userEvent.type(screen.getByLabelText("Contraseña", { selector: "input" }), "Clave123");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("heading", { name: "Nuevo movimiento" })).toBeInTheDocument();
    expect(within(barra()).getByRole("button", { name: "Inicio" })).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(botonMas()).not.toHaveClass("activo");
  });
});

describe("navegación: las 8 vistas se alcanzan (C7)", () => {
  const VISTAS: readonly { nombre: string; titulo: string; por: "barra" | "hoja" }[] = [
    { nombre: "Inicio", titulo: "Nuevo movimiento", por: "barra" },
    { nombre: "Resumen", titulo: "Resumen de diciembre de 2026", por: "barra" },
    { nombre: "Tickets", titulo: "Tickets", por: "barra" },
    { nombre: "Presupuestos", titulo: "Presupuestos", por: "hoja" },
    { nombre: "Plantillas", titulo: "Plantillas", por: "hoja" },
    { nombre: "Recurrentes", titulo: "Recurrentes", por: "hoja" },
    { nombre: "Importar", titulo: "Importar un extracto", por: "hoja" },
    { nombre: "Mi cuenta", titulo: "Mi cuenta", por: "hoja" },
  ];

  it.each(VISTAS)("$nombre ($por) enseña «$titulo» y se anuncia como principal", async ({ nombre, titulo, por }) => {
    await entrar();
    if (nombre === "Inicio") await userEvent.click(within(barra()).getByRole("button", { name: "Tickets" }));

    if (por === "barra") await userEvent.click(within(barra()).getByRole("button", { name: nombre }));
    else await irPorMas(nombre);

    expect(await screen.findByRole("heading", { name: titulo })).toBeInTheDocument();
    expect(screen.getByRole("main", { name: nombre })).toBeInTheDocument();
    // Solo una vista a la vez: el título de Inicio no se queda al ir a otra.
    if (nombre !== "Inicio") expect(screen.queryByRole("heading", { name: "Nuevo movimiento" })).not.toBeInTheDocument();
  });
});

// --- Distintivo de staging (mejora 03, test E2) --------------------------------------------------
// `<App entorno="staging">` pinta en la cabecera "Staging · datos reales" con role="note". Sin la
// prop (producción) no existe.

const DISTINTIVO = "Staging · datos reales";

// Con `exactOptionalPropertyTypes`, `entorno={undefined}` no es lo mismo que no pasar la prop: sin
// ella, la App usa su valor por defecto (producción).
async function entrarEn(entorno?: Entorno) {
  const { servicio, cliente } = preparar(new ApiFalsa().fetch);
  servicio.usuarioActual.mockResolvedValue({ email: "yo@example.com" });
  render(
    entorno === undefined ? (
      <App servicio={servicio} cliente={cliente} hoy={HOY} />
    ) : (
      <App servicio={servicio} cliente={cliente} hoy={HOY} entorno={entorno} />
    ),
  );
  await screen.findByRole("heading", { name: "Nuevo movimiento" });
}

describe("distintivo de staging (E2)", () => {
  it("con entorno=\"staging\", la cabecera enseña «Staging · datos reales» como nota", async () => {
    await entrarEn("staging");

    const cabecera = screen.getByRole("banner");
    const nota = within(cabecera).getByRole("note");
    expect(nota).toHaveTextContent(DISTINTIVO);
    expect(nota.textContent.trim()).toBe(DISTINTIVO);
    expect(screen.getAllByRole("note")).toHaveLength(1);
  });

  it("el distintivo no sustituye al título: sigue habiendo un solo h1 «finanzas-app»", async () => {
    await entrarEn("staging");

    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    const cabecera = screen.getByRole("banner");
    expect(within(cabecera).getByRole("heading", { level: 1, name: "finanzas-app" })).toBeInTheDocument();
  });

  it("sigue en la cabecera al cambiar de vista", async () => {
    await entrarEn("staging");

    await userEvent.click(within(barra()).getByRole("button", { name: "Resumen" }));
    await irPorMas("Plantillas");

    expect(within(screen.getByRole("banner")).getByRole("note")).toHaveTextContent(DISTINTIVO);
  });

  it("sin la prop (producción) no existe en el DOM", async () => {
    await entrarEn();

    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.queryByText(/staging/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/datos reales/i)).not.toBeInTheDocument();
  });

  it("con entorno=\"produccion\" tampoco existe", async () => {
    await entrarEn("produccion");

    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.queryByText(/staging/i)).not.toBeInTheDocument();
  });
});

describe("navegación: volver a Inicio (C8)", () => {
  it("desde una vista de la hoja, Inicio recupera aria-current y «Más» pierde activo y el sufijo", async () => {
    await entrar();
    await irPorMas("Presupuestos");
    expect(botonMas()).toHaveClass("activo");

    await userEvent.click(within(barra()).getByRole("button", { name: "Inicio" }));

    expect(within(barra()).getByRole("button", { name: "Inicio" })).toHaveAttribute("aria-current", "page");
    const mas = within(barra()).getByRole("button", { name: "Más" });
    expect(mas).not.toHaveClass("activo");
    expect(await screen.findByRole("heading", { name: "Nuevo movimiento" })).toBeInTheDocument();
    expect(screen.getByRole("main", { name: "Inicio" })).toBeInTheDocument();
  });

  it("desde una vista de la barra, «Más» no se activa", async () => {
    await entrar();
    await userEvent.click(within(barra()).getByRole("button", { name: "Tickets" }));

    expect(within(barra()).getByRole("button", { name: "Más" })).not.toHaveClass("activo");
  });
});
