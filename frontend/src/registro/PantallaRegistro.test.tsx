// La pantalla principal contra una API falsa en memoria (con idempotencia como la real).
// Lo más importante: un doble toque rápido registra **un** movimiento (criterio de "terminado"
// de la etapa 4), y un reintento tras un fallo de red no duplica.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { Plantilla } from "../api/plantillas";
import type { Ticket } from "../api/tickets";
import type { Transaccion, TransaccionNueva } from "../api/transacciones";
import { ApiFalsa, problemaFalso } from "../pruebas/apiFalsa";
import { FormularioRapido } from "./FormularioRapido";
import { PantallaRegistro } from "./PantallaRegistro";

const HOY = new Date(2026, 11, 7, 10, 0);
const AHORA = "2026-12-07T09:00:00Z";

function plantilla(cambios: Partial<Plantilla>): Plantilla {
  return {
    id: "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d",
    nombre: "Café",
    tipo: "GASTO",
    importeCentimos: 150,
    categoria: "RESTAURANTES",
    metodoPago: "TARJETA",
    naturalezaGasto: "VARIABLE",
    etiquetas: ["desayuno"],
    orden: 0,
    version: 1,
    creadoEn: AHORA,
    actualizadoEn: AHORA,
    ...cambios,
  };
}

const CAFE = plantilla({});
const SUPER = plantilla({
  id: "1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5e",
  nombre: "Súper",
  importeCentimos: null,
  metodoPago: null,
  categoria: "ALIMENTACION",
  etiquetas: [],
  orden: 1,
});

function transaccionDelMes(metodo: Transaccion["metodoPago"]): Transaccion {
  return {
    id: "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
    fecha: "2026-12-05",
    tipo: "GASTO",
    importeCentimos: 900,
    categoria: "OCIO",
    metodoPago: metodo,
    naturalezaGasto: "VARIABLE",
    etiquetas: [],
    nota: null,
    origen: "MANUAL",
    origenId: null,
    version: 1,
    creadoEn: AHORA,
    actualizadoEn: AHORA,
  };
}

function preparar(
  plantillas: Plantilla[] = [CAFE, SUPER],
  transacciones: Transaccion[] = [],
  lista?: (version: number) => React.ReactNode,
) {
  const api = new ApiFalsa();
  api.plantillas = [...plantillas];
  api.transacciones = [...transacciones];
  const cliente = crearClienteApi({
    baseUrl: "https://api.ejemplo",
    obtenerToken: () => Promise.resolve("token"),
    fetch: api.fetch,
  });
  render(<PantallaRegistro cliente={cliente} hoy={HOY} {...(lista && { lista })} />);
  return api;
}

const POST_TX = /^\/v1\/transacciones$/;

function cuerpos(api: ApiFalsa): TransaccionNueva[] {
  return api.peticionesA("POST", POST_TX).map((p) => p.cuerpo as TransaccionNueva);
}

async function botonDe(nombre: RegExp) {
  return screen.findByRole("button", { name: nombre });
}

function avisos() {
  return within(screen.getByRole("region", { name: "Avisos" }));
}

// Los chips son radios dentro de un grupo con su leyenda (plan 4.4, sección 8.1).
function grupo(nombre: string) {
  return screen.getByRole("group", { name: nombre });
}

function chip(nombreDelGrupo: string, nombre: string) {
  return within(grupo(nombreDelGrupo)).getByRole("radio", { name: nombre });
}

/** Los textos de los radios de un grupo, en el orden en que salen. */
function nombresDeRadios(nombreDelGrupo: string): string[] {
  return within(grupo(nombreDelGrupo))
    .getAllByRole("radio")
    .map((radio) => (radio as HTMLInputElement).labels?.[0]?.textContent.trim() ?? "");
}

const CATEGORIAS_FUERA_DE_LOS_CHIPS = [
  "Vivienda",
  "Suministros",
  "Salud",
  "Ropa",
  "Suscripciones",
  "Educación",
  "Regalos",
  "Otros gastos",
];

/** `n` movimientos del mes de la misma categoría (ids distintos), para que la API falsa los liste. */
function movimientos(n: number, categoria: Transaccion["categoria"], tipo: Transaccion["tipo"] = "GASTO"): Transaccion[] {
  return Array.from({ length: n }, (_, i) => ({
    ...transaccionDelMes("TARJETA"),
    id: `${categoria}-${String(i)}`,
    tipo,
    categoria,
    naturalezaGasto: tipo === "GASTO" ? ("VARIABLE" as const) : null,
  }));
}

// 5 de SALUD, 3 de VIVIENDA, 2 de OCIO y 1 de ROPA: los chips salen OCIO, VIVIENDA, SALUD, ROPA (orden del catálogo).
const MES_CON_HABITOS = [
  ...movimientos(5, "SALUD"),
  ...movimientos(3, "VIVIENDA"),
  ...movimientos(2, "OCIO"),
  ...movimientos(1, "ROPA"),
];

