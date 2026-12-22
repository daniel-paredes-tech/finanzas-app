// Formulario rápido para registrar un gasto o un ingreso (docs/producto.md, 2; mejora 03, plan 4.4).
//
// El importe va primero, grande y con teclado numérico con coma (inputmode="decimal"); el tipo es
// un interruptor y la categoría y el método son chips. Lo demás (fecha, fijo o variable, etiquetas
// y nota) va dentro de un <details> con valores por defecto (hoy, variable), para que baste con
// escribir el importe y pulsar Registrar. Si viene de una plantilla sin importe, llega relleno con
// ella y la transacción lleva origen PLANTILLA (ADR 0005). Si viene de un ticket, llega relleno con
// lo que leyó la IA (el comercio, como nota) y la transacción lleva origen TICKET y **el id del
// ticket** como id: confirmarlo dos veces (o desde dos dispositivos) da 409 y no duplica (ADR 0024).
// Si recibe una `transaccion`, edita (mejora 06): PUT con If-Match y sin Idempotency-Key, porque el
// bloqueo optimista ya hace idempotente el PUT (ADR 0002 y 0009).

import { type SubmitEvent, useId, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi } from "../api/errores";
import { erroresPorCampo, mensajeDeErrorDeApi } from "../api/mensajes";
import type { Plantilla } from "../api/plantillas";
import type { Ticket } from "../api/tickets";
import { editar, registrar, type Transaccion, type TransaccionNueva } from "../api/transacciones";
import {
  type Categoria,
  categoriasDe,
  etiquetaDelMetodo,
  type MetodoPago,
  METODOS_PAGO,
  type NaturalezaGasto,
  NATURALEZAS,
  nombreDe,
  type Tipo,
} from "../dominio/catalogos";
import { categoriasFrecuentes as calcularFrecuentes } from "../dominio/categoriasFrecuentes";
import { importeParaEditar, leerImporte } from "../dominio/dinero";
import { metodoParaTipo } from "../dominio/desdePlantilla";
import { leerEtiquetas } from "../dominio/etiquetas";
import { useEnvioIdempotente } from "../comun/useEnvioIdempotente";

interface Valores {
  importe: string;
  tipo: Tipo;
  categoria: Categoria;
  metodoPago: MetodoPago;
  naturalezaGasto: NaturalezaGasto;
  fecha: string;
  etiquetas: string;
  nota: string;
}

export type CategoriasFrecuentes = Record<Tipo, Categoria[]>;

interface Props {
  cliente: ClienteApi;
  hoy: string;
  metodoPorDefecto: MetodoPago;
  /** Los chips de categoría de cada tipo; sin ellos (Tickets), las primeras del catálogo. */
  categoriasFrecuentes?: CategoriasFrecuentes;
  /** Si viene de una plantilla sin importe: relleno con ella. */
  plantilla?: Plantilla | null;
  /** Si viene de un ticket: relleno con sus datos leídos (los que haya). */
  ticket?: Ticket | null;
  /** Si viene de la lista: edita este movimiento en vez de registrar uno nuevo. */
  transaccion?: Transaccion | null;
  /** Registrada (o guardada, al editar). */
  alRegistrar: (transaccion: Transaccion) => void;
  /** Ha fallado: quizá sí se guardó (p. ej. un 409 en curso), así que se recarga la lista. */
  alFallar?: (error: unknown) => void;
  alCancelar?: () => void;
}

const CHIPS_DEL_CATALOGO: CategoriasFrecuentes = {
  GASTO: calcularFrecuentes([], "GASTO"),
  INGRESO: calcularFrecuentes([], "INGRESO"),
};

// Campos de la API → campos del formulario, para colocar cada error de validación (400).
const CAMPOS_API: Record<string, keyof Valores> = {
  importeCentimos: "importe",
  tipo: "tipo",
  categoria: "categoria",
  metodoPago: "metodoPago",
  naturalezaGasto: "naturalezaGasto",
  fecha: "fecha",
  etiquetas: "etiquetas",
  nota: "nota",
};

// Los campos que viven dentro del <details>: un error en ellos lo abre, o no se vería.
const CAMPOS_DENTRO: readonly (keyof Valores)[] = ["fecha", "naturalezaGasto", "etiquetas", "nota"];

type Errores = Partial<Record<keyof Valores, string>>;

