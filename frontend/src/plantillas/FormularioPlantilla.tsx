// Crear o editar una plantilla (ADR 0012): los datos de una transacción sin fecha ni nota, más
// el nombre del botón y su orden. Importe y método son opcionales: sin importe, el toque abre
// el formulario rápido relleno; sin método, se usa el último método empleado.
//
// Crear es idempotente (id y clave preparados, useEnvioIdempotente); editar usa If-Match con la
// versión que se leyó (bloqueo optimista, CLAUDE.md 3.4).

import { type SubmitEvent, useId, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi } from "../api/errores";
import { erroresPorCampo, mensajeDeErrorDeApi } from "../api/mensajes";
import { crearPlantilla, type DatosPlantilla, editarPlantilla, type Plantilla } from "../api/plantillas";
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
import { leerEtiquetas } from "../dominio/etiquetas";
import { useEnvioIdempotente } from "../registro/useEnvioIdempotente";

interface Valores {
  nombre: string;
  importe: string;
  tipo: Tipo;
  categoria: Categoria;
  metodoPago: MetodoPago | "";
  naturalezaGasto: NaturalezaGasto;
  etiquetas: string;
  orden: string;
}

interface Props {
  cliente: ClienteApi;
  /** La plantilla que se edita, o nada para crear una. */
  plantilla?: Plantilla;
  /** El orden que se propone al crear (tras la última). */
  ordenSugerido?: number;
  alGuardar: (plantilla: Plantilla) => void;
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
  etiquetas: "etiquetas",
  orden: "orden",
};

function iniciales(plantilla: Plantilla | undefined, ordenSugerido: number): Valores {
  return {
    nombre: plantilla?.nombre ?? "",
    importe: plantilla?.importeCentimos == null ? "" : importeParaEditar(plantilla.importeCentimos),
    tipo: plantilla?.tipo ?? "GASTO",
    categoria: plantilla?.categoria ?? "ALIMENTACION",
    metodoPago: plantilla?.metodoPago ?? "",
    naturalezaGasto: plantilla?.naturalezaGasto ?? "VARIABLE",
    etiquetas: plantilla?.etiquetas.join(", ") ?? "",
    orden: String(plantilla?.orden ?? ordenSugerido),
  };
}

export function FormularioPlantilla({ cliente, plantilla, ordenSugerido = 0, alGuardar, alCancelar, alConflicto }: Props) {
  const ids = useId();
  const [valores, setValores] = useState(() => iniciales(plantilla, ordenSugerido));
  const [errores, setErrores] = useState<Partial<Record<keyof Valores, string>>>({});
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const { enviar, enviando: creando } = useEnvioIdempotente<Plantilla>();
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
  function leer(): { datos: DatosPlantilla } | { errores: Partial<Record<keyof Valores, string>> } {
    const encontrados: Partial<Record<keyof Valores, string>> = {};
    let importeCentimos: number | null = null;
    if (valores.importe.trim() !== "") {
      const leido = leerImporte(valores.importe);
      if (leido.ok) importeCentimos = leido.centimos;
      else encontrados.importe = leido.mensaje;
    }
    if (valores.nombre.trim() === "") encontrados.nombre = "Ponle un nombre (lo que verás en el botón).";
    const orden = Number(valores.orden);
    if (!/^\d{1,3}$/.test(valores.orden.trim())) encontrados.orden = "Un número de 0 a 999.";
    if (Object.keys(encontrados).length > 0) return { errores: encontrados };
    return {
      datos: {
        nombre: valores.nombre,
        tipo: valores.tipo,
        importeCentimos,
        categoria: valores.categoria,
        metodoPago: valores.metodoPago === "" ? null : valores.metodoPago,
        naturalezaGasto: valores.tipo === "GASTO" ? valores.naturalezaGasto : null,
        etiquetas: leerEtiquetas(valores.etiquetas),
        orden,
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
      let guardada: Plantilla;
      if (plantilla === undefined) {
        guardada = await enviar((id, clave) => crearPlantilla(cliente, { ...leido.datos, id }, clave));
      } else {
        setEditando(true);
        try {
          guardada = await editarPlantilla(cliente, plantilla, leido.datos);
        } finally {
          setEditando(false);
        }
      }
      alGuardar(guardada);
    } catch (error) {
      const colocados: Partial<Record<keyof Valores, string>> = {};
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
      <h2 id={id("titulo")}>{plantilla ? `Editar «${plantilla.nombre}»` : "Nueva plantilla"}</h2>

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

      <label htmlFor={id("importe")}>Importe (€, opcional)</label>
      <input
        id={id("importe")}
        type="text"
        inputMode="decimal"
        autoComplete="off"
        placeholder="Vacío: lo escribes al registrar"
        value={valores.importe}
        onChange={(e) => {
          cambiar("importe", e.target.value);
        }}
        aria-invalid={errores.importe ? true : undefined}
        aria-describedby={descripcion("importe")}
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
          cambiar("metodoPago", e.target.value as MetodoPago | "");
        }}
      >
        <option value="">{valores.tipo === "GASTO" ? "El último que uses" : "Transferencia (por defecto)"}</option>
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

      <label htmlFor={id("orden")}>Orden</label>
      <input
        id={id("orden")}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        value={valores.orden}
        onChange={(e) => {
          cambiar("orden", e.target.value);
        }}
        aria-invalid={errores.orden ? true : undefined}
        aria-describedby={descripcion("orden", id("orden-ayuda"))}
      />
      <span id={id("orden-ayuda")} className="ayuda">
        Las de número menor salen antes.
      </span>
      {mensaje("orden")}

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
