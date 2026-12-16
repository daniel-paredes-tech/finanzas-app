// Presupuestos (ADR 0022): un límite mensual por categoría de gasto y, junto a cada uno, lo
// gastado este mes (del resumen de informes). Al superarlo llega un email, uno por categoría y mes.
//
// Lo gastado se muestra con un <meter> (Modern Web Guidance: <progress> es para el avance de una
// tarea; un medidor acotado es <meter>), siempre acompañado del texto con las cifras. Con
// `optimum` bajo y `high` al 80 % del límite, el navegador lo colorea al acercarse.

import { type SubmitEvent, useEffect, useId, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi } from "../api/errores";
import { obtenerResumen } from "../api/informes";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import {
  cambiarLimite,
  type CategoriaGasto,
  crearPresupuesto,
  eliminarPresupuesto,
  listarPresupuestos,
  type Presupuesto,
} from "../api/presupuestos";
import { DialogoConfirmacion } from "../comun/DialogoConfirmacion";
import { CATEGORIAS_GASTO, nombreDe } from "../dominio/catalogos";
import { formatearImporte, importeParaEditar, leerImporte } from "../dominio/dinero";
import { nombreDelMes } from "../fechas";

type Datos =
  | { estado: "cargando" }
  | { estado: "listo"; presupuestos: Presupuesto[]; gastado: Partial<Record<string, number>> }
  | { estado: "error"; mensaje: string };

interface Props {
  cliente: ClienteApi;
  /** El mes en curso ("2026-12"): lo gastado es de este mes. */
  mes: string;
}