function clienteDe(api: ApiFalsa) {
  return crearClienteApi({
    baseUrl: "https://api.ejemplo",
    obtenerToken: () => Promise.resolve("token"),
    fetch: api.fetch,
  });
}

function ticketConDatos(datos: NonNullable<Ticket["datosExtraidos"]>): Ticket {
  return {
    id: "5c4b3a29-1807-4f6e-9d5c-4b3a29180716",
    estado: "PENDIENTE",
    creadoEn: AHORA,
    version: 1,
    datosExtraidos: datos,
  };
}

describe("registrar con un toque", () => {
  it("registra con los datos de la plantilla, hoy y origen PLANTILLA", async () => {
    const api = preparar();

    await userEvent.click(await botonDe(/Café/));

    expect(await avisos().findByText("Registrado: Café 1,50 €")).toBeInTheDocument();
    expect(cuerpos(api)).toEqual([
      expect.objectContaining({
        fecha: "2026-12-07",
        importeCentimos: 150,
        metodoPago: "TARJETA",
        categoria: "RESTAURANTES",
        origen: "PLANTILLA",
        origenId: CAFE.id,
      }),
    ]);
  });

  it("un doble toque rápido registra un solo movimiento", async () => {
    const api = preparar();
    const boton = await botonDe(/Café/);
    api.pausar(); // la primera petición se queda "en vuelo"

    // Dos clics seguidos, antes de que React vuelva a pintar el botón desactivado.
    fireEvent.click(boton);
    fireEvent.click(boton);
    api.soltar();

    expect(await avisos().findByText("Registrado: Café 1,50 €")).toBeInTheDocument();
    expect(api.peticionesA("POST", POST_TX)).toHaveLength(1);
    expect(api.transacciones).toHaveLength(1);
  });

  it("mientras registra, el botón está desactivado", async () => {
    const api = preparar();
    const boton = await botonDe(/Café/);
    api.pausar(); // tras la carga: solo retiene el registro

    await userEvent.click(boton);

    expect(screen.getByRole("button", { name: /Registrando/ })).toBeDisabled();
    api.soltar();
    await avisos().findByText(/Registrado/);
    expect(await botonDe(/Café/)).toBeEnabled();
  });

  it("un segundo toque, después, es otro movimiento (otro id y otra clave)", async () => {
    const api = preparar();

    await userEvent.click(await botonDe(/Café/));
    await avisos().findByText(/Registrado/);
    await userEvent.click(await botonDe(/Café/));
    await waitFor(() => {
      expect(api.transacciones).toHaveLength(2);
    });

    const [primera, segunda] = api.peticionesA("POST", POST_TX);
    expect(primera?.cabeceras.get("idempotency-key")).not.toBe(segunda?.cabeceras.get("idempotency-key"));
    expect(cuerpos(api)[0]?.id).not.toBe(cuerpos(api)[1]?.id);
  });

  it("tras un fallo de red, el reintento usa la misma clave y no duplica", async () => {
    const api = preparar();
    api.preparar("POST", POST_TX, "fallo-de-red");

    await userEvent.click(await botonDe(/Café/));

    expect(await avisos().findByText(/Registrado/)).toBeInTheDocument();
    const [primera, segunda] = api.peticionesA("POST", POST_TX);
    expect(segunda?.cabeceras.get("idempotency-key")).toBe(primera?.cabeceras.get("idempotency-key"));
    expect(api.transacciones).toHaveLength(1);
  });

  it("Deshacer borra el movimiento con su versión", async () => {
    const api = preparar();
    await userEvent.click(await botonDe(/Café/));

    await userEvent.click(await avisos().findByRole("button", { name: "Deshacer" }));

    expect(await avisos().findByText("Deshecho: Café 1,50 €")).toBeInTheDocument();
    expect(api.peticionesA("DELETE", /transacciones/)[0]?.cabeceras.get("if-match")).toBe('"1"');
    expect(api.transacciones).toHaveLength(0);
  });

  it("el aviso sigue siendo la región «Avisos» (aria-live) y Deshacer es un enlace de bajo peso (.enlace)", async () => {
    preparar();

    await userEvent.click(await botonDe(/Café/));

    const region = screen.getByRole("region", { name: "Avisos" });
    expect(within(region).getByText("Registrado: Café 1,50 €")).toHaveAttribute("aria-live", "polite");
    expect(await within(region).findByRole("button", { name: "Deshacer" })).toHaveClass("enlace");
    // Cerrar no cambia: sigue siendo el botón secundario.
    expect(within(region).getByRole("button", { name: "Cerrar" })).toHaveClass("secundario");
  });

  it("un error se explica en el aviso", async () => {
    const api = preparar();
    api.preparar("POST", POST_TX, () => problemaFalso(500, "error-interno"));

    await userEvent.click(await botonDe(/Café/));

    expect(await avisos().findByText(/no ha podido completarlo/)).toBeInTheDocument();
  });

  it("sin plantillas, explica dónde crearlas", async () => {
    preparar([]);

    expect(await screen.findByText(/Aún no tienes plantillas/)).toBeInTheDocument();
  });
});

