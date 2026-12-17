// La pantalla "Tickets" (ADR 0024 y 0025): hacer una foto de un ticket, que la IA lo lea y
// revisarlo antes de guardarlo como movimiento.
//
// 1. La foto se comprime en el navegador (sin EXIF, comprimirFoto.ts) y se sube directa a S3 con
//    la presigned POST que da la API (gasta una de las 10 fotos del día).
// 2. Se consulta el ticket cada 2 s hasta que la IA lo ha leído (PENDIENTE) o no ha podido
//    (FALLIDO). La IA tarda unos segundos: si a los 20 s sigue PROCESANDO, algo va mal, y la
//    lista ofrece rellenarlo a mano o descartarlo sin esperar (mantenimiento 01, B2). Si la API
//    lo da por perdido (30 min), llega FALLIDO con motivo PLAZO_AGOTADO.
// 3. Revisar es el formulario de registro relleno con lo leído: al registrar, la transacción
//    lleva origen TICKET y el id del ticket (ADR 0024). El ticket pasa a CONFIRMADO unos segundos
//    después (evento), así que aquí se quita de la lista al momento.
// 4. Descartar borra el ticket y su foto, con la versión leída (If-Match).
//
// Sin vista previa de la foto: haría falta `blob:` en la CSP (img-src) y no aporta para revisar.

