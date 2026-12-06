// La pantalla principal contra una API falsa en memoria (con idempotencia como la real).
// Lo más importante: un doble toque rápido registra **un** movimiento (criterio de "terminado"
// de la etapa 4), y un reintento tras un fallo de red no duplica.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { describe, expect, it } from "vitest";

import { crearClienteApi } from "../api/cliente";
import type { Plantilla } from "../api/plantillas";
import type { Transaccion, TransaccionNueva } from "../api/transacciones";
import { ApiFalsa, problemaFalso } from "../pruebas/apiFalsa";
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
    expect(screen.getByLabelText("Categoría")).toHaveValue("ALIMENTACION");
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

    expect(await screen.findByLabelText("Método de pago")).toHaveValue("BIZUM");
    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));
    expect(screen.queryByRole("radio", { name: "Variable" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Categoría")).toHaveValue("NOMINA");
    expect(screen.getByLabelText("Cómo lo recibes")).toHaveValue("TRANSFERENCIA");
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

    await userEvent.selectOptions(await screen.findByLabelText("Método de pago"), "EFECTIVO");
    await userEvent.click(screen.getByRole("radio", { name: "Ingreso" }));
    expect(screen.getByLabelText("Cómo lo recibes")).toHaveValue("EFECTIVO");
    await userEvent.click(screen.getByRole("radio", { name: "Gasto" }));
    expect(screen.getByLabelText("Método de pago")).toHaveValue("EFECTIVO");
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
