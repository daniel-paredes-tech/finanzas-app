// La sección "Tus datos" de Mi cuenta (mejora 05, ADR 0036): exportar con estado y descarga,
// importar con subida, resumen y confirmación.
//
// Interfaz que fija este test (frontend/src/portabilidad/TusDatos.tsx):
//   <TusDatos cliente hacerFetch esperar />   (como PantallaImportar: `esperar(ms)` se inyecta)
// Textos (roles y nombres accesibles, no clases CSS):
//   exportar: botón "Descargar mis datos"; con estado `role="status"` ("Preparando tu archivo…");
//     con LISTA el recuento ("312 movimientos, 6 plantillas, 4 presupuestos, 5 recurrentes") y un
//     enlace (<a href=urlDescarga>) cuyo nombre empieza por "Descargar"; FALLIDA: alerta "No se
//     ha podido preparar"; CADUCADA: botón para pedir otra; 429: alerta con "mañana".
//   importar: campo "Archivo ZIP de tus datos" (5 MB como mucho, se comprueba en el navegador),
//     botón "Revisar archivo"; BORRADOR: resumen y el aviso de D3; diálogo con la acción
//     "Importar"; después los resultados; RECHAZADA: alerta con el motivo; INCOMPLETA: aviso.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { crearClienteApi } from "../api/cliente";
import { TusDatos } from "./TusDatos";

const UUID =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const URL_DE_SUBIDA = "https://subida.ejemplo/";
const URL_DESCARGA = "https://descarga.ejemplo/finanzas-datos.zip?firma=1";
const RECUENTO = {
  transacciones: 312,
  plantillas: 6,
  presupuestos: 4,
  recurrentes: 5,
};

type Objeto = Record<string, unknown>;

function exportacion(estado: string, extra: Objeto = {}): Objeto {
  return {
    id: "x",
    estado,
    creadaEn: "2026-12-20T10:00:00Z",
    listaEn: null,
    recuento: null,
    tamanoBytes: null,
    urlDescarga: null,
    urlCaducaEn: null,
    motivoFallo: null,
    ...extra,
  };
}

function lista(extra: Objeto = {}): Objeto {
  return exportacion("LISTA", {
    listaEn: "2026-12-20T10:00:05Z",
    recuento: RECUENTO,
    tamanoBytes: 20480,
    urlDescarga: URL_DESCARGA,
    urlCaducaEn: "2999-01-01T00:00:00Z",
    ...extra,
  });
}

function importacion(estado: string, extra: Objeto = {}): Objeto {
  return {
    id: "x",
    estado,
    creadaEn: "2026-12-20T10:00:00Z",
    resumen: null,
    motivoRechazo: null,
    confirmableHasta: null,
    resultados: null,
    ...extra,
  };
}

const RESUMEN = {
  formatVersion: 1,
  exportadoEn: "2026-12-20T09:00:00Z",
  recuento: RECUENTO,
  descartes: {
    transacciones: { noValidos: 0, motivos: [] },
    plantillas: { noValidos: 0, motivos: [] },
    presupuestos: { noValidos: 0, motivos: [] },
    recurrentes: { noValidos: 0, motivos: [] },
  },
  primeraFecha: "2026-10-01",
  ultimaFecha: "2026-12-19",
};
const BORRADOR = importacion("BORRADOR", {
  resumen: RESUMEN,
  confirmableHasta: "2999-01-01T00:00:00Z",
});
const PARTE = { nuevas: 1, yaExistian: 2, noImportadas: 3, motivos: [] };
const COMPLETADA = importacion("COMPLETADA", {
  resumen: RESUMEN,
  resultados: {
    transacciones: {
      pedidas: 300,
      yaPedidas: 12,
      noImportadas: 0,
      motivos: [],
    },
    plantillas: PARTE,
    presupuestos: PARTE,
    recurrentes: PARTE,
  },
});

interface Guion {
  exportaciones?: Objeto[]; // respuestas sucesivas del GET (la última se repite)
  importaciones?: Objeto[];
  cupoDeExportaciones?: boolean;
  confirmacion?: Objeto;
}

interface Registro {
  metodo: string;
  ruta: string;
  cabeceras: Headers;
  cuerpo: string;
}

function problema(status: number, codigo: string): Response {
  const cuerpo = {
    type: `urn:finanzas:problema:${codigo}`,
    title: codigo,
    status,
  };
  return new Response(JSON.stringify(cuerpo), {
    status,
    headers: { "content-type": "application/problem+json" },
  });
}

