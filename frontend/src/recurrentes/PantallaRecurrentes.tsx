// Recurrentes (ADR 0023): los movimientos que se crean solos cada mes. Listar, crear, editar,
// pausar o reanudar, y borrar. Como mucho 30 por persona.

import { useEffect, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import {
  datosDe,
  editarRecurrente,
  eliminarRecurrente,
  listarRecurrentes,
  type Recurrente,
} from "../api/recurrentes";
import { DialogoConfirmacion } from "../comun/DialogoConfirmacion";
import { nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { nombreDelMes } from "../fechas";
import { FormularioRecurrente } from "./FormularioRecurrente";

const MAXIMO = 30;

type Datos = { estado: "cargando" } | { estado: "lista"; recurrentes: Recurrente[] } | { estado: "error"; mensaje: string };
type Formulario = { modo: "cerrado" } | { modo: "crear" } | { modo: "editar"; recurrente: Recurrente };

interface Props {
  cliente: ClienteApi;
  /** El mes en curso ("2026-12"), para decir si ya se ha creado este mes. */
  mes: string;
}

export function PantallaRecurrentes({ cliente, mes }: Props) {
  const [datos, setDatos] = useState<Datos>({ estado: "cargando" });
  const [recargas, setRecargas] = useState(0);
  const [formulario, setFormulario] = useState<Formulario>({ modo: "cerrado" });
  const [aBorrar, setABorrar] = useState<Recurrente | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [cambiando, setCambiando] = useState<string | null>(null);

  useEffect(() => {
    let vigente = true;
    listarRecurrentes(cliente).then(
      (recurrentes) => {
        if (vigente) setDatos({ estado: "lista", recurrentes });
      },
      (error: unknown) => {
        if (vigente) setDatos({ estado: "error", mensaje: mensajeDeErrorDeApi(error) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, recargas]);

  const recargar = () => {
    setRecargas((n) => n + 1);
  };

  async function decidirBorrado(confirmado: boolean) {
    const recurrente = aBorrar;
    setABorrar(null);
    if (!confirmado || recurrente === null) return;
    try {
      await eliminarRecurrente(cliente, recurrente);
      setAviso(`Borrado: ${recurrente.nombre}`);
    } catch (error) {
      setAviso(mensajeDeErrorDeApi(error));
    } finally {
      recargar();
    }
  }

  /** Pausar o reanudar: la misma edición (If-Match) con `activo` al revés. */
  async function alternarActivo(r: Recurrente) {
    if (cambiando !== null) return;
    setCambiando(r.id);
    setAviso(null);
    try {
      const guardado = await editarRecurrente(cliente, r, { ...datosDe(r), activo: !r.activo });
      setAviso(guardado.activo ? `Reanudado: ${r.nombre}` : `En pausa: ${r.nombre}`);
    } catch (error) {
      setAviso(mensajeDeErrorDeApi(error));
    } finally {
      setCambiando(null);
      recargar();
    }
  }

  const recurrentes = datos.estado === "lista" ? datos.recurrentes : [];
  const lleno = recurrentes.length >= MAXIMO;

  return (
    <section aria-labelledby="titulo-recurrentes" className="tarjeta">
      <h2 id="titulo-recurrentes">Recurrentes</h2>
      <p>
        Los movimientos que se repiten cada mes (el alquiler, la nómina…). Se crean solos a las 6:00 de su día, con su
        nombre como nota.
      </p>

      <p aria-live="polite" className="aviso-lista">
        {aviso}
      </p>

      {formulario.modo === "cerrado" && (
        <>
          <button
            type="button"
            disabled={lleno || datos.estado !== "lista"}
            onClick={() => {
              setAviso(null);
              setFormulario({ modo: "crear" });
            }}
          >
            Nuevo recurrente
          </button>
          {lleno && <p>Has llegado al máximo de {MAXIMO} recurrentes. Borra alguno para crear otro.</p>}
        </>
      )}

      {formulario.modo !== "cerrado" && (
        <FormularioRecurrente
          key={formulario.modo === "editar" ? formulario.recurrente.id : "nuevo"}
          cliente={cliente}
          {...(formulario.modo === "editar" ? { recurrente: formulario.recurrente } : {})}
          alGuardar={(guardado) => {
            setAviso(`Guardado: ${guardado.nombre}`);
            setFormulario({ modo: "cerrado" });
            recargar();
          }}
          alCancelar={() => {
            setFormulario({ modo: "cerrado" });
          }}
          alConflicto={recargar}
        />
      )}

      {datos.estado === "cargando" && <p>Cargando…</p>}
      {datos.estado === "error" && (
        <p role="alert" className="error">
          {datos.mensaje}
        </p>
      )}
      {datos.estado === "lista" && recurrentes.length === 0 && <p>Aún no tienes ninguno.</p>}
      {recurrentes.length > 0 && (
        <ul className="movimientos">
          {recurrentes.map((r) => (
            <li key={r.id} className={[r.tipo === "INGRESO" ? "ingreso" : "", r.activo ? "" : "en-pausa"].join(" ").trim() || undefined}>
              <span className="fecha">Día {r.diaDelMes}</span>
              <span className="categoria">
                {r.nombre}
                {!r.activo && (
                  <>
                    {" "}
                    <span className="marca">En pausa</span>
                  </>
                )}
              </span>
              <span className="importe">
                {r.tipo === "INGRESO" ? "+" : "−"}
                {formatearImporte(r.importeCentimos)}
              </span>
              <span className="detalle">
                {nombreDe(r.categoria)} · {nombreDe(r.metodoPago)}
                {r.activo && ` · ${estadoEnTexto(r, mes)}`}
              </span>
              <span className="acciones">
                <button
                  type="button"
                  className="secundario"
                  aria-label={`Editar ${r.nombre}`}
                  onClick={() => {
                    setAviso(null);
                    setFormulario({ modo: "editar", recurrente: r });
                  }}
                >
                  Editar
                </button>
                <button
                  type="button"
                  className="secundario"
                  aria-label={`${r.activo ? "Pausar" : "Reanudar"} ${r.nombre}`}
                  disabled={cambiando !== null}
                  onClick={() => void alternarActivo(r)}
                >
                  {r.activo ? "Pausar" : "Reanudar"}
                </button>
                <button
                  type="button"
                  className="secundario"
                  aria-label={`Borrar ${r.nombre}`}
                  onClick={() => {
                    setABorrar(r);
                  }}
                >
                  Borrar
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      <DialogoConfirmacion
        abierto={aBorrar !== null}
        titulo="¿Borrar este recurrente?"
        detalle={aBorrar && `${aBorrar.nombre}. Los movimientos que ya creó no cambian.`}
        accion="Borrar"
        alDecidir={(confirmado) => void decidirBorrado(confirmado)}
      />
    </section>
  );
}

/** Solo de los activos: uno en pausa ya lleva su marca junto al nombre. */
function estadoEnTexto(r: Recurrente, mes: string): string {
  if (r.ultimoMesGenerado === mes) return `ya creado en ${nombreDelMes(mes)}`;
  return "pendiente este mes";
}
