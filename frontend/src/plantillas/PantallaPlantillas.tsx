// Gestión de plantillas: listar, crear, editar y borrar (ADR 0012). Como mucho 30 por persona:
// al llegar, se explica y no se ofrece crear otra.

import { useEffect, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { eliminarPlantilla, listarPlantillas, type Plantilla } from "../api/plantillas";
import { DialogoConfirmacion } from "../comun/DialogoConfirmacion";
import { nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { FormularioPlantilla } from "./FormularioPlantilla";

const MAXIMO = 30;

type Datos = { estado: "cargando" } | { estado: "lista"; plantillas: Plantilla[] } | { estado: "error"; mensaje: string };
type Formulario = { modo: "cerrado" } | { modo: "crear" } | { modo: "editar"; plantilla: Plantilla };

interface Props {
  cliente: ClienteApi;
}

export function PantallaPlantillas({ cliente }: Props) {
  const [datos, setDatos] = useState<Datos>({ estado: "cargando" });
  const [recargas, setRecargas] = useState(0);
  const [formulario, setFormulario] = useState<Formulario>({ modo: "cerrado" });
  const [aBorrar, setABorrar] = useState<Plantilla | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  useEffect(() => {
    let vigente = true;
    listarPlantillas(cliente).then(
      (plantillas) => {
        if (vigente) setDatos({ estado: "lista", plantillas });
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
    const plantilla = aBorrar;
    setABorrar(null);
    if (!confirmado || plantilla === null) return;
    try {
      await eliminarPlantilla(cliente, plantilla);
      setAviso(`Borrada: ${plantilla.nombre}`);
    } catch (error) {
      setAviso(mensajeDeErrorDeApi(error));
    } finally {
      recargar();
    }
  }

  const plantillas = datos.estado === "lista" ? datos.plantillas : [];
  const llena = plantillas.length >= MAXIMO;
  const siguienteOrden = plantillas.reduce((mayor, p) => Math.max(mayor, p.orden + 1), 0);

  return (
    <section aria-labelledby="titulo-gestion" className="tarjeta">
      <h2 id="titulo-gestion">Plantillas</h2>
      <p>Los movimientos que repites: aparecen como botones en «Inicio» para registrarlos con un toque.</p>

      <p aria-live="polite" className="aviso-lista">
        {aviso}
      </p>

      {formulario.modo === "cerrado" && (
        <>
          <button
            type="button"
            disabled={llena || datos.estado !== "lista"}
            onClick={() => {
              setAviso(null);
              setFormulario({ modo: "crear" });
            }}
          >
            Nueva plantilla
          </button>
          {llena && <p>Has llegado al máximo de {MAXIMO} plantillas. Borra alguna para crear otra.</p>}
        </>
      )}

      {formulario.modo !== "cerrado" && (
        <FormularioPlantilla
          // Crear y editar cada plantilla son formularios distintos.
          key={formulario.modo === "editar" ? formulario.plantilla.id : "nueva"}
          cliente={cliente}
          {...(formulario.modo === "editar" ? { plantilla: formulario.plantilla } : { ordenSugerido: siguienteOrden })}
          alGuardar={(guardada) => {
            setAviso(`Guardada: ${guardada.nombre}`);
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
      {datos.estado === "lista" && plantillas.length === 0 && <p>Aún no tienes ninguna.</p>}
      {plantillas.length > 0 && (
        <ul className="movimientos">
          {plantillas.map((p) => (
            <li key={p.id}>
              <span className="fecha">{p.orden}</span>
              <span className="categoria">{p.nombre}</span>
              <span className="importe">{p.importeCentimos === null ? "sin importe" : formatearImporte(p.importeCentimos)}</span>
              <span className="detalle">
                {nombreDe(p.categoria)} ·{" "}
                {p.metodoPago !== null ? nombreDe(p.metodoPago) : p.tipo === "GASTO" ? "último método usado" : "transferencia"}
                {p.etiquetas.map((e) => ` #${e}`).join("")}
                {p.usos !== undefined && ` · ${usosEnTexto(p.usos)}`}
              </span>
              <span className="acciones">
                <button
                  type="button"
                  className="secundario"
                  aria-label={`Editar ${p.nombre}`}
                  onClick={() => {
                    setAviso(null);
                    setFormulario({ modo: "editar", plantilla: p });
                  }}
                >
                  Editar
                </button>
                <button
                  type="button"
                  className="secundario"
                  aria-label={`Borrar ${p.nombre}`}
                  onClick={() => {
                    setABorrar(p);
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
        titulo="¿Borrar esta plantilla?"
        detalle={aBorrar && `${aBorrar.nombre}. Los movimientos ya registrados con ella no cambian.`}
        accion="Borrar"
        alDecidir={(confirmado) => void decidirBorrado(confirmado)}
      />
    </section>
  );
}

/** ADR 0018: se recalcula con los eventos, así que tarda unos segundos en reflejar un registro. */
function usosEnTexto(usos: number): string {
  if (usos === 0) return "sin usar todavía";
  return usos === 1 ? "usada 1 vez" : `usada ${String(usos)} veces`;
}
