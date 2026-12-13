// Crear o editar un recurrente (ADR 0023): los datos de una transacción sin fecha, más su nombre
// (será la nota de cada movimiento), el día del mes y si está activo. Importe y método son
// obligatorios: nadie está delante cuando se crea cada mes. Las etiquetas van en cada movimiento.
//
// Crear es idempotente (useEnvioIdempotente); editar usa If-Match con la versión leída.

import { type SubmitEvent, useId, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi } from "../api/errores";
import { erroresPorCampo, mensajeDeErrorDeApi } from "../api/mensajes";
import { crearRecurrente, type DatosRecurrente, editarRecurrente, type Recurrente } from "../api/recurrentes";
import { useEnvioIdempotente } from "../comun/useEnvioIdempotente";
import {
  type Categoria,
  categoriasDe,
  etiquetaDelMetodo,
  type MetodoPago,
  METODO_INGRESO_POR_DEFECTO,
  METODOS_PAGO,
  type NaturalezaGasto,
  NATURALEZAS,
  type Tipo,
} from "../dominio/catalogos";
import { importeParaEditar, leerImporte } from "../dominio/dinero";
import { leerEtiquetas } from "../dominio/etiquetas";

interface Valores {
  nombre: string;
  importe: string;
  tipo: Tipo;
  categoria: Categoria;
  metodoPago: MetodoPago;
  naturalezaGasto: NaturalezaGasto;
  diaDelMes: string;
  activo: boolean;
  etiquetas: string;
}

type Errores = Partial<Record<keyof Valores, string>>;

interface Props {
  cliente: ClienteApi;
  /** El recurrente que se edita, o nada para crear uno. */
  recurrente?: Recurrente;
  alGuardar: (recurrente: Recurrente) => void;
  alCancelar: () => void;
  /** Ha cambiado en otro dispositivo (412): hay que recargar la lista. */
  alConflicto?: () => void;
}

const CAMPOS_API: Record<string, keyof Valores> = {
  nombre: "nombre",
  importeCentimos: "importe",
  tipo: "tipo",
  categoria: "categoria",
  metodoPago: "metodoPago",
  naturalezaGasto: "naturalezaGasto",
  diaDelMes: "diaDelMes",
  activo: "activo",
  etiquetas: "etiquetas",
};

function iniciales(recurrente: Recurrente | undefined): Valores {
  return {
    nombre: recurrente?.nombre ?? "",
    importe: recurrente === undefined ? "" : importeParaEditar(recurrente.importeCentimos),
    tipo: recurrente?.tipo ?? "GASTO",
    categoria: (recurrente?.categoria ?? "VIVIENDA") as Categoria,
    metodoPago: recurrente?.metodoPago ?? METODO_INGRESO_POR_DEFECTO,
    naturalezaGasto: recurrente?.naturalezaGasto ?? "FIJO",
    diaDelMes: recurrente === undefined ? "1" : String(recurrente.diaDelMes),
    activo: recurrente?.activo ?? true,
    etiquetas: recurrente?.etiquetas.join(", ") ?? "",
  };
}

/** "5" → 5; fuera de 1 a 31, o con algo que no sea un número entero, null. */
export function leerDiaDelMes(texto: string): number | null {
  if (!/^\d{1,2}$/.test(texto.trim())) return null;
  const dia = Number(texto.trim());
  return dia >= 1 && dia <= 31 ? dia : null;
}