describe("plantilla sin importe", () => {
  it("abre el formulario relleno, con el importe enfocado, y registra con origen PLANTILLA", async () => {
    const api = preparar();

    await userEvent.click(await botonDe(/Súper/));

    expect(screen.getByRole("heading", { name: "Registrar: Súper" })).toBeInTheDocument();
    const importe = screen.getByLabelText("Importe (€)");
    expect(importe).toHaveFocus();
    expect(chip("Categoría", "Alimentación")).toBeChecked();
    expect(api.peticionesA("POST", POST_TX)).toHaveLength(0);

    await userEvent.type(importe, "23,40");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(await avisos().findByText("Registrado: Súper 23,40 €")).toBeInTheDocument();
    expect(cuerpos(api)[0]).toMatchObject({ importeCentimos: 2340, origen: "PLANTILLA", origenId: SUPER.id });
    expect(screen.getByRole("heading", { name: "Nuevo movimiento" })).toBeInTheDocument();
  });
});

describe("formulario rápido", () => {
  it("con solo el importe: hoy, variable y el último método usado del mes", async () => {
    const api = preparar([], [transaccionDelMes("BIZUM")]);

    await userEvent.type(await screen.findByLabelText("Importe (€)"), "12,5");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(await avisos().findByText("Registrado: Alimentación 12,50 €")).toBeInTheDocument();
    expect(cuerpos(api)[0]).toEqual(
      expect.objectContaining({
        importeCentimos: 1250,
        fecha: "2026-12-07",
        metodoPago: "BIZUM",
        naturalezaGasto: "VARIABLE",
        etiquetas: [],
        nota: null,
      }),
    );
    expect(cuerpos(api)[0]).not.toHaveProperty("origen");
    expect(screen.getByLabelText("Importe (€)")).toHaveValue(""); // listo para el siguiente
  });

  it("un importe mal escrito se explica junto al campo y no envía nada", async () => {
    const api = preparar([]);

    const importe = await screen.findByLabelText("Importe (€)");
    await userEvent.type(importe, "12,345");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(importe).toHaveAttribute("aria-invalid", "true");
    expect(importe).toHaveAccessibleDescription("Escribe un importe como 12 o 12,50.");
    expect(api.peticionesA("POST", POST_TX)).toHaveLength(0);
  });

  it("un ingreso: sin naturaleza, sus categorías y 'Cómo lo recibes' por transferencia", async () => {
    const api = preparar([], [transaccionDelMes("BIZUM")]);

    await screen.findByRole("group", { name: "Método de pago" });
    expect(chip("Método de pago", "Bizum")).toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));
    expect(screen.queryByRole("radio", { name: "Variable" })).not.toBeInTheDocument();
    expect(chip("Categoría", "Nómina")).toBeChecked();
    expect(chip("Cómo lo recibes", "Transferencia")).toBeChecked();
    await userEvent.type(screen.getByLabelText("Importe (€)"), "1800");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    await avisos().findByText(/Registrado/);
    expect(cuerpos(api)[0]).toMatchObject({
      tipo: "INGRESO",
      categoria: "NOMINA",
      naturalezaGasto: null,
      metodoPago: "TRANSFERENCIA",
    });
  });

  it("un método elegido a mano se respeta al cambiar entre gasto e ingreso", async () => {
    preparar([]);

    await screen.findByRole("group", { name: "Método de pago" });
    await userEvent.click(chip("Método de pago", "Efectivo"));
    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));
    expect(chip("Cómo lo recibes", "Efectivo")).toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: "Gasto" }));
    expect(chip("Método de pago", "Efectivo")).toBeChecked();
  });

  it("tras un 400, corregir y reenviar usa la misma clave y el mismo id (la API no guardó el error)", async () => {
    const api = preparar([]);
    api.preparar("POST", POST_TX, () =>
      problemaFalso(400, "validacion", [{ campo: "nota", mensaje: "Como máximo 500 caracteres." }]),
    );

    await userEvent.type(await screen.findByLabelText("Importe (€)"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));
    await screen.findByRole("alert");
    await userEvent.type(screen.getByLabelText("Nota (opcional)"), "corta");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(await avisos().findByText(/Registrado/)).toBeInTheDocument();
    const [primera, segunda] = api.peticionesA("POST", POST_TX);
    expect(segunda?.cabeceras.get("idempotency-key")).toBe(primera?.cabeceras.get("idempotency-key"));
    expect(cuerpos(api)[1]?.id).toBe(cuerpos(api)[0]?.id);
    expect(api.transacciones).toHaveLength(1);
  });

  it("tras un error, pide recargar la lista (quizá sí se guardó)", async () => {
    // La lista real recarga cuando cambia la versión que recibe; esta de prueba solo la muestra.
    const api = preparar([CAFE], [], (version) => <p>versión de la lista: {version}</p>);
    api.preparar("POST", POST_TX, () => problemaFalso(500, "error-interno"));
    expect(screen.getByText("versión de la lista: 0")).toBeInTheDocument();

    await userEvent.click(await botonDe(/Café/));

    expect(await avisos().findByText(/no ha podido completarlo/)).toBeInTheDocument();
    expect(screen.getByText("versión de la lista: 1")).toBeInTheDocument();
  });

  it("un 409 conflicto (se guardó el intento anterior) se trata como hecho: sin los datos", async () => {
    const api = preparar([]);
    api.preparar("POST", POST_TX, () => problemaFalso(409, "conflicto"));

    await userEvent.type(await screen.findByLabelText("Importe (€)"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Ya estaba registrado");
    expect(screen.getByLabelText("Importe (€)")).toHaveValue(""); // otro toque no lo repite
  });

  it("los errores de validación de la API van a su campo", async () => {
    const api = preparar([]);
    api.preparar("POST", POST_TX, () =>
      problemaFalso(400, "validacion", [{ campo: "etiquetas[0]", mensaje: "Usa de 1 a 30 letras." }]),
    );

    await userEvent.type(await screen.findByLabelText("Importe (€)"), "5");
    await userEvent.type(screen.getByLabelText("Etiquetas (separadas por comas)"), "mal_formada");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    const etiquetas = screen.getByLabelText("Etiquetas (separadas por comas)");
    await waitFor(() => {
      expect(etiquetas).toHaveAccessibleDescription("Usa de 1 a 30 letras.");
    });
    expect(screen.getByRole("alert")).toHaveTextContent("Revisa los campos marcados.");
    expect(screen.getByLabelText("Importe (€)")).toHaveValue("5"); // no se pierde lo escrito
  });
});

