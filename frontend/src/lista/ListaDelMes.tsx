// La lista del mes, de la más reciente a la más antigua, con filtros por etiqueta y método de
// pago (docs/api.md). Borrar pide confirmación con un <dialog> nativo (Modern Web Guidance: el
// navegador da el foco, Esc, el fondo inerte y devolver el foco al cerrar).
//
// El texto de las personas (nota, etiquetas) se pinta siempre como texto: React lo escapa, y
// ESLint prohíbe dangerouslySetInnerHTML (revisión de seguridad de la etapa 2, R8).

import { type SubmitEvent, useEffect, useRef, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi } from "../api/errores";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { eliminar, type FiltrosDelMes, type ListaDeTransacciones, listarMes, type Transaccion } from "../api/transacciones";
import { type MetodoPago, METODOS_PAGO, nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { fechaCorta, mesAnterior, mesSiguiente, nombreDelMes } from "../fechas";

interface Props {
  cliente: ClienteApi;
  mesInicial: string;
  /** Cambia cuando se registra o se deshace algo fuera: hay que recargar. */
  version?: number;
}

// Cada resultado recuerda de qué consulta es: si no es de la actual, la lista está cargando.
// (Así no hace falta poner "cargando" dentro del efecto, que pintaría dos veces.)
type Resultado = { consulta: string } & ({ estado: "lista"; lista: ListaDeTransacciones } | { estado: "error"; mensaje: string });

/** Solo los filtros con valor: sin etiqueta o sin método, no se mandan a la API. */
function filtrosDe(etiqueta: string | undefined, metodoPago: MetodoPago | undefined): FiltrosDelMes {
  return {
    ...(etiqueta !== undefined && { etiqueta }),
    ...(metodoPago !== undefined && { metodoPago }),
  };
}

export function ListaDelMes({ cliente, mesInicial, version = 0 }: Props) {
  const [mes, setMes] = useState(mesInicial);
  const [filtros, setFiltros] = useState<FiltrosDelMes>({});
  const [etiquetaEscrita, setEtiquetaEscrita] = useState("");
  const [recargas, setRecargas] = useState(0);
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const [aBorrar, setABorrar] = useState<Transaccion | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const dialogo = useRef<HTMLDialogElement>(null);

  const consulta = JSON.stringify([mes, filtros, version, recargas]);
  const datos = resultado?.consulta === consulta ? resultado : { estado: "cargando" as const };

  useEffect(() => {
    let vigente = true;
    listarMes(cliente, mes, filtros).then(
      (lista) => {
        if (vigente) setResultado({ consulta, estado: "lista", lista });
      },
      (error: unknown) => {
        if (!vigente) return;
        const etiquetaMal = error instanceof ErrorDeApi && error.tipo === "validacion" && filtros.etiqueta !== undefined;
        setResultado({
          consulta,
          estado: "error",
          mensaje: etiquetaMal ? "La etiqueta del filtro no es válida." : mensajeDeErrorDeApi(error),
        });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, mes, filtros, consulta]);

  // El diálogo se abre con showModal() (modal de verdad), no con el atributo open.
  useEffect(() => {
    if (aBorrar !== null && dialogo.current?.open === false) {
      dialogo.current.showModal();
    }
  }, [aBorrar]);

  function filtrar(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    const etiqueta = etiquetaEscrita.trim();
    setFiltros((actuales) => filtrosDe(etiqueta === "" ? undefined : etiqueta, actuales.metodoPago));
  }

  function cambiarMetodo(valor: string) {
    setFiltros((actuales) => filtrosDe(actuales.etiqueta, valor === "" ? undefined : (valor as MetodoPago)));
  }

  async function alCerrarDialogo() {
    const decision = dialogo.current?.returnValue ?? "";
    if (dialogo.current) dialogo.current.returnValue = ""; // Esc no pone valor: que no quede el anterior
    const transaccion = aBorrar;
    setABorrar(null);
    if (decision !== "borrar" || transaccion === null) return;
    try {
      await eliminar(cliente, transaccion);
      setAviso(`Borrado: ${nombreDe(transaccion.categoria)} ${formatearImporte(transaccion.importeCentimos)}`);
    } catch (error) {
      setAviso(mensajeDeErrorDeApi(error));
    } finally {
      setRecargas((n) => n + 1); // tanto si se borró como si cambió en otro dispositivo
    }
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
        <form aria-label="Filtrar movimientos" onSubmit={filtrar} className="filtros">
          <label htmlFor="filtro-etiqueta">Etiqueta</label>
          <input
            id="filtro-etiqueta"
            type="search"
            autoComplete="off"
            autoCapitalize="none"
            enterKeyHint="search"
            value={etiquetaEscrita}
            onChange={(e) => { setEtiquetaEscrita(e.target.value); }}
          />
          <label htmlFor="filtro-metodo">Método de pago</label>
          <select id="filtro-metodo" value={filtros.metodoPago ?? ""} onChange={(e) => { cambiarMetodo(e.target.value); }}>
            <option value="">Todos</option>
            {METODOS_PAGO.map((m) => (
              <option key={m.valor} value={m.valor}>
                {m.nombre}
              </option>
            ))}
          </select>
          <button type="submit">Filtrar</button>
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
          {datos.lista.transacciones.length === 0 ? (
            <p>No hay movimientos {filtros.etiqueta !== undefined || filtros.metodoPago !== undefined ? "con estos filtros" : "este mes"}.</p>
          ) : (
            <ul className="movimientos">
              {datos.lista.transacciones.map((t) => (
                <li key={t.id} className={t.tipo === "INGRESO" ? "ingreso" : "gasto"}>
                  <span className="fecha">{fechaCorta(t.fecha)}</span>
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
                  <button
                    type="button"
                    className="secundario"
                    aria-label={`Borrar ${nombreDe(t.categoria)} ${formatearImporte(t.importeCentimos)} del ${fechaCorta(t.fecha)}`}
                    onClick={() => { setABorrar(t); }}
                  >
                    Borrar
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}

      <dialog ref={dialogo} aria-labelledby="titulo-borrar" onClose={() => void alCerrarDialogo()}>
        <h1 id="titulo-borrar">¿Borrar este movimiento?</h1>
        {aBorrar && (
          <p>
            {nombreDe(aBorrar.categoria)} · {formatearImporte(aBorrar.importeCentimos)} · {fechaCorta(aBorrar.fecha)}
          </p>
        )}
        <div className="acciones">
          {/* El foco empieza en la acción segura (Modern Web Guidance). */}
          <button type="button" className="secundario" autoFocus onClick={() => dialogo.current?.close("cancelar")}>
            Cancelar
          </button>
          <button type="button" onClick={() => dialogo.current?.close("borrar")}>
            Borrar
          </button>
        </div>
      </dialog>
    </section>
  );
}