export function FormularioRecurrente({ cliente, recurrente, alGuardar, alCancelar, alConflicto }: Props) {
  const ids = useId();
  const [valores, setValores] = useState(() => iniciales(recurrente));
  const [errores, setErrores] = useState<Errores>({});
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const { enviar, enviando: creando } = useEnvioIdempotente<Recurrente>();
  const enviando = creando || editando;

  function cambiar<K extends keyof Valores>(campo: K, valor: Valores[K]) {
    setValores((actuales) => {
      const nuevos = { ...actuales, [campo]: valor };
      if (campo === "tipo" && !categoriasDe(nuevos.tipo).some((c) => c.valor === nuevos.categoria)) {
        nuevos.categoria = categoriasDe(nuevos.tipo)[0]?.valor ?? nuevos.categoria;
      }
      return nuevos;
    });
    setErrores((actuales) => ({ ...actuales, [campo]: undefined }));
  }

  /** Los datos para la API, o los errores de lo que se puede comprobar aquí. */
  function leer(): { datos: DatosRecurrente } | { errores: Errores } {
    const encontrados: Errores = {};
    const importe = leerImporte(valores.importe);
    if (!importe.ok) encontrados.importe = importe.mensaje;
    if (valores.nombre.trim() === "") encontrados.nombre = "Ponle un nombre (será la nota de cada movimiento).";
    const dia = leerDiaDelMes(valores.diaDelMes);
    if (dia === null) encontrados.diaDelMes = "Un día del 1 al 31.";
    if (!importe.ok || dia === null || Object.keys(encontrados).length > 0) return { errores: encontrados };
    return {
      datos: {
        nombre: valores.nombre,
        tipo: valores.tipo,
        importeCentimos: importe.centimos,
        categoria: valores.categoria,
        metodoPago: valores.metodoPago,
        naturalezaGasto: valores.tipo === "GASTO" ? valores.naturalezaGasto : null,
        diaDelMes: dia,
        activo: valores.activo,
        etiquetas: leerEtiquetas(valores.etiquetas),
      },
    };
  }

  async function guardar(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (enviando) return;
    const leido = leer();
    if ("errores" in leido) {
      setErrores(leido.errores);
      return;
    }
    setErrores({});
    setErrorGeneral(null);
    try {
      let guardado: Recurrente;
      if (recurrente === undefined) {
        guardado = await enviar((id, clave) => crearRecurrente(cliente, { ...leido.datos, id }, clave));
      } else {
        setEditando(true);
        try {
          guardado = await editarRecurrente(cliente, recurrente, leido.datos);
        } finally {
          setEditando(false);
        }
      }
      alGuardar(guardado);
    } catch (error) {
      const colocados: Errores = {};
      for (const [campo, mensaje] of erroresPorCampo(error)) {
        const destino = CAMPOS_API[campo];
        if (destino) colocados[destino] = mensaje;
      }
      setErrores(colocados);
      setErrorGeneral(mensajeDeErrorDeApi(error));
      if (error instanceof ErrorDeApi && error.status === 412) alConflicto?.();
    }
  }

  const id = (campo: string) => `${ids}-${campo}`;
  const descripcion = (campo: keyof Valores, ayuda?: string) =>
    [errores[campo] ? id(`${campo}-error`) : undefined, ayuda].filter(Boolean).join(" ") || undefined;
  const mensaje = (campo: keyof Valores) =>
    errores[campo] && (
      <span id={id(`${campo}-error`)} className="error">
        {errores[campo]}
      </span>
    );

  return (
    <form aria-labelledby={id("titulo")} onSubmit={(e) => void guardar(e)} noValidate>
      <h2 id={id("titulo")}>{recurrente ? `Editar «${recurrente.nombre}»` : "Nuevo recurrente"}</h2>

      <label htmlFor={id("nombre")}>Nombre</label>
      <input
        id={id("nombre")}
        type="text"
        maxLength={40}
        autoComplete="off"
        autoFocus
        enterKeyHint="next"
        value={valores.nombre}
        onChange={(e) => {
          cambiar("nombre", e.target.value);
        }}
        aria-invalid={errores.nombre ? true : undefined}
        aria-describedby={descripcion("nombre")}
        required
      />
      {mensaje("nombre")}

      <label htmlFor={id("importe")}>Importe (€)</label>
      <input
        id={id("importe")}
        type="text"
        inputMode="decimal"
        autoComplete="off"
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

      <label htmlFor={id("dia")}>Día del mes</label>
      <input
        id={id("dia")}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        maxLength={2}
        value={valores.diaDelMes}
        onChange={(e) => {
          cambiar("diaDelMes", e.target.value);
        }}
        aria-invalid={errores.diaDelMes ? true : undefined}
        aria-describedby={descripcion("diaDelMes", id("dia-ayuda"))}
        required
      />
      <span id={id("dia-ayuda")} className="ayuda">
        Del 1 al 31. En los meses más cortos, se crea el último día. Se crea a las 6:00; si ese día de este mes ya ha
        pasado, empieza el mes que viene.
      </span>
      {mensaje("diaDelMes")}

      <label htmlFor={id("etiquetas")}>Etiquetas (separadas por comas)</label>
      <input
        id={id("etiquetas")}
        type="text"
        autoComplete="off"
        autoCapitalize="none"
        value={valores.etiquetas}
        onChange={(e) => {
          cambiar("etiquetas", e.target.value);
        }}
        aria-invalid={errores.etiquetas ? true : undefined}
        aria-describedby={descripcion("etiquetas")}
      />
      {mensaje("etiquetas")}

      <label className="opcion">
        <input
          type="checkbox"
          checked={valores.activo}
          onChange={(e) => {
            cambiar("activo", e.target.checked);
          }}
        />
        Activo (si no, queda en pausa y no se crea)
      </label>

      <div className="acciones">
        <button type="submit" disabled={enviando}>
          {enviando ? "Guardando…" : "Guardar"}
        </button>
        <button type="button" className="secundario" onClick={alCancelar}>
          Cancelar
        </button>
      </div>
      {errorGeneral !== null && (
        <p role="alert" className="error">
          {errorGeneral}
        </p>
      )}
    </form>
  );
}