// --- Mejora 03, tanda 4: chips, "Otras…", método y <details> (plan 4.4 y 8.2 D2) ---------------

describe("llamadas de la carga (v1 y v2 hacen las mismas)", () => {
  const LECTURAS = ["GET /v1/plantillas", "GET /v1/transacciones?mes=2026-12"];

  it("al cargar Inicio solo se leen las plantillas y la lista del mes, una vez cada una", async () => {
    const api = preparar([CAFE], [transaccionDelMes("BIZUM")]);

    await screen.findByLabelText("Importe (€)");

    expect(api.peticiones.map((p) => `${p.metodo} ${p.ruta}`).sort()).toEqual(LECTURAS);
  });

  it("con chips: las mismas lecturas, y ninguna más al tocar chips, 'Otras…' o el tipo", async () => {
    const api = preparar([CAFE], MES_CON_HABITOS);

    await screen.findByRole("group", { name: "Categoría" });
    await userEvent.click(chip("Categoría", "Otras…"));
    await userEvent.click(chip("Categoría", "Ocio"));
    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));
    await userEvent.click(screen.getByRole("radio", { name: "Gasto" }));

    expect(api.peticiones.map((p) => `${p.metodo} ${p.ruta}`).sort()).toEqual(LECTURAS);
  });
});