import { type ChangeEvent, useCallback, useEffect, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi, esErrorDeRed } from "../api/errores";
import { nuevoUuid } from "../api/ids";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { ErrorDeSubida, subirArchivo } from "../api/subidaS3";
import {
  eliminarTicket,
  listarTickets,
  obtenerTicket,
  pedirUrlDeSubida,
  TAMANO_MAXIMO_BYTES,
  type Ticket,
} from "../api/tickets";
import { DialogoConfirmacion } from "../comun/DialogoConfirmacion";
import { nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { fechaCorta } from "../fechas";
import { FormularioRapido } from "../registro/FormularioRapido";
import { type Compresor, comprimirFoto, FotoIlegible } from "./comprimirFoto";

const ESPERA_ENTRE_CONSULTAS_MS = 2000;
const CONSULTAS_MAXIMAS = 10; // 20 s: la IA tarda unos 2 a 6 s
/** A partir de cuánto un ticket que sigue PROCESANDO "tarda más de lo normal". */
const TARDANZA_MS = 20_000;

interface Props {
  cliente: ClienteApi;
  /** Fecha local de hoy (YYYY-MM-DD): la de un ticket sin fecha legible. */
  hoy: string;
  /** Para las pruebas: el compresor (jsdom no tiene canvas), el fetch a S3, la espera y la hora. */
  comprimir?: Compresor;
  hacerFetch?: typeof fetch;
  esperar?: (ms: number) => Promise<void>;
  ahora?: () => Date;
}

type Subida =
  | { tipo: "inicial" }
  | { tipo: "trabajando"; paso: string }
  | { tipo: "error"; mensaje: string }
  | { tipo: "aviso"; mensaje: string };

type Lista = { estado: "cargando" } | { estado: "lista"; tickets: Ticket[] } | { estado: "error"; mensaje: string };

const esperarDeVerdad = (ms: number) => new Promise<void>((seguir) => setTimeout(seguir, ms));
const horaDeVerdad = () => new Date();

/** Sigue PROCESANDO más de lo que tarda la IA: se puede rellenar a mano o descartar. */
function tardando(ticket: Ticket, ahora: () => Date): boolean {
  return ticket.estado === "PROCESANDO" && ahora().getTime() - Date.parse(ticket.creadoEn) > TARDANZA_MS;
}

export function PantallaTickets({
  cliente,
  hoy,
  comprimir = comprimirFoto,
  hacerFetch = fetch,
  esperar = esperarDeVerdad,
  ahora = horaDeVerdad,
}: Props) {
  const [lista, setLista] = useState<Lista>({ estado: "cargando" });
  const [subida, setSubida] = useState<Subida>({ tipo: "inicial" });
  const [revisando, setRevisando] = useState<Ticket | null>(null);
  const [descartando, setDescartando] = useState<Ticket | null>(null);
  const trabajando = subida.tipo === "trabajando";

  const recargar = useCallback(async () => {
    try {
      setLista({ estado: "lista", tickets: await listarTickets(cliente) });
    } catch (error) {
      setLista({ estado: "error", mensaje: mensajeDeErrorDeApi(error) });
    }
  }, [cliente]);

  // La carga inicial: el estado cambia en la respuesta, y solo si la pantalla sigue abierta.
  useEffect(() => {
    let vigente = true;
    listarTickets(cliente).then(
      (tickets) => {
        if (vigente) setLista({ estado: "lista", tickets });
      },
      (error: unknown) => {
        if (vigente) setLista({ estado: "error", mensaje: mensajeDeErrorDeApi(error) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente]);

  async function hacerFoto(evento: ChangeEvent<HTMLInputElement>) {
    const foto = evento.target.files?.[0];
    evento.target.value = ""; // la misma foto otra vez también dispara el cambio
    if (foto === undefined || trabajando) return;
    try {
      setSubida({ tipo: "trabajando", paso: "Preparando la foto…" });
      const jpeg = await comprimir(foto);
      if (jpeg.size > TAMANO_MAXIMO_BYTES) {
        setSubida({ tipo: "error", mensaje: "La foto ocupa demasiado incluso comprimida. Prueba con otra." });
        return;
      }
      const id = nuevoUuid();
      setSubida({ tipo: "trabajando", paso: "Subiendo la foto…" });
      const url = await pedirUrlDeSubida(cliente, id, nuevoUuid());
      await subirArchivo(url, jpeg, hacerFetch);
      setSubida({ tipo: "trabajando", paso: "Leyendo el ticket…" });
      const ticket = await esperarLectura(id);
      await recargar();
      if (ticket?.estado === "PENDIENTE") {
        setSubida({ tipo: "inicial" });
        setRevisando(ticket);
      } else if (ticket?.estado === "FALLIDO") {
        setSubida({ tipo: "aviso", mensaje: "No se ha podido leer el ticket. Rellénalo a mano o descártalo." });
      } else {
        setSubida({
          tipo: "aviso",
          mensaje: "Está tardando más de lo normal. Puedes rellenarlo a mano o descartarlo desde la lista.",
        });
      }
    } catch (error) {
      setSubida({ tipo: "error", mensaje: mensajeDeError(error) });
    }
  }

  async function esperarLectura(id: string): Promise<Ticket | null> {
    for (let consulta = 0; consulta < CONSULTAS_MAXIMAS; consulta++) {
      const ticket = await obtenerTicket(cliente, id);
      if (ticket.estado !== "PROCESANDO") return ticket;
      await esperar(ESPERA_ENTRE_CONSULTAS_MS);
    }
    return null;
  }

  function quitarDeLaLista(id: string) {
    setLista((actual) =>
      actual.estado === "lista" ? { estado: "lista", tickets: actual.tickets.filter((t) => t.id !== id) } : actual,
    );
  }

  async function descartar(ticket: Ticket) {
    try {
      await eliminarTicket(cliente, ticket);
      quitarDeLaLista(ticket.id);
      setSubida({ tipo: "aviso", mensaje: "Ticket descartado y foto borrada." });
    } catch (error) {
      // 404: ya no estaba. 412: ha cambiado (se ha leído o confirmado): se recarga para verlo.
      if (error instanceof ErrorDeApi && error.status === 412) {
        setSubida({ tipo: "error", mensaje: "El ticket ha cambiado mientras tanto. Revisa la lista." });
      } else if (!(error instanceof ErrorDeApi && error.status === 404)) {
        setSubida({ tipo: "error", mensaje: mensajeDeErrorDeApi(error) });
      }
      await recargar();
    }
  }

  if (revisando !== null) {
    return (
      <section aria-label="Revisar el ticket" className="tarjeta">
        <FormularioRapido
          key={revisando.id}
          cliente={cliente}
          hoy={hoy}
          metodoPorDefecto="TARJETA"
          ticket={revisando}
          alRegistrar={() => {
            quitarDeLaLista(revisando.id);
            setRevisando(null);
            setSubida({ tipo: "aviso", mensaje: "Movimiento registrado desde el ticket." });
          }}
          alFallar={() => void recargar()}
          alCancelar={() => {
            setRevisando(null);
          }}
        />
      </section>
    );
  }

  return (
    <section aria-labelledby="titulo-tickets" className="tarjeta">
      <h2 id="titulo-tickets">Tickets</h2>
      <p>Haz una foto de un ticket de compra: se lee solo y lo revisas antes de guardarlo.</p>

      <div className="formulario">
        <label htmlFor="foto-ticket">Hacer foto del ticket</label>
        <input
          id="foto-ticket"
          type="file"
          accept="image/*"
          capture="environment"
          disabled={trabajando}
          aria-describedby="aviso-privacidad-ticket"
          onChange={(e) => void hacerFoto(e)}
        />
      </div>
      <p id="aviso-privacidad-ticket" className="ayuda">
        La foto se envía a un servicio de IA de Amazon dentro de la UE para leer el ticket. Se borra a los
        30 días o al descartarla. Tapa el nombre o el número de tarjeta si aparecen. Hasta 10 fotos al día.
      </p>

      {subida.tipo === "trabajando" && <p aria-live="polite">{subida.paso}</p>}
      {subida.tipo === "error" && (
        <p role="alert" className="error">
          {subida.mensaje}
        </p>
      )}
      {subida.tipo === "aviso" && <p role="status">{subida.mensaje}</p>}

      <h3 id="titulo-pendientes">Por revisar</h3>
      {lista.estado === "cargando" && <p>Cargando…</p>}
      {lista.estado === "error" && (
        <p role="alert" className="error">
          {lista.mensaje}
        </p>
      )}
      {lista.estado === "lista" && lista.tickets.length === 0 && <p className="ayuda">No hay tickets por revisar.</p>}
      {lista.estado === "lista" && lista.tickets.length > 0 && (
        <ul aria-labelledby="titulo-pendientes" className="lista-tickets">
          {lista.tickets.map((ticket) => (
            <li key={ticket.id}>
              <span>{resumenDe(ticket, ahora)}</span>
              {(ticket.estado !== "PROCESANDO" || tardando(ticket, ahora)) && (
                <span className="acciones">
                  <button
                    type="button"
                    onClick={() => {
                      setRevisando(ticket);
                    }}
                  >
                    {ticket.estado === "PENDIENTE" ? "Revisar" : "Rellenar a mano"}
                  </button>
                  <button
                    type="button"
                    className="secundario"
                    onClick={() => {
                      setDescartando(ticket);
                    }}
                  >
                    Descartar
                  </button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      <DialogoConfirmacion
        abierto={descartando !== null}
        titulo="¿Descartar el ticket?"
        detalle="Se borran el ticket y su foto. No se registra ningún movimiento."
        accion="Descartar"
        alDecidir={(confirmado) => {
          const ticket = descartando;
          setDescartando(null);
          if (confirmado && ticket) void descartar(ticket);
        }}
      />
    </section>
  );
}

/** Lo que se ve de cada ticket en la lista: su fecha de subida y lo leído, si lo hay. */
function resumenDe(ticket: Ticket, ahora: () => Date): string {
  const subido = `Foto del ${fechaCorta(ticket.creadoEn.slice(0, 10))}`;
  if (ticket.estado === "PROCESANDO") {
    return tardando(ticket, ahora) ? `${subido}: está tardando más de lo normal` : `${subido}: leyendo…`;
  }
  if (ticket.estado === "FALLIDO") {
    return ticket.motivo === "PLAZO_AGOTADO" ? `${subido}: no se ha leído a tiempo` : `${subido}: no se ha podido leer`;
  }
  const leidos = ticket.datosExtraidos ?? {};
  const partes = [
    leidos.importeCentimos == null ? null : formatearImporte(leidos.importeCentimos),
    leidos.comercio ?? null,
    leidos.categoria == null ? null : nombreDe(leidos.categoria),
    leidos.fecha == null ? null : fechaCorta(leidos.fecha),
  ].filter((parte) => parte !== null);
  return partes.length > 0 ? `${subido}: ${partes.join(" · ")}` : `${subido}: sin datos legibles`;
}

function mensajeDeError(error: unknown): string {
  if (error instanceof FotoIlegible) return "No se ha podido abrir la foto. Prueba con otra (JPEG o PNG).";
  if (error instanceof ErrorDeApi && error.tipo === "cupo-agotado") {
    return "Ya has subido las 10 fotos de hoy. Vuelve a intentarlo mañana.";
  }
  if (error instanceof ErrorDeSubida) return "No se ha podido subir la foto. Vuelve a intentarlo.";
  if (esErrorDeRed(error) || error instanceof ErrorDeApi) return mensajeDeErrorDeApi(error);
  return "Algo ha fallado. Vuelve a intentarlo.";
}