function valoresIniciales(
  hoy: string,
  metodo: MetodoPago,
  chips: CategoriasFrecuentes,
  plantilla?: Plantilla | null,
  ticket?: Ticket | null,
  transaccion?: Transaccion | null,
): Valores {
  const primerChip = chips.GASTO[0] ?? "ALIMENTACION";
  if (transaccion) {
    return {
      importe: importeParaEditar(transaccion.importeCentimos),
      tipo: transaccion.tipo,
      categoria: transaccion.categoria,
      metodoPago: transaccion.metodoPago,
      naturalezaGasto: transaccion.naturalezaGasto ?? "VARIABLE",
      fecha: transaccion.fecha,
      etiquetas: transaccion.etiquetas.join(", "),
      nota: transaccion.nota ?? "",
    };
  }
  if (ticket) {
    const leidos = ticket.datosExtraidos ?? {};
    return {
      importe: leidos.importeCentimos == null ? "" : importeParaEditar(leidos.importeCentimos),
      tipo: "GASTO",
      categoria: leidos.categoria ?? primerChip,
      metodoPago: leidos.metodoPago ?? metodoParaTipo("GASTO", metodo),
      naturalezaGasto: "VARIABLE",
      fecha: leidos.fecha ?? hoy,
      etiquetas: "",
      nota: leidos.comercio ?? "",
    };
  }
  return {
    importe: plantilla?.importeCentimos == null ? "" : importeParaEditar(plantilla.importeCentimos),
    tipo: plantilla?.tipo ?? "GASTO",
    categoria: plantilla?.categoria ?? primerChip,
    metodoPago: plantilla?.metodoPago ?? metodoParaTipo(plantilla?.tipo ?? "GASTO", metodo),
    naturalezaGasto: plantilla?.naturalezaGasto ?? "VARIABLE",
    fecha: hoy,
    etiquetas: plantilla?.etiquetas.join(", ") ?? "",
    nota: "",
  };
}

/** Lo que hay dentro del <details>, sin abrirlo: "Hoy · Variable", "12/12 · Fijo · 2 etiquetas". */
function resumenDeDetalles(valores: Valores, hoy: string): string {
  const partes = [valores.fecha === hoy ? "Hoy" : valores.fecha === "" ? "Sin fecha" : `${valores.fecha.slice(8, 10)}/${valores.fecha.slice(5, 7)}`];
  if (valores.tipo === "GASTO") partes.push(nombreDe(valores.naturalezaGasto));
  const etiquetas = leerEtiquetas(valores.etiquetas).length;
  if (etiquetas > 0) partes.push(etiquetas === 1 ? "1 etiqueta" : `${String(etiquetas)} etiquetas`);
  return partes.join(" · ");
}