describe("chips de categoría", () => {
  it("un gasto con la lista del mes vacía: 4 chips más 'Otras…', con Alimentación marcada", async () => {
    preparar([]);

    await screen.findByRole("group", { name: "Categoría" });

    expect(nombresDeRadios("Categoría")).toEqual(["Alimentación", "Restaurantes", "Transporte", "Ocio", "Otras…"]);
    expect(chip("Categoría", "Alimentación")).toBeChecked();
    expect(chip("Categoría", "Otras…")).not.toBeChecked();
  });

  it("la categoría ya no es un desplegable: sin 'Otras…' marcado no hay ningún <select> de categoría", async () => {
    preparar([]);

    await screen.findByRole("group", { name: "Categoría" });

    expect(screen.queryByRole("combobox", { name: "Categoría" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Otra categoría" })).not.toBeInTheDocument();
  });

  it("con la lista del mes de la API: los chips calculados, en el orden del catálogo", async () => {
    preparar([], MES_CON_HABITOS);

    await screen.findByRole("group", { name: "Categoría" });

    expect(nombresDeRadios("Categoría")).toEqual(["Ocio", "Vivienda", "Salud", "Ropa", "Otras…"]);
  });

  it("el primer chip viene marcado y es la categoría que se envía con solo el importe", async () => {
    const api = preparar([], MES_CON_HABITOS);

    await userEvent.type(await screen.findByLabelText("Importe (€)"), "7");
    expect(chip("Categoría", "Ocio")).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(await avisos().findByText("Registrado: Ocio 7,00 €")).toBeInTheDocument();
    expect(cuerpos(api)[0]).toMatchObject({ categoria: "OCIO" });
  });

  it("tocar otro chip cambia la categoría que se envía", async () => {
    const api = preparar([]);

    await screen.findByRole("group", { name: "Categoría" });
    await userEvent.click(chip("Categoría", "Transporte"));
    expect(chip("Categoría", "Transporte")).toBeChecked();
    expect(chip("Categoría", "Alimentación")).not.toBeChecked();
    await userEvent.type(screen.getByLabelText("Importe (€)"), "2,4");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    await avisos().findByText("Registrado: Transporte 2,40 €");
    expect(cuerpos(api)[0]).toMatchObject({ categoria: "TRANSPORTE", importeCentimos: 240 });
  });

  it("los chips se calculan con los movimientos del tipo: los ingresos del mes no los alteran", async () => {
    preparar([], [...movimientos(9, "NOMINA", "INGRESO"), ...movimientos(1, "SALUD")]);

    await screen.findByRole("group", { name: "Categoría" });

    expect(nombresDeRadios("Categoría")).toEqual(["Alimentación", "Restaurantes", "Transporte", "Salud", "Otras…"]);
  });
});

describe("'Otras…'", () => {
  it("al marcarla aparece 'Otra categoría' con las 8 categorías que no son chips", async () => {
    preparar([]);
    await screen.findByRole("group", { name: "Categoría" });

    await userEvent.click(chip("Categoría", "Otras…"));

    const otra = screen.getByRole("combobox", { name: "Otra categoría" });
    expect(within(otra).getAllByRole("option").map((o) => o.textContent)).toEqual(CATEGORIAS_FUERA_DE_LOS_CHIPS);
    expect(chip("Categoría", "Otras…")).toBeChecked();
    expect(chip("Categoría", "Alimentación")).not.toBeChecked();
  });

  it("las 8 restantes son las que no están en los chips calculados (no las 8 últimas del catálogo)", async () => {
    preparar([], MES_CON_HABITOS);
    await screen.findByRole("group", { name: "Categoría" });

    await userEvent.click(chip("Categoría", "Otras…"));

    const otra = screen.getByRole("combobox", { name: "Otra categoría" });
    expect(within(otra).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Alimentación",
      "Restaurantes",
      "Transporte",
      "Suministros",
      "Suscripciones",
      "Educación",
      "Regalos",
      "Otros gastos",
    ]);
  });

  it("elegir Salud en 'Otra categoría' y registrar envía SALUD", async () => {
    const api = preparar([]);
    await screen.findByRole("group", { name: "Categoría" });

    await userEvent.click(chip("Categoría", "Otras…"));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Otra categoría" }), "SALUD");
    expect(chip("Categoría", "Otras…")).toBeChecked();
    await userEvent.type(screen.getByLabelText("Importe (€)"), "30");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(await avisos().findByText("Registrado: Salud 30,00 €")).toBeInTheDocument();
    expect(cuerpos(api)[0]).toMatchObject({ categoria: "SALUD", importeCentimos: 3000 });
  });

  it("volver a un chip esconde el desplegable y envía la categoría del chip", async () => {
    const api = preparar([]);
    await screen.findByRole("group", { name: "Categoría" });
    await userEvent.click(chip("Categoría", "Otras…"));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Otra categoría" }), "SALUD");

    await userEvent.click(chip("Categoría", "Ocio"));

    expect(screen.queryByRole("combobox", { name: "Otra categoría" })).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Importe (€)"), "9");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));
    await avisos().findByText(/Registrado/);
    expect(cuerpos(api)[0]).toMatchObject({ categoria: "OCIO" });
  });

  it("al pasar a Ingreso desde 'Otras…' vuelve a Nómina y desaparece el desplegable", async () => {
    preparar([]);
    await screen.findByRole("group", { name: "Categoría" });
    await userEvent.click(chip("Categoría", "Otras…"));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Otra categoría" }), "SALUD");

    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));

    expect(chip("Categoría", "Nómina")).toBeChecked();
    expect(screen.queryByRole("combobox", { name: "Otra categoría" })).not.toBeInTheDocument();
  });
});

describe("ingreso", () => {
  it("5 chips (todas las categorías de ingreso), sin 'Otras…', con Nómina marcada", async () => {
    preparar([]);
    await screen.findByRole("group", { name: "Categoría" });

    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));

    expect(nombresDeRadios("Categoría")).toEqual([
      "Nómina",
      "Freelance",
      "Ventas",
      "Regalos recibidos",
      "Otros ingresos",
    ]);
    expect(chip("Categoría", "Nómina")).toBeChecked();
    expect(screen.queryByRole("radio", { name: "Otras…" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Otra categoría" })).not.toBeInTheDocument();
  });

  it("los chips de ingreso no dependen de los movimientos del mes", async () => {
    preparar([], [...movimientos(9, "SALUD"), ...movimientos(2, "VENTAS", "INGRESO")]);
    await screen.findByRole("group", { name: "Categoría" });

    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));

    expect(nombresDeRadios("Categoría")[0]).toBe("Nómina");
    expect(nombresDeRadios("Categoría")).toHaveLength(5);
  });

  it("elegir un chip de ingreso y registrar envía esa categoría con 'Cómo lo recibes'", async () => {
    const api = preparar([]);
    await screen.findByRole("group", { name: "Categoría" });
    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));

    await userEvent.click(chip("Categoría", "Freelance"));
    await userEvent.type(screen.getByLabelText("Importe (€)"), "450,10");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    await avisos().findByText("Registrado: Freelance 450,10 €");
    expect(cuerpos(api)[0]).toMatchObject({
      tipo: "INGRESO",
      categoria: "FREELANCE",
      importeCentimos: 45010,
      metodoPago: "TRANSFERENCIA",
      naturalezaGasto: null,
    });
  });
});

