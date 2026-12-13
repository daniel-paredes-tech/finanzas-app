// Formulario rápido para registrar un gasto o un ingreso (docs/producto.md, 2).
//
// El importe va primero y con teclado numérico con coma (inputmode="decimal"); lo demás llega
// con valores por defecto (hoy, el último método usado, variable) para que baste con escribir
// el importe y pulsar Registrar. Si viene de una plantilla sin importe, llega relleno con ella
// y la transacción lleva origen PLANTILLA (ADR 0005). Si viene de un ticket, llega relleno con lo
// que leyó la IA (el comercio, como nota) y la transacción lleva origen TICKET y **el id del
// ticket** como id: confirmarlo dos veces (o desde dos dispositivos) da 409 y no duplica (ADR 0024).

import { type SubmitEvent, useId, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi } from "../api/errores";
import { erroresPorCampo, mensajeDeErrorDeApi } from "../api/mensajes";
import type { Plantilla } from "../api/plantillas";
import type { Ticket } from "../api/tickets";
import { registrar, type Transaccion, type TransaccionNueva } from "../api/transacciones";
import {
  type Categoria,
  categoriasDe,
  etiquetaDelMetodo,
  type MetodoPago,
  METODOS_PAGO,
  type NaturalezaGasto,
  NATURALEZAS,
  type Tipo,
} from "../dominio/catalogos";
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

interface Props {
  cliente: ClienteApi;
  hoy: string;
  metodoPorDefecto: MetodoPago;
  /** Si viene de una plantilla sin importe: relleno con ella. */
  plantilla?: Plantilla | null;
  /** Si viene de un ticket: relleno con sus datos leídos (los que haya). */
  ticket?: Ticket | null;
  alRegistrar: (transaccion: Transaccion) => void;
  /** Ha fallado: quizá sí se guardó (p. ej. un 409 en curso), así que se recarga la lista. */
  alFallar?: () => void;
  alCancelar?: () => void;
}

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

function valoresIniciales(hoy: string, metodo: MetodoPago, plantilla?: Plantilla | null, ticket?: Ticket | null): Valores {
  if (ticket) {
    const leidos = ticket.datosExtraidos ?? {};
    return {
      importe: leidos.importeCentimos == null ? "" : importeParaEditar(leidos.importeCentimos),
      tipo: "GASTO",
      categoria: leidos.categoria ?? "ALIMENTACION",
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
    categoria: plantilla?.categoria ?? "ALIMENTACION",
    metodoPago: plantilla?.metodoPago ?? metodoParaTipo(plantilla?.tipo ?? "GASTO", metodo),
    naturalezaGasto: plantilla?.naturalezaGasto ?? "VARIABLE",
    fecha: hoy,
    etiquetas: plantilla?.etiquetas.join(", ") ?? "",
    nota: "",
  };
}

export function FormularioRapido({ cliente, hoy, metodoPorDefecto, plantilla, ticket, alRegistrar, alFallar, alCancelar }: Props) {
  const ids = useId();
  const [valores, setValores] = useState(() => valoresIniciales(hoy, metodoPorDefecto, plantilla, ticket));
  const [errores, setErrores] = useState<Partial<Record<keyof Valores, string>>>({});
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null);
  // Un método elegido a mano se respeta al cambiar de tipo; si no, se propone el del tipo.
  const [metodoElegido, setMetodoElegido] = useState(plantilla?.metodoPago != null || ticket?.datosExtraidos?.metodoPago != null);
  const { enviar, enviando } = useEnvioIdempotente<Transaccion>();

  function cambiar<K extends keyof Valores>(campo: K, valor: Valores[K]) {
    setValores((actuales) => {
      const nuevos = { ...actuales, [campo]: valor };
      // Al cambiar de tipo, la categoría tiene que ser del tipo nuevo.
      if (campo === "tipo" && !categoriasDe(nuevos.tipo).some((c) => c.valor === nuevos.categoria)) {
        nuevos.categoria = categoriasDe(nuevos.tipo)[0]?.valor ?? nuevos.categoria;
      }
      if (campo === "tipo" && !metodoElegido) {
        nuevos.metodoPago = metodoParaTipo(nuevos.tipo, metodoPorDefecto);
      }
      return nuevos;
    });
    setErrores((actuales) => ({ ...actuales, [campo]: undefined }));
  }

  async function registrarMovimiento(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    const importe = leerImporte(valores.importe);
    if (!importe.ok) {
      setErrores({ importe: importe.mensaje });
      return;
    }
    setErrorGeneral(null);
    setErrores({});
    const datos = { ...valores };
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
      const porCampo = erroresPorCampo(error);
      const colocados: Partial<Record<keyof Valores, string>> = {};
      for (const [campo, mensaje] of porCampo) {
        const destino = CAMPOS_API[campo];
        if (destino) colocados[destino] = mensaje;
      }
      setErrores(colocados);
      setErrorGeneral(mensajeDeErrorDeApi(error));
      alFallar?.();
    }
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
      <h2 id={id("titulo")}>{ticket ? "Revisar el ticket" : plantilla ? `Registrar: ${plantilla.nombre}` : "Nuevo movimiento"}</h2>

      <label htmlFor={id("importe")}>Importe (€)</label>
      <input
        id={id("importe")}
        name="importe"
        type="text"
        inputMode="decimal"
        autoComplete="off"
        enterKeyHint="done"
        placeholder="0,00"
        // Viniendo de una plantilla sin importe, el cursor va directo al importe.
        autoFocus={plantilla != null || ticket != null}
        value={valores.importe}
        onChange={(e) => {
          cambiar("importe", e.target.value);
        }}
        aria-invalid={errores.importe ? true : undefined}
        aria-describedby={descripcion("importe")}
        required
      />
      {mensaje("importe")}

      <fieldset>
        <legend>Tipo</legend>
        {(["GASTO", "INGRESO"] as const).map((tipo) => (
          <label key={tipo} className="opcion">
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

      <label htmlFor={id("categoria")}>Categoría</label>
      <select
        id={id("categoria")}
        value={valores.categoria}
        onChange={(e) => {
          cambiar("categoria", e.target.value as Categoria);
        }}
        aria-describedby={descripcion("categoria")}
      >
        {categoriasDe(valores.tipo).map((c) => (
          <option key={c.valor} value={c.valor}>
            {c.nombre}
          </option>
        ))}
      </select>
      {mensaje("categoria")}

      <label htmlFor={id("metodo")}>{etiquetaDelMetodo(valores.tipo)}</label>
      <select
        id={id("metodo")}
        value={valores.metodoPago}
        onChange={(e) => {
          setMetodoElegido(true);
          cambiar("metodoPago", e.target.value as MetodoPago);
        }}
      >
        {METODOS_PAGO.map((m) => (
          <option key={m.valor} value={m.valor}>
            {m.nombre}
          </option>
        ))}
      </select>

      {valores.tipo === "GASTO" && (
        <fieldset>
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

      <label htmlFor={id("fecha")}>Fecha</label>
      <input
        id={id("fecha")}
        type="date"
        value={valores.fecha}
        onChange={(e) => {
          cambiar("fecha", e.target.value);
        }}
        aria-describedby={descripcion("fecha")}
        required
      />
      {mensaje("fecha")}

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

      <div className="acciones">
        <button type="submit" disabled={enviando}>
          {enviando ? "Registrando…" : "Registrar"}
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