export function FormularioRapido({
  cliente,
  hoy,
  metodoPorDefecto,
  categoriasFrecuentes = CHIPS_DEL_CATALOGO,
  plantilla,
  ticket,
  transaccion,
  alRegistrar,
  alFallar,
  alCancelar,
}: Props) {
  const ids = useId();
  const [valores, setValores] = useState(() => valoresIniciales(hoy, metodoPorDefecto, categoriasFrecuentes, plantilla, ticket, transaccion));
  const [errores, setErrores] = useState<Errores>({});
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null);
  // Un método elegido a mano (o el del movimiento que se edita) se respeta al cambiar de tipo; si
  // no, se propone el del tipo.
  const [metodoElegido, setMetodoElegido] = useState(
    transaccion != null || plantilla?.metodoPago != null || ticket?.datosExtraidos?.metodoPago != null,
  );
  // Abierto al empezar si viene de un ticket (hay que revisar la fecha leída). Después se abre
  // cuando algo lo pide (fecha distinta de hoy, un error dentro) y la persona puede cerrarlo.
  const [abierto, setAbierto] = useState(ticket != null);
  const { enviar, enviando: registrando } = useEnvioIdempotente<Transaccion>();
  const [guardando, setGuardando] = useState(false);
  const enviando = registrando || guardando;

  const chips = categoriasFrecuentes[valores.tipo];
  const resto = categoriasDe(valores.tipo)
    .map((c) => c.valor)
    .filter((c) => !chips.includes(c));
  const otras = !chips.includes(valores.categoria);

  function cambiar<K extends keyof Valores>(campo: K, valor: Valores[K]) {
    setValores((actuales) => {
      const nuevos = { ...actuales, [campo]: valor };
      // Al cambiar de tipo, la categoría tiene que ser del tipo nuevo: el primer chip.
      if (campo === "tipo" && !categoriasDe(nuevos.tipo).some((c) => c.valor === nuevos.categoria)) {
        nuevos.categoria = categoriasFrecuentes[nuevos.tipo][0] ?? nuevos.categoria;
      }
      if (campo === "tipo" && !metodoElegido) {
        nuevos.metodoPago = metodoParaTipo(nuevos.tipo, metodoPorDefecto);
      }
      return nuevos;
    });
    setErrores((actuales) => ({ ...actuales, [campo]: undefined }));
  }

  function mostrarErrores(nuevos: Errores) {
    setErrores(nuevos);
    if (CAMPOS_DENTRO.some((campo) => nuevos[campo] !== undefined)) setAbierto(true);
  }

  async function registrarMovimiento(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    const importe = leerImporte(valores.importe);
    if (!importe.ok) {
      mostrarErrores({ importe: importe.mensaje });
      return;
    }
    setErrorGeneral(null);
    setErrores({});
    const datos = { ...valores };
    if (transaccion) {
      await guardarCambios(transaccion, datos, importe.centimos);
      return;
    }
    try {
      const creada = await enviar((idNuevo, clave) => {
        const nueva: TransaccionNueva = {
          // ADR 0024: la transacción de un ticket lleva el id del ticket.
          id: ticket ? ticket.id : idNuevo,
          fecha: datos.fecha,
          tipo: datos.tipo,
          importeCentimos: importe.centimos,
          categoria: datos.categoria,
          metodoPago: datos.metodoPago,
          naturalezaGasto: datos.tipo === "GASTO" ? datos.naturalezaGasto : null,
          etiquetas: leerEtiquetas(datos.etiquetas),
          nota: datos.nota.trim() === "" ? null : datos.nota,
          ...(plantilla ? { origen: "PLANTILLA" as const, origenId: plantilla.id } : {}),
          ...(ticket ? { origen: "TICKET" as const, origenId: ticket.id } : {}),
        };
        return registrar(cliente, nueva, clave);
      });
      // Listo para el siguiente: se conservan tipo, categoría, método y fecha.
      setValores((actuales) => ({ ...actuales, importe: "", etiquetas: "", nota: "" }));
      alRegistrar(creada);
    } catch (error) {
      // Un 409 "conflicto" con un id del cliente casi siempre es nuestro intento anterior, que sí
      // se guardó: se trata como un éxito (sin los datos, para no registrarlo otra vez) y la lista
      // lo enseñará (revisión de arquitectura de la etapa 4).
      if (error instanceof ErrorDeApi && error.tipo === "conflicto") {
        setValores((actuales) => ({ ...actuales, importe: "", etiquetas: "", nota: "" }));
      }
      explicarFallo(error);
    }
  }

  async function guardarCambios(original: Transaccion, datos: Valores, importeCentimos: number) {
    if (enviando) return;
    setGuardando(true);
    try {
      const guardada = await editar(cliente, original, {
        fecha: datos.fecha,
        tipo: datos.tipo,
        importeCentimos,
        categoria: datos.categoria,
        metodoPago: datos.metodoPago,
        naturalezaGasto: datos.tipo === "GASTO" ? datos.naturalezaGasto : null,
        etiquetas: leerEtiquetas(datos.etiquetas),
        nota: datos.nota.trim() === "" ? null : datos.nota,
      });
      alRegistrar(guardada);
    } catch (error) {
      explicarFallo(error);
    } finally {
      setGuardando(false);
    }
  }

  function explicarFallo(error: unknown) {
    const colocados: Errores = {};
    for (const [campo, mensaje] of erroresPorCampo(error)) {
      const destino = CAMPOS_API[campo];
      if (destino) colocados[destino] = mensaje;
    }
    mostrarErrores(colocados);
    setErrorGeneral(mensajeDeErrorDeApi(error));
    alFallar?.(error);
  }

  const id = (campo: string) => `${ids}-${campo}`;
  const descripcion = (campo: keyof Valores) => (errores[campo] ? id(`${campo}-error`) : undefined);
  const mensaje = (campo: keyof Valores) =>
    errores[campo] && (
      <span id={id(`${campo}-error`)} className="error">
        {errores[campo]}
      </span>
    );

  return (
    <form aria-labelledby={id("titulo")} onSubmit={(e) => void registrarMovimiento(e)} noValidate>
      <h2 id={id("titulo")}>{transaccion ? "Editar movimiento" : ticket ? "Revisar el ticket" : plantilla ? `Registrar: ${plantilla.nombre}` : "Nuevo movimiento"}</h2>

      <label htmlFor={id("importe")}>Importe (€)</label>
      <input
        id={id("importe")}
        name="importe"
        className="importe-grande"
        type="text"
        inputMode="decimal"
        autoComplete="off"
        enterKeyHint="done"
        placeholder="0,00"
        // Viniendo de una plantilla sin importe, el cursor va directo al importe.
        autoFocus={plantilla != null || ticket != null || transaccion != null}
        value={valores.importe}
        onChange={(e) => {
          cambiar("importe", e.target.value);
        }}
        aria-invalid={errores.importe ? true : undefined}
        aria-describedby={descripcion("importe")}
        required
      />
      {mensaje("importe")}

      <fieldset className="interruptor">
        <legend>Tipo</legend>
        {(["GASTO", "INGRESO"] as const).map((tipo) => (
          <label key={tipo}>
            <input
              type="radio"
              name={id("tipo")}
              value={tipo}
              checked={valores.tipo === tipo}
              onChange={() => {
                cambiar("tipo", tipo);
              }}
            />
            {tipo === "GASTO" ? "Gasto" : "Ingreso"}
          </label>
        ))}
      </fieldset>

      <fieldset className="chips" aria-describedby={descripcion("categoria")}>
        <legend>Categoría</legend>
        {chips.map((categoria) => (
          <label key={categoria}>
            <input
              type="radio"
              name={id("categoria")}
              value={categoria}
              checked={valores.categoria === categoria}
              onChange={() => {
                cambiar("categoria", categoria);
              }}
            />
            {nombreDe(categoria)}
          </label>
        ))}
        {resto.length > 0 && (
          <label>
            <input
              type="radio"
              name={id("categoria")}
              value="OTRAS"
              checked={otras}
              onChange={() => {
                const primera = resto[0];
                if (primera) cambiar("categoria", primera);
              }}
            />
            Otras…
          </label>
        )}
      </fieldset>
      {otras && (
        <>
          <label htmlFor={id("otra-categoria")}>Otra categoría</label>
          <select
            id={id("otra-categoria")}
            value={valores.categoria}
            onChange={(e) => {
              cambiar("categoria", e.target.value as Categoria);
            }}
            aria-describedby={descripcion("categoria")}
          >
            {resto.map((categoria) => (
              <option key={categoria} value={categoria}>
                {nombreDe(categoria)}
              </option>
            ))}
          </select>
        </>
      )}
      {mensaje("categoria")}

      <fieldset className="chips" aria-describedby={descripcion("metodoPago")}>
        <legend>{etiquetaDelMetodo(valores.tipo)}</legend>
        {METODOS_PAGO.map((m) => (
          <label key={m.valor}>
            <input
              type="radio"
              name={id("metodo")}
              value={m.valor}
              checked={valores.metodoPago === m.valor}
              onChange={() => {
                setMetodoElegido(true);
                cambiar("metodoPago", m.valor);
              }}
            />
            {m.nombre}
          </label>
        ))}
      </fieldset>
      {mensaje("metodoPago")}

      <details
        open={abierto}
        onToggle={(e) => {
          setAbierto(e.currentTarget.open);
        }}
      >
        <summary>{resumenDeDetalles(valores, hoy)}</summary>

        <label htmlFor={id("fecha")}>Fecha</label>
        <input
          id={id("fecha")}
          type="date"
          value={valores.fecha}
          onChange={(e) => {
            cambiar("fecha", e.target.value);
            if (e.target.value !== hoy) setAbierto(true);
          }}
          aria-describedby={descripcion("fecha")}
          required
        />
        {mensaje("fecha")}

        {valores.tipo === "GASTO" && (
          <fieldset aria-describedby={descripcion("naturalezaGasto")}>
            <legend>Gasto</legend>
            {NATURALEZAS.map((n) => (
              <label key={n.valor} className="opcion">
                <input
                  type="radio"
                  name={id("naturaleza")}
                  value={n.valor}
                  checked={valores.naturalezaGasto === n.valor}
                  onChange={() => {
                    cambiar("naturalezaGasto", n.valor);
                  }}
                />
                {n.nombre}
              </label>
            ))}
          </fieldset>
        )}
        {mensaje("naturalezaGasto")}

        <label htmlFor={id("etiquetas")}>Etiquetas (separadas por comas)</label>
        <input
          id={id("etiquetas")}
          type="text"
          autoComplete="off"
          autoCapitalize="none"
          placeholder="viaje-lisboa, cena"
          value={valores.etiquetas}
          onChange={(e) => {
            cambiar("etiquetas", e.target.value);
          }}
          aria-invalid={errores.etiquetas ? true : undefined}
          aria-describedby={descripcion("etiquetas")}
        />
        {mensaje("etiquetas")}

        <label htmlFor={id("nota")}>Nota (opcional)</label>
        <input
          id={id("nota")}
          type="text"
          maxLength={500}
          value={valores.nota}
          onChange={(e) => {
            cambiar("nota", e.target.value);
          }}
          aria-describedby={descripcion("nota")}
        />
        {mensaje("nota")}
      </details>

      <div className="acciones">
        <button type="submit" disabled={enviando}>
          {transaccion ? (enviando ? "Guardando…" : "Guardar cambios") : enviando ? "Registrando…" : "Registrar"}
        </button>
        {alCancelar && (
          <button type="button" className="secundario" onClick={alCancelar}>
            Cancelar
          </button>
        )}
      </div>
      {errorGeneral !== null && (
        <p role="alert" className="error">
          {errorGeneral}
        </p>
      )}
    </form>
  );
}