describe("plantilla sin importe y los chips", () => {
  it("una categoría fuera de los chips (Salud): 'Otras…' marcada y el desplegable en Salud", async () => {
    const api = preparar([plantilla({ ...SUPER, categoria: "SALUD" })]);

    await userEvent.click(await botonDe(/Súper/));

    expect(chip("Categoría", "Otras…")).toBeChecked();
    expect(screen.getByRole("combobox", { name: "Otra categoría" })).toHaveValue("SALUD");
    await userEvent.type(screen.getByLabelText("Importe (€)"), "11");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));
    await avisos().findByText(/Registrado/);
    expect(cuerpos(api)[0]).toMatchObject({ categoria: "SALUD", origen: "PLANTILLA", origenId: SUPER.id });
  });

  it("una categoría que sí es un chip calculado se marca como chip, sin 'Otras…'", async () => {
    preparar([plantilla({ ...SUPER, categoria: "SALUD" })], MES_CON_HABITOS);

    await userEvent.click(await botonDe(/Súper/));

    expect(chip("Categoría", "Salud")).toBeChecked();
    expect(chip("Categoría", "Otras…")).not.toBeChecked();
    expect(screen.queryByRole("combobox", { name: "Otra categoría" })).not.toBeInTheDocument();
  });

  it("una plantilla de ingreso abre el formulario en Ingreso, con sus 5 chips y Transferencia", async () => {
    preparar([plantilla({ ...SUPER, nombre: "Nómina", tipo: "INGRESO", categoria: "NOMINA", naturalezaGasto: null, metodoPago: null })]);

    await userEvent.click(await botonDe(/Nómina/));

    expect(screen.getByRole("radio", { name: "Ingreso" })).toBeChecked();
    expect(nombresDeRadios("Categoría")).toHaveLength(5);
    expect(chip("Categoría", "Nómina")).toBeChecked();
    expect(chip("Cómo lo recibes", "Transferencia")).toBeChecked();
  });

  it("Cancelar vuelve al formulario vacío, con los chips de siempre", async () => {
    preparar([plantilla({ ...SUPER, categoria: "SALUD" })]);
    await userEvent.click(await botonDe(/Súper/));

    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(screen.getByRole("heading", { name: "Nuevo movimiento" })).toBeInTheDocument();
    expect(chip("Categoría", "Alimentación")).toBeChecked();
    expect(screen.queryByRole("combobox", { name: "Otra categoría" })).not.toBeInTheDocument();
  });
});

