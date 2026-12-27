// La lista del mes agrupada por día, de la más reciente a la más antigua, con filtros por categoría y método de
// pago. El método lo filtra la API; la categoría, la web, sobre el mes ya descargado (ADR 0043).
// Borrar pide confirmación (DialogoConfirmacion, un <dialog> nativo). Editar abre el
// formulario rápido en el sitio del movimiento (mejora 06).
//
// El texto de las personas (nota, etiquetas) se pinta siempre como texto: React lo escapa, y
// ESLint prohíbe dangerouslySetInnerHTML (revisión de seguridad de la etapa 2, R8).

import { Fragment, useEffect, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi } from "../api/errores";
import { DialogoConfirmacion } from "../comun/DialogoConfirmacion";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { eliminar, type ListaDeTransacciones, listarMes, type Transaccion } from "../api/transacciones";
import { type Categoria, CATEGORIAS_GASTO, CATEGORIAS_INGRESO, type MetodoPago, METODOS_PAGO, nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { fechaCorta, fechaLocal, mesAnterior, mesSiguiente, nombreDelMes, tituloDelDia } from "../fechas";
import { FormularioRapido } from "../registro/FormularioRapido";

interface Props {
  cliente: ClienteApi;
  mesInicial: string;
  /** Se inyecta (como en PantallaRegistro) para titular los días "Hoy" y "Ayer". */
  hoy: Date;
  /** Cambia cuando se registra o se deshace algo fuera: hay que recargar. */
  version?: number;
}

// Cada resultado recuerda de qué consulta es: si no es de la actual, la lista está cargando.
// (Así no hace falta poner "cargando" dentro del efecto, que pintaría dos veces.)
type Resultado = { consulta: string } & ({ estado: "lista"; lista: ListaDeTransacciones } | { estado: "error"; mensaje: string });

/**
 * Agrupa por día, del más reciente al más antiguo. Dentro de cada día se respeta el orden en que
 * los entrega la API (sort es estable y los grupos se crean en ese orden).
 */
function agruparPorDia(transacciones: Transaccion[]): [string, Transaccion[]][] {
  const grupos = new Map<string, Transaccion[]>();
  for (const t of transacciones) {
    const delDia = grupos.get(t.fecha);
    if (delDia === undefined) grupos.set(t.fecha, [t]);
    else delDia.push(t);
  }
  return [...grupos.entries()].sort(([a], [b]) => (a < b ? 1 : a > b ? -1 : 0));
}

export function ListaDelMes({ cliente, mesInicial, hoy, version = 0 }: Props) {
  const [mes, setMes] = useState(mesInicial);
  const [categoria, setCategoria] = useState<Categoria | "">("");
  const [metodoPago, setMetodoPago] = useState<MetodoPago | "">("");
  const [recargas, setRecargas] = useState(0);
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const [aBorrar, setABorrar] = useState<Transaccion | null>(null);
  const [editando, setEditando] = useState<Transaccion | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const consulta = JSON.stringify([mes, metodoPago, version, recargas]);
  const datos = resultado?.consulta === consulta ? resultado : { estado: "cargando" as const };
  const visibles =
    datos.estado === "lista" ? datos.lista.transacciones.filter((t) => categoria === "" || t.categoria === categoria) : [];

  useEffect(() => {
    let vigente = true;
    listarMes(cliente, mes, metodoPago === "" ? {} : { metodoPago }).then(
      (lista) => {
        if (vigente) setResultado({ consulta, estado: "lista", lista });
      },
      (error: unknown) => {
        if (!vigente) return;
        setResultado({ consulta, estado: "error", mensaje: mensajeDeErrorDeApi(error) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, mes, metodoPago, consulta]);

  async function decidirBorrado(confirmado: boolean) {
    const transaccion = aBorrar;
    setABorrar(null);
    if (!confirmado || transaccion === null) return;
    try {
      await eliminar(cliente, transaccion);
      setAviso(`Borrado: ${nombreDe(transaccion.categoria)} ${formatearImporte(transaccion.importeCentimos)}`);
    } catch (error) {
      setAviso(mensajeDeErrorDeApi(error));
    } finally {
      setRecargas((n) => n + 1); // tanto si se borró como si cambió en otro dispositivo
    }
  }

  function guardada(transaccion: Transaccion) {
    setEditando(null);
    setAviso(`Guardado: ${nombreDe(transaccion.categoria)} ${formatearImporte(transaccion.importeCentimos)}`);
    setRecargas((n) => n + 1); // si cambió de mes, sale de la lista
  }

  // Un 400 se queda en el formulario, campo a campo. Lo demás (412, 404, 409...) significa que la
  // lista no está al día: se cierra el formulario, se explica y se recarga.
  function fallo(error: unknown) {
    if (error instanceof ErrorDeApi && error.tipo === "validacion") return;
    setEditando(null);
    setAviso(mensajeDeErrorDeApi(error));
    setRecargas((n) => n + 1);
  }

  return (
    <section aria-labelledby="titulo-lista">
      <h2 id="titulo-lista">Movimientos de {nombreDelMes(mes)}</h2>

      <nav aria-label="Cambiar de mes" className="acciones">
        <button type="button" className="secundario" onClick={() => { setMes(mesAnterior(mes)); }}>
          ← Mes anterior
        </button>
        <button type="button" className="secundario" onClick={() => { setMes(mesSiguiente(mes)); }}>
          Mes siguiente →
        </button>
      </nav>

      <search>
        <form aria-label="Filtrar movimientos" className="filtros">
          <label htmlFor="filtro-categoria">Categoría</label>
          <select id="filtro-categoria" value={categoria} onChange={(e) => { setCategoria(e.target.value as Categoria | ""); }}>
            <option value="">Todas</option>
            <optgroup label="Gastos">
              {CATEGORIAS_GASTO.map((c) => (
                <option key={c.valor} value={c.valor}>
                  {c.nombre}
                </option>
              ))}
            </optgroup>
            <optgroup label="Ingresos">
              {CATEGORIAS_INGRESO.map((c) => (
                <option key={c.valor} value={c.valor}>
                  {c.nombre}
                </option>
              ))}
            </optgroup>
          </select>
          <label htmlFor="filtro-metodo">Método de pago</label>
          <select id="filtro-metodo" value={metodoPago} onChange={(e) => { setMetodoPago(e.target.value as MetodoPago | ""); }}>
            <option value="">Todos</option>
            {METODOS_PAGO.map((m) => (
              <option key={m.valor} value={m.valor}>
                {m.nombre}
              </option>
            ))}
          </select>
        </form>
      </search>

      <p aria-live="polite" className="aviso-lista">
        {aviso}
      </p>

      {datos.estado === "cargando" && <p>Cargando…</p>}
      {datos.estado === "error" && (
        <p role="alert" className="error">
          {datos.mensaje}
        </p>
      )}
      {datos.estado === "lista" && (
        <>
          {datos.lista.truncado && (
            <p className="nota-truncado">
              Este mes tiene más de 500 movimientos: solo se muestran los más recientes (y los filtros solo buscan entre ellos).
            </p>
          )}
          {visibles.length === 0 ? (
            <p>No hay movimientos {categoria !== "" || metodoPago !== "" ? "con estos filtros" : "este mes"}.</p>
          ) : (
            agruparPorDia(visibles).map(([fecha, delDia]) => (
              <Fragment key={fecha}>
                <h3 className="dia">{tituloDelDia(fecha, hoy)}</h3>
                <ul className="movimientos">
                  {delDia.map((t) =>
                    editando?.id === t.id ? (
                      <li key={t.id} className="editando">
                        <FormularioRapido
                          cliente={cliente}
                          hoy={fechaLocal(hoy)}
                          metodoPorDefecto={t.metodoPago}
                          transaccion={t}
                          alRegistrar={guardada}
                          alFallar={fallo}
                          alCancelar={() => { setEditando(null); }}
                        />
                      </li>
                    ) : (
                      <li key={t.id} className={t.tipo === "INGRESO" ? "ingreso" : "gasto"}>
                        <span className="inicial" aria-hidden="true">
                          {nombreDe(t.categoria).charAt(0)}
                        </span>
                        <span className="categoria">{nombreDe(t.categoria)}</span>
                        <span className="importe">
                          {t.tipo === "GASTO" ? "−" : "+"}
                          {formatearImporte(t.importeCentimos)}
                        </span>
                        <span className="detalle">
                          {nombreDe(t.metodoPago)}
                          {t.etiquetas.map((e) => ` #${e}`).join("")}
                        </span>
                        {t.nota !== null && <span className="nota">{t.nota}</span>}
                        <span className="acciones">
                          <button
                            type="button"
                            className="secundario"
                            aria-label={`Editar ${nombreDe(t.categoria)} ${formatearImporte(t.importeCentimos)} del ${fechaCorta(t.fecha)}`}
                            onClick={() => { setAviso(null); setEditando(t); }}
                          >
                            Editar
                          </button>
                          <button
                            type="button"
                            className="secundario"
                            aria-label={`Borrar ${nombreDe(t.categoria)} ${formatearImporte(t.importeCentimos)} del ${fechaCorta(t.fecha)}`}
                            onClick={() => { setABorrar(t); }}
                          >
                            Borrar
                          </button>
                        </span>
                      </li>
                    ),
                  )}
                </ul>
              </Fragment>
            ))
          )}
        </>
      )}

      <DialogoConfirmacion
        abierto={aBorrar !== null}
        titulo="¿Borrar este movimiento?"
        detalle={
          aBorrar && `${nombreDe(aBorrar.categoria)} · ${formatearImporte(aBorrar.importeCentimos)} · ${fechaCorta(aBorrar.fecha)}`
        }
        accion="Borrar"
        alDecidir={(confirmado) => void decidirBorrado(confirmado)}
      />
    </section>
  );
}