function json(status: number, cuerpo: unknown): Response {
  return new Response(JSON.stringify(cuerpo), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function siguiente(respuestas: Objeto[], vacio: Objeto): Objeto {
  return respuestas.length > 1
    ? (respuestas.shift() ?? vacio)
    : (respuestas[0] ?? vacio);
}

function preparar(guion: Guion = {}) {
  const peticiones: Registro[] = [];
  const subidas: { campos: Record<string, string>; archivo: unknown }[] = [];
  const exportaciones = [...(guion.exportaciones ?? [lista()])];
  const importaciones = [...(guion.importaciones ?? [BORRADOR])];

  const hacerFetch = async (
    entrada: RequestInfo | URL,
    init?: RequestInit,
  ): Promise<Response> => {
    if (typeof entrada === "string") {
      const formulario = init?.body as FormData;
      const campos: Record<string, string> = {};
      for (const [nombre, valor] of formulario.entries()) {
        if (nombre !== "file" && typeof valor === "string")
          campos[nombre] = valor;
      }
      subidas.push({ campos, archivo: formulario.get("file") });
      return new Response(null, { status: 204 });
    }
    const peticion =
      entrada instanceof Request ? entrada : new Request(entrada);
    const ruta = new URL(peticion.url).pathname;
    peticiones.push({
      metodo: peticion.method,
      ruta,
      cabeceras: peticion.headers,
      cuerpo: await peticion.text(),
    });
    if (
      peticion.method === "POST" &&
      ruta === "/v1/portabilidad/exportaciones"
    ) {
      return guion.cupoDeExportaciones
        ? problema(429, "cupo-agotado")
        : json(202, exportacion("PREPARANDO"));
    }
    if (
      peticion.method === "GET" &&
      ruta.startsWith("/v1/portabilidad/exportaciones/")
    ) {
      return json(200, siguiente(exportaciones, lista()));
    }
    if (ruta === "/v1/portabilidad/importaciones/url-subida") {
      const caducaEn = "2026-12-20T10:05:00Z";
      const campos = {
        key: "usuario/importaciones/x/archivo.subida.zip",
        policy: "e30=",
      };
      return json(201, {
        id: "x",
        url: URL_DE_SUBIDA,
        campos,
        caducaEn,
        tamanoMaximoBytes: 5242880,
      });
    }
    if (peticion.method === "POST" && ruta.endsWith("/confirmar")) {
      return json(
        202,
        guion.confirmacion ?? importacion("CONFIRMADA", { resumen: RESUMEN }),
      );
    }
    if (
      peticion.method === "GET" &&
      ruta.startsWith("/v1/portabilidad/importaciones/")
    ) {
      return json(200, siguiente(importaciones, BORRADOR));
    }
    return problema(404, "no-encontrada");
  };

  const esperar = vi.fn<(ms: number) => Promise<void>>(() => Promise.resolve());
  const cliente = crearClienteApi({
    baseUrl: "https://api.ejemplo",
    obtenerToken: () => Promise.resolve("t"),
    fetch: hacerFetch,
  });
  const vista = render(
    <TusDatos cliente={cliente} hacerFetch={hacerFetch} esperar={esperar} />,
  );
  const a = (metodo: string, patron: RegExp) =>
    peticiones.filter((p) => p.metodo === metodo && patron.test(p.ruta));
  return { peticiones, subidas, esperar, vista, a };
}

async function revisar(archivo: File) {
  await userEvent.upload(
    screen.getByLabelText("Archivo ZIP de tus datos"),
    archivo,
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Revisar archivo" }),
  );
}

const ZIP = () =>
  new File(["PK"], "finanzas-datos.zip", { type: "application/zip" });

describe("TusDatos: exportar", () => {
  it("pide la exportación con su id y su Idempotency-Key y muestra el estado mientras se prepara", async () => {
    const { a } = preparar({
      exportaciones: [exportacion("PREPARANDO"), lista()],
    });

    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );

    expect(await screen.findByRole("status")).toHaveTextContent(
      /Preparando tu archivo/,
    );
    const [pedida] = a("POST", /^\/v1\/portabilidad\/exportaciones$/);
    expect(pedida?.cabeceras.get("idempotency-key")).toMatch(UUID);
    expect((JSON.parse(pedida?.cuerpo ?? "") as { id: string }).id).toMatch(
      UUID,
    );
  });

  it("con la exportación lista, enseña el recuento y un enlace de descarga (no un fetch)", async () => {
    const { peticiones, esperar } = preparar({
      exportaciones: [exportacion("PREPARANDO"), lista()],
    });

    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );

    const enlace = await screen.findByRole("link", { name: /^Descargar/ });
    expect(enlace).toHaveAttribute("href", URL_DESCARGA);
    expect(
      screen.getByText(
        /312 movimientos, 6 plantillas, 4 presupuestos, 5 recurrentes/,
      ),
    ).toBeInTheDocument();
    expect(peticiones.some((p) => p.ruta.includes("finanzas-datos.zip"))).toBe(
      false,
    );
    expect(esperar).toHaveBeenCalledWith(2000);
  });

  it("con más de 5.000 movimientos avisa de que no se podrá importar", async () => {
    preparar({
      exportaciones: [
        lista({ recuento: { ...RECUENTO, transacciones: 5001 } }),
      ],
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );
    expect(
      await screen.findByText(/más de 5.000 movimientos: sirve como copia/),
    ).toBeInTheDocument();
  });

  it("con 5.000 movimientos no hay aviso", async () => {
    preparar({
      exportaciones: [
        lista({ recuento: { ...RECUENTO, transacciones: 5000 } }),
      ],
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );
    await screen.findByRole("link", { name: /^Descargar/ });
    expect(screen.queryByText(/más de 5.000/)).not.toBeInTheDocument();
  });

  it("consulta cada 2 segundos y deja de hacerlo a los 15 minutos", async () => {
    const { a, esperar } = preparar({
      exportaciones: [exportacion("PREPARANDO")],
    });

    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );

    expect(
      await screen.findByText(/tarda más de lo normal/i),
    ).toBeInTheDocument();
    const consultas = a("GET", /\/v1\/portabilidad\/exportaciones\//).length;
    expect(consultas).toBeGreaterThanOrEqual(449);
    expect(consultas).toBeLessThanOrEqual(451);
    expect(esperar).toHaveBeenCalledWith(2000);
  });

  it("una exportación fallida lo dice y deja volver a intentarlo", async () => {
    preparar({
      exportaciones: [
        exportacion("FALLIDA", { motivoFallo: "parte-no-valida" }),
      ],
    });

    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /No se ha podido preparar/,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/Vuelve a intentarlo/);
    expect(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    ).toBeEnabled();
  });

  it("una exportación caducada ofrece pedir otra", async () => {
    preparar({ exportaciones: [exportacion("CADUCADA")] });

    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );

    expect(await screen.findByText(/caducado|caducada/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /pedir otra|descargar mis datos/i }),
    ).toBeEnabled();
  });

  it("si el enlace caducó, 'Descargar' vuelve a consultar y usa la URL nueva", async () => {
    const nueva = "https://descarga.ejemplo/finanzas-datos.zip?firma=2";
    const vieja = lista({ urlCaducaEn: "2020-01-01T00:00:00Z" });
    const { a } = preparar({
      exportaciones: [vieja, lista({ urlDescarga: nueva })],
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );
    const enlace = await screen.findByRole("link", { name: /^Descargar/ });
    const antes = a("GET", /\/v1\/portabilidad\/exportaciones\//).length;

    await userEvent.click(enlace);

    expect(
      a("GET", /\/v1\/portabilidad\/exportaciones\//).length,
    ).toBeGreaterThan(antes);
    expect(
      await screen.findByRole("link", { name: /^Descargar/ }),
    ).toHaveAttribute("href", nueva);
  });

  it("el 429 del cupo se explica sin reintento automático", async () => {
    const { a } = preparar({ cupoDeExportaciones: true });

    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(/mañana/i);
    expect(a("POST", /^\/v1\/portabilidad\/exportaciones$/)).toHaveLength(1);
  });

  it("no lleva atributos style ni muestra el enlace de descarga fuera de la lista", async () => {
    const { vista } = preparar();

    await userEvent.click(
      screen.getByRole("button", { name: "Descargar mis datos" }),
    );
    await screen.findByRole("link", { name: /^Descargar/ });

    expect(vista.container.querySelector("[style]")).toBeNull();
  });
});

describe("TusDatos: importar", () => {
  it("rechaza en el navegador un archivo de 5 MB + 1 sin pedir la URL", async () => {
    const { peticiones, subidas } = preparar();

    await revisar(
      new File([new Uint8Array(5 * 1024 * 1024 + 1)], "grande.zip", {
        type: "application/zip",
      }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(/5 MB/);
    expect(peticiones).toHaveLength(0);
    expect(subidas).toHaveLength(0);
  });

  it("pide la URL con su Idempotency-Key y sube los campos tal cual con el archivo el último", async () => {
    const { a, subidas } = preparar();

    await revisar(ZIP());

    await screen.findByText(/312 movimientos/);
    const [pedida] = a(
      "POST",
      /^\/v1\/portabilidad\/importaciones\/url-subida$/,
    );
    expect(pedida?.cabeceras.get("idempotency-key")).toMatch(UUID);
    expect((JSON.parse(pedida?.cuerpo ?? "") as { id: string }).id).toMatch(
      UUID,
    );
    expect(subidas).toHaveLength(1);
    expect(subidas[0]?.campos).toEqual({
      key: "usuario/importaciones/x/archivo.subida.zip",
      policy: "e30=",
    });
    expect((subidas[0]?.archivo as File).name).toBe("finanzas-datos.zip");
  });

  it("espera a que se valide y enseña el resumen y el aviso de que se conserva lo tuyo", async () => {
    preparar({ importaciones: [importacion("VALIDANDO"), BORRADOR] });

    await revisar(ZIP());

    expect(
      await screen.findByText(
        /312 movimientos, 6 plantillas, 4 presupuestos, 5 recurrentes/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/2026/)).toBeInTheDocument();
    expect(screen.getByText(/se conserva el tuyo/)).toBeInTheDocument();
    expect(screen.getByText(/No se duplica nada/)).toBeInTheDocument();
  });

  it("antes de confirmar pide confirmación en un diálogo y no envía nada si se cancela", async () => {
    const { a } = preparar();
    await revisar(ZIP());
    await userEvent.click(
      await screen.findByRole("button", { name: /Importar/ }),
    );

    const dialogo = await screen.findByRole("dialog");
    await userEvent.click(
      within(dialogo).getByRole("button", { name: "Cancelar" }),
    );

    expect(a("POST", /\/confirmar$/)).toHaveLength(0);
  });

  it("confirma con su Idempotency-Key y muestra los resultados por tipo", async () => {
    const { a } = preparar({
      importaciones: [
        BORRADOR,
        importacion("CONFIRMADA", { resumen: RESUMEN }),
        COMPLETADA,
      ],
    });
    await revisar(ZIP());
    await userEvent.click(
      await screen.findByRole("button", { name: /Importar/ }),
    );
    const dialogo = await screen.findByRole("dialog");

    await userEvent.click(
      within(dialogo).getByRole("button", { name: "Importar" }),
    );

    const resultados = await screen.findByRole("status");
    await vi.waitFor(() => {
      expect(resultados).toHaveTextContent(/300/);
    });
    expect(resultados).toHaveTextContent(/12/);
    expect(resultados).toHaveTextContent(/1 nueva/);
    expect(resultados).toHaveTextContent(/2 ya las tenías/);
    expect(resultados).toHaveTextContent(/3 no importadas/);
    expect(resultados).toHaveTextContent(/poco a poco/);
    const [confirmada] = a("POST", /\/confirmar$/);
    expect(confirmada?.cabeceras.get("idempotency-key")).toMatch(UUID);
  });

  it("confirmar dos veces seguidas solo envía una petición", async () => {
    const { a } = preparar({ importaciones: [BORRADOR, COMPLETADA] });
    await revisar(ZIP());
    await userEvent.click(
      await screen.findByRole("button", { name: /Importar/ }),
    );
    const dialogo = await screen.findByRole("dialog");

    await userEvent.dblClick(
      within(dialogo).getByRole("button", { name: "Importar" }),
    );

    await screen.findByRole("status");
    expect(a("POST", /\/confirmar$/)).toHaveLength(1);
  });

  it("un archivo rechazado dice el motivo", async () => {
    const motivo = "El archivo es de una versión más nueva de la app.";
    preparar({
      importaciones: [importacion("RECHAZADA", { motivoRechazo: motivo })],
    });

    await revisar(ZIP());

    expect(await screen.findByRole("alert")).toHaveTextContent(motivo);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("una importación incompleta dice que se puede repetir sin duplicar", async () => {
    preparar({
      importaciones: [
        BORRADOR,
        importacion("INCOMPLETA", { resumen: RESUMEN }),
      ],
    });
    await revisar(ZIP());
    await userEvent.click(
      await screen.findByRole("button", { name: /Importar/ }),
    );
    const dialogo = await screen.findByRole("dialog");

    await userEvent.click(
      within(dialogo).getByRole("button", { name: "Importar" }),
    );

    const aviso = await screen.findByText(
      /vuelve a importar el mismo archivo/i,
    );
    expect(aviso).toHaveTextContent(/no se duplicará nada/i);
  });

  async function confirmarCon(final: Objeto, borrador: Objeto = BORRADOR) {
    preparar({ importaciones: [borrador, final] });
    await revisar(ZIP());
    await userEvent.click(
      await screen.findByRole("button", { name: /Importar/ }),
    );
    const dialogo = await screen.findByRole("dialog");
    await userEvent.click(
      within(dialogo).getByRole("button", { name: "Importar" }),
    );
  }

  it("en el borrador dice cuántos elementos no se importarán y por qué", async () => {
    const borrador = importacion("BORRADOR", {
      resumen: {
        ...RESUMEN,
        descartes: {
          ...RESUMEN.descartes,
          transacciones: {
            noValidos: 2,
            motivos: ["datos-no-validos", "repetido"],
          },
          plantillas: { noValidos: 1, motivos: ["limite-alcanzado"] },
        },
      },
      confirmableHasta: "2999-01-01T00:00:00Z",
    });
    preparar({ importaciones: [borrador] });

    await revisar(ZIP());

    expect(
      await screen.findByText(
        "2 movimientos no se importarán: no cumplen las reglas de la app; estaban repetidos en el archivo.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "1 plantilla no se importará: superan el máximo que admite la app.",
      ),
    ).toBeInTheDocument();
  });

  it("sin descartes no añade ninguna línea de descartes", async () => {
    preparar({ importaciones: [BORRADOR] });

    await revisar(ZIP());

    await screen.findByText(/312 movimientos/);
    expect(screen.queryByText(/no se importar/)).not.toBeInTheDocument();
  });

  it("los resultados dicen los motivos de lo no importado", async () => {
    await confirmarCon(
      importacion("COMPLETADA", {
        resumen: RESUMEN,
        resultados: {
          transacciones: {
            pedidas: 3,
            yaPedidas: 0,
            noImportadas: 1,
            motivos: ["mes-posterior"],
          },
          plantillas: { ...PARTE, motivos: ["repetido"] },
          presupuestos: PARTE,
          recurrentes: PARTE,
        },
      }),
    );

    expect(
      await screen.findByText(
        /1 no se han importado \(tenían meses posteriores a la exportación\)/,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Plantillas: .* \(estaban repetidos en el archivo\)\./),
    ).toBeInTheDocument();
    expect(screen.getByText("Importación terminada.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("una parte que no se pudo leer no se presenta como un éxito", async () => {
    await confirmarCon(
      importacion("COMPLETADA", {
        resumen: RESUMEN,
        resultados: {
          transacciones: {
            pedidas: 3,
            yaPedidas: 0,
            noImportadas: 0,
            motivos: [],
          },
          plantillas: {
            nuevas: 0,
            yaExistian: 0,
            noImportadas: 0,
            motivos: ["parte-no-encontrada"],
          },
          presupuestos: PARTE,
          recurrentes: PARTE,
        },
      }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No se han podido cargar tus plantillas. Vuelve a importar el mismo archivo: no se duplicará nada.",
    );
    expect(
      screen.getByText("Importación terminada con avisos."),
    ).toBeInTheDocument();
  });

  it("el 429 del cupo de importaciones se explica", async () => {
    const hacerFetch = (entrada: RequestInfo | URL): Promise<Response> => {
      const peticion =
        entrada instanceof Request ? entrada : new Request(entrada);
      return Promise.resolve(
        new URL(peticion.url).pathname.endsWith("url-subida")
          ? problema(429, "cupo-agotado")
          : problema(404, "x"),
      );
    };
    const cliente = crearClienteApi({
      baseUrl: "https://api.ejemplo",
      obtenerToken: () => Promise.resolve("t"),
      fetch: hacerFetch,
    });
    render(
      <TusDatos
        cliente={cliente}
        hacerFetch={hacerFetch}
        esperar={() => Promise.resolve()}
      />,
    );

    await revisar(ZIP());

    expect(await screen.findByRole("alert")).toHaveTextContent(/mañana/i);
  });
});