export function PantallaPresupuestos({ cliente, mes }: Props) {
  const [datos, setDatos] = useState<Datos>({ estado: "cargando" });
  const [recargas, setRecargas] = useState(0);
  const [editando, setEditando] = useState<CategoriaGasto | null>(null);
  const [aBorrar, setABorrar] = useState<Presupuesto | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  useEffect(() => {
    let vigente = true;
    Promise.all([listarPresupuestos(cliente), obtenerResumen(cliente, mes)]).then(
      ([presupuestos, resumen]) => {
        if (vigente) setDatos({ estado: "listo", presupuestos, gastado: resumen.porCategoria });
      },
      (error: unknown) => {
        if (vigente) setDatos({ estado: "error", mensaje: mensajeDeErrorDeApi(error) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, mes, recargas]);

  const recargar = () => {
    setRecargas((n) => n + 1);
  };

  async function decidirBorrado(confirmado: boolean) {
    const presupuesto = aBorrar;
    setABorrar(null);
    if (!confirmado || presupuesto === null) return;
    try {
      await eliminarPresupuesto(cliente, presupuesto);
      setAviso(`Borrado el presupuesto de ${nombreDe(presupuesto.categoria)}.`);
    } catch (error) {
      setAviso(mensajeDeErrorDeApi(error));
    } finally {
      recargar();
    }
  }

  const presupuestos = datos.estado === "listo" ? datos.presupuestos : [];
  const libres = CATEGORIAS_GASTO.filter((c) => !presupuestos.some((p) => p.categoria === c.valor));

  return (
    <section aria-labelledby="titulo-presupuestos" className="tarjeta">
      <h2 id="titulo-presupuestos">Presupuestos</h2>
      <p>
        Un límite al mes por categoría. Si lo superas, te llega un email (uno por categoría y mes). Lo gastado es de{" "}
        {nombreDelMes(mes)} y tarda unos segundos en reflejar un movimiento nuevo.
      </p>

      <p aria-live="polite" className="aviso-lista">
        {aviso}
      </p>

      {datos.estado === "cargando" && <p>Cargando…</p>}
      {datos.estado === "error" && (
        <p role="alert" className="error">
          {datos.mensaje}
        </p>
      )}
      {datos.estado === "listo" && presupuestos.length === 0 && <p>Aún no tienes ninguno.</p>}

      {datos.estado === "listo" && presupuestos.length > 0 && (
        <ul className="presupuestos">
          {presupuestos.map((p) => (
            <li key={p.categoria}>
              <FilaPresupuesto presupuesto={p} gastado={datos.gastado[p.categoria] ?? 0} />
              {editando === p.categoria ? (
                <FormularioLimite
                  titulo={`Nuevo límite de ${nombreDe(p.categoria)}`}
                  inicial={importeParaEditar(p.limiteMensualCentimos)}
                  guardar={(limite) => cambiarLimite(cliente, p, limite)}
                  alGuardar={() => {
                    setEditando(null);
                    setAviso(`Guardado el límite de ${nombreDe(p.categoria)}.`);
                    recargar();
                  }}
                  alCancelar={() => {
                    setEditando(null);
                  }}
                  alConflicto={recargar}
                />
              ) : (
                <span className="acciones">
                  <button
                    type="button"
                    className="secundario"
                    aria-label={`Cambiar el límite de ${nombreDe(p.categoria)}`}
                    onClick={() => {
                      setAviso(null);
                      setEditando(p.categoria);
                    }}
                  >
                    Cambiar
                  </button>
                  <button
                    type="button"
                    className="secundario"
                    aria-label={`Borrar el presupuesto de ${nombreDe(p.categoria)}`}
                    onClick={() => {
                      setABorrar(p);
                    }}
                  >
                    Borrar
                  </button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      {datos.estado === "listo" && libres.length > 0 && (
        <NuevoPresupuesto
          // Un formulario nuevo cada vez que cambian las categorías libres.
          key={libres.map((c) => c.valor).join()}
          libres={libres.map((c) => c.valor)}
          guardar={(categoria, limite) => crearPresupuesto(cliente, categoria, limite)}
          alGuardar={(creado) => {
            setAviso(`Creado el presupuesto de ${nombreDe(creado.categoria)}.`);
            recargar();
          }}
          alConflicto={recargar}
        />
      )}

      <DialogoConfirmacion
        abierto={aBorrar !== null}
        titulo="¿Borrar este presupuesto?"
        detalle={aBorrar && `${nombreDe(aBorrar.categoria)}: ${formatearImporte(aBorrar.limiteMensualCentimos)} al mes.`}
        accion="Borrar"
        alDecidir={(confirmado) => void decidirBorrado(confirmado)}
      />
    </section>
  );
}

function FilaPresupuesto({ presupuesto, gastado }: { presupuesto: Presupuesto; gastado: number }) {
  const idMedidor = useId();
  const limite = presupuesto.limiteMensualCentimos;
  const diferencia = limite - gastado;
  return (
    <>
      <label htmlFor={idMedidor} className="categoria">
        {nombreDe(presupuesto.categoria)}
      </label>
      <meter id={idMedidor} min={0} max={limite} low={limite * 0.6} high={limite * 0.8} optimum={0} value={Math.min(gastado, limite)} />
      <span className="detalle">
        {formatearImporte(gastado)} de {formatearImporte(limite)} ·{" "}
        {diferencia >= 0 ? (
          `quedan ${formatearImporte(diferencia)}`
        ) : (
          <strong className="error">te has pasado {formatearImporte(-diferencia)}</strong>
        )}
      </span>
    </>
  );
}

interface PropsNuevo {
  libres: readonly CategoriaGasto[];
  guardar: (categoria: CategoriaGasto, limite: number) => Promise<Presupuesto>;
  alGuardar: (creado: Presupuesto) => void;
  alConflicto: () => void;
}

function NuevoPresupuesto({ libres, guardar, alGuardar, alConflicto }: PropsNuevo) {
  const id = useId();
  const [categoria, setCategoria] = useState<CategoriaGasto>(libres[0] ?? "ALIMENTACION");
  return (
    <div className="nuevo-presupuesto">
      <h3>Nuevo presupuesto</h3>
      <label htmlFor={`${id}-categoria`}>Categoría</label>
      <select
        id={`${id}-categoria`}
        value={categoria}
        onChange={(e) => {
          setCategoria(e.target.value as CategoriaGasto);
        }}
      >
        {libres.map((c) => (
          <option key={c} value={c}>
            {nombreDe(c)}
          </option>
        ))}
      </select>
      <FormularioLimite
        titulo="Límite al mes"
        inicial=""
        guardar={(limite) => guardar(categoria, limite)}
        alGuardar={alGuardar}
        alConflicto={alConflicto}
      />
    </div>
  );
}

interface PropsLimite {
  titulo: string;
  inicial: string;
  guardar: (limite: number) => Promise<Presupuesto>;
  alGuardar: (guardado: Presupuesto) => void;
  alCancelar?: () => void;
  /** Ha cambiado en otro dispositivo (412): hay que recargar. */
  alConflicto: () => void;
}

/** Un importe y Guardar. Valida lo que puede aquí y coloca los errores de la API en el campo. */
function FormularioLimite({ titulo, inicial, guardar, alGuardar, alCancelar, alConflicto }: PropsLimite) {
  const id = useId();
  const [texto, setTexto] = useState(inicial);
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function enviar(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (enviando) return;
    const leido = leerImporte(texto);
    if (!leido.ok) {
      setError(leido.mensaje);
      return;
    }
    setError(null);
    setEnviando(true);
    try {
      alGuardar(await guardar(leido.centimos));
    } catch (fallo) {
      setError(mensajeDeErrorDeApi(fallo));
      if (fallo instanceof ErrorDeApi && fallo.status === 412) alConflicto();
    } finally {
      setEnviando(false);
    }
  }

  return (
    <form className="formulario-limite" aria-label={titulo} onSubmit={(e) => void enviar(e)} noValidate>
      <label htmlFor={`${id}-importe`}>{titulo} (€)</label>
      <input
        id={`${id}-importe`}
        type="text"
        inputMode="decimal"
        autoComplete="off"
        enterKeyHint="done"
        value={texto}
        onChange={(e) => {
          setTexto(e.target.value);
          setError(null);
        }}
        aria-invalid={error === null ? undefined : true}
        aria-describedby={error === null ? undefined : `${id}-error`}
        required
      />
      {error !== null && (
        <span id={`${id}-error`} className="error" role="alert">
          {error}
        </span>
      )}
      <span className="acciones">
        <button type="submit" disabled={enviando}>
          {enviando ? "Guardando…" : "Guardar"}
        </button>
        {alCancelar && (
          <button type="button" className="secundario" onClick={alCancelar}>
            Cancelar
          </button>
        )}
      </span>
    </form>
  );
}