describe("método de pago como chips", () => {
  it("4 chips en el orden del catálogo, con Tarjeta marcada si no hay movimientos", async () => {
    preparar([]);
    await screen.findByRole("group", { name: "Método de pago" });

    expect(nombresDeRadios("Método de pago")).toEqual(["Tarjeta", "Efectivo", "Bizum", "Transferencia"]);
    expect(chip("Método de pago", "Tarjeta")).toBeChecked();
  });

  it("viene marcado el último método usado del mes", async () => {
    preparar([], [transaccionDelMes("EFECTIVO")]);
    await screen.findByRole("group", { name: "Método de pago" });

    expect(chip("Método de pago", "Efectivo")).toBeChecked();
    expect(chip("Método de pago", "Tarjeta")).not.toBeChecked();
  });

  it("un ingreso no cuenta para el método por defecto del gasto", async () => {
    preparar([], [{ ...transaccionDelMes("BIZUM"), tipo: "INGRESO", categoria: "NOMINA", naturalezaGasto: null }]);
    await screen.findByRole("group", { name: "Método de pago" });

    expect(chip("Método de pago", "Tarjeta")).toBeChecked();
  });

  it("elegir un chip de método lo envía", async () => {
    const api = preparar([]);
    await screen.findByRole("group", { name: "Método de pago" });

    await userEvent.click(chip("Método de pago", "Bizum"));
    await userEvent.type(screen.getByLabelText("Importe (€)"), "3");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    await avisos().findByText(/Registrado/);
    expect(cuerpos(api)[0]).toMatchObject({ metodoPago: "BIZUM" });
  });

  it("en un ingreso la leyenda es 'Cómo lo recibes' y ya no existe 'Método de pago'", async () => {
    preparar([]);
    await screen.findByRole("group", { name: "Método de pago" });

    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));

    expect(screen.getByRole("group", { name: "Cómo lo recibes" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Método de pago" })).not.toBeInTheDocument();
    expect(nombresDeRadios("Cómo lo recibes")).toEqual(["Tarjeta", "Efectivo", "Bizum", "Transferencia"]);
  });
});

describe("chips estables (calculados una vez por carga)", () => {
  const SIN_CAMBIOS = ["Alimentación", "Restaurantes", "Transporte", "Ocio", "Otras…"];

  it("tras registrar un movimiento de otra categoría, los chips no se mueven y no se vuelve a leer el mes", async () => {
    // Si se recalcularan, Salud (1 movimiento) desplazaría a Ocio.
    const api = preparar([]);
    await screen.findByRole("group", { name: "Categoría" });
    await userEvent.click(chip("Categoría", "Otras…"));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Otra categoría" }), "SALUD");
    await userEvent.type(screen.getByLabelText("Importe (€)"), "30");

    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    await avisos().findByText("Registrado: Salud 30,00 €");
    expect(api.transacciones).toHaveLength(1);
    expect(nombresDeRadios("Categoría")).toEqual(SIN_CAMBIOS);
    expect(chip("Categoría", "Otras…")).toBeChecked(); // Salud sigue elegida
    expect(screen.getByRole("combobox", { name: "Otra categoría" })).toHaveValue("SALUD");
    expect(api.peticionesA("GET", /^\/v1\/transacciones/)).toHaveLength(1);
  });

  it("tras registrar con una plantilla de un toque, tampoco cambian", async () => {
    const medico = plantilla({ ...CAFE, id: "2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e6f", nombre: "Médico", categoria: "SALUD", importeCentimos: 2000 });
    const api = preparar([medico]);
    await screen.findByRole("group", { name: "Categoría" });

    await userEvent.click(await botonDe(/Médico/));
    await avisos().findByText(/Registrado: Médico/);
    await userEvent.click(await botonDe(/Médico/));
    await waitFor(() => {
      expect(api.transacciones).toHaveLength(2);
    });

    expect(nombresDeRadios("Categoría")).toEqual(SIN_CAMBIOS);
  });

  it("tras Deshacer tampoco cambian", async () => {
    preparar([CAFE]);
    await screen.findByRole("group", { name: "Categoría" });
    await userEvent.click(await botonDe(/Café/));

    await userEvent.click(await avisos().findByRole("button", { name: "Deshacer" }));

    await avisos().findByText(/Deshecho/);
    expect(nombresDeRadios("Categoría")).toEqual(SIN_CAMBIOS);
  });
});

describe("lo de menos, dentro de <details>", () => {
  /** El <details> que contiene el resumen con este texto. */
  async function detallesDe(resumen: string) {
    const texto = await screen.findByText(resumen);
    const detalles = texto.closest("details");
    if (detalles === null) throw new Error(`"${resumen}" no está dentro de un <details>`);
    return detalles;
  }

  it("cerrado por defecto, con el resumen 'Hoy · Variable'", async () => {
    preparar([]);

    const detalles = await detallesDe("Hoy · Variable");

    expect(detalles.open).toBe(false);
  });

  it("dentro van la fecha, fijo o variable, las etiquetas y la nota; fuera, el importe, el tipo, los chips y Registrar", async () => {
    preparar([]);
    const detalles = await detallesDe("Hoy · Variable");
    const dentro = within(detalles);

    expect(dentro.getByLabelText("Fecha")).toBeInTheDocument();
    expect(dentro.getByRole("radio", { name: "Fijo" })).toBeInTheDocument();
    expect(dentro.getByRole("radio", { name: "Variable" })).toBeChecked();
    expect(dentro.getByLabelText("Etiquetas (separadas por comas)")).toBeInTheDocument();
    expect(dentro.getByLabelText("Nota (opcional)")).toBeInTheDocument();
    expect(detalles).not.toContainElement(screen.getByLabelText("Importe (€)"));
    expect(detalles).not.toContainElement(screen.getByRole("radio", { name: "Ingreso" }));
    expect(detalles).not.toContainElement(grupo("Categoría"));
    expect(detalles).not.toContainElement(grupo("Método de pago"));
    expect(detalles).not.toContainElement(screen.getByRole("button", { name: "Registrar" }));
  });

  it("una plantilla sin importe no lo abre", async () => {
    preparar();

    await userEvent.click(await botonDe(/Súper/));

    expect((await detallesDe("Hoy · Variable")).open).toBe(false);
  });

  it("viene de un ticket: abierto (hay que revisar la fecha leída), con 'Otras…' si la categoría no es un chip", async () => {
    const api = new ApiFalsa();
    const ticket = ticketConDatos({
      fecha: "2026-12-07", // hoy: el motivo de abrir es el ticket, no la fecha
      importeCentimos: 1579,
      categoria: "SALUD",
      metodoPago: "TARJETA",
      comercio: "FARMACIA EJEMPLO",
    });
    render(<FormularioRapido cliente={clienteDe(api)} hoy="2026-12-07" metodoPorDefecto="TARJETA" ticket={ticket} alRegistrar={() => undefined} />);

    expect(screen.getByRole("heading", { name: "Revisar el ticket" })).toBeInTheDocument();
    expect((await detallesDe("Hoy · Variable")).open).toBe(true);
    expect(chip("Categoría", "Otras…")).toBeChecked();
    expect(screen.getByRole("combobox", { name: "Otra categoría" })).toHaveValue("SALUD");
    expect(screen.getByLabelText("Nota (opcional)")).toHaveValue("FARMACIA EJEMPLO");
  });

  it("un ticket sin fecha leída también abre el <details>", async () => {
    const api = new ApiFalsa();
    const ticket = ticketConDatos({ importeCentimos: 500, comercio: "KIOSCO EJEMPLO" });
    render(<FormularioRapido cliente={clienteDe(api)} hoy="2026-12-07" metodoPorDefecto="TARJETA" ticket={ticket} alRegistrar={() => undefined} />);

    expect((await detallesDe("Hoy · Variable")).open).toBe(true);
  });

  it("un ticket con una categoría de las primeras del catálogo se marca como chip, sin pedir categoriasFrecuentes", async () => {
    const api = new ApiFalsa();
    const ticket = ticketConDatos({ importeCentimos: 500, categoria: "TRANSPORTE", comercio: "TAXI EJEMPLO" });
    render(<FormularioRapido cliente={clienteDe(api)} hoy="2026-12-07" metodoPorDefecto="TARJETA" ticket={ticket} alRegistrar={() => undefined} />);

    expect(await screen.findByRole("group", { name: "Categoría" })).toBeInTheDocument();
    expect(nombresDeRadios("Categoría")).toEqual(["Alimentación", "Restaurantes", "Transporte", "Ocio", "Otras…"]);
    expect(chip("Categoría", "Transporte")).toBeChecked();
  });

  it("si la fecha deja de ser hoy: se abre y el resumen la enseña como día/mes", async () => {
    preparar([]);
    const detalles = await detallesDe("Hoy · Variable");

    fireEvent.change(within(detalles).getByLabelText("Fecha"), { target: { value: "2026-12-12" } });

    await waitFor(() => {
      expect(screen.getByText("12/12 · Variable")).toBeInTheDocument();
    });
    expect((await detallesDe("12/12 · Variable")).open).toBe(true);
  });

  it("el resumen sigue lo que hay dentro: fecha, fijo y etiquetas", async () => {
    preparar([]);
    const detalles = await detallesDe("Hoy · Variable");

    fireEvent.change(within(detalles).getByLabelText("Fecha"), { target: { value: "2026-12-12" } });
    await userEvent.click(within(detalles).getByRole("radio", { name: "Fijo" }));
    await userEvent.type(within(detalles).getByLabelText("Etiquetas (separadas por comas)"), "viaje, cena");

    expect(await screen.findByText("12/12 · Fijo · 2 etiquetas")).toBeInTheDocument();
  });

  it("un ingreso no tiene fijo ni variable, pero la fecha, las etiquetas y la nota siguen dentro del <details>", async () => {
    preparar([]);
    await detallesDe("Hoy · Variable");

    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));

    expect(screen.queryByRole("radio", { name: "Fijo" })).not.toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Variable" })).not.toBeInTheDocument();
    const detalles = screen.getByLabelText("Fecha").closest("details");
    expect(detalles).not.toBeNull();
    expect(within(detalles as HTMLElement).getByLabelText("Nota (opcional)")).toBeInTheDocument();
    expect(detalles?.open).toBe(false);
  });

  it.each([
    ["la fecha", "fecha", "Fecha"],
    ["las etiquetas", "etiquetas[0]", "Etiquetas (separadas por comas)"],
    ["la nota", "nota", "Nota (opcional)"],
  ])("un error de la API en %s abre el <details> y lo deja junto al campo", async (_nombre, campo, etiqueta) => {
    const api = preparar([]);
    api.preparar("POST", POST_TX, () => problemaFalso(400, "validacion", [{ campo, mensaje: "Revisa este campo." }]));
    const detalles = await detallesDe("Hoy · Variable");
    expect(detalles.open).toBe(false);

    await userEvent.type(screen.getByLabelText("Importe (€)"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    await screen.findByRole("alert");
    expect(detalles.open).toBe(true);
    expect(within(detalles).getByLabelText(etiqueta)).toHaveAccessibleDescription("Revisa este campo.");
  });

  it("un error del importe no abre el <details> (el importe está fuera)", async () => {
    preparar([]);
    const detalles = await detallesDe("Hoy · Variable");

    await userEvent.type(screen.getByLabelText("Importe (€)"), "12,345");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    expect(screen.getByLabelText("Importe (€)")).toHaveAttribute("aria-invalid", "true");
    expect(detalles.open).toBe(false);
  });

  it("registrar con el <details> cerrado envía hoy, variable, sin etiquetas y sin nota (como en la v1)", async () => {
    const api = preparar([]);
    await detallesDe("Hoy · Variable");

    await userEvent.type(screen.getByLabelText("Importe (€)"), "4");
    await userEvent.click(screen.getByRole("button", { name: "Registrar" }));

    await avisos().findByText(/Registrado/);
    expect(cuerpos(api)[0]).toMatchObject({ fecha: "2026-12-07", naturalezaGasto: "VARIABLE", etiquetas: [], nota: null });
  });
});
