// Los movimientos de una categoría en un mes, dentro de Resumen (mejora 07): cuándo surgió cada
// gasto o ingreso. Solo consulta: editar y borrar están en la lista de Inicio.
//
// Pide el mes entero y filtra aquí, como la lista (ADR 0043). La nota se pinta como texto.

import { useEffect, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { type ListaDeTransacciones, listarMes } from "../api/transacciones";
import { nombreDe } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { diaMes } from "../fechas";

interface Props {
  cliente: ClienteApi;
  mes: string;
  categoria: string;
}

type Resultado = { estado: "cargando" } | { estado: "lista"; lista: ListaDeTransacciones } | { estado: "error"; mensaje: string };

export function MovimientosDeCategoria({ cliente, mes, categoria }: Props) {
  const [resultado, setResultado] = useState<Resultado>({ estado: "cargando" });

  useEffect(() => {
    let vigente = true;
    listarMes(cliente, mes).then(
      (lista) => {
        if (vigente) setResultado({ estado: "lista", lista });
      },
      (error: unknown) => {
        if (vigente) setResultado({ estado: "error", mensaje: mensajeDeErrorDeApi(error) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, mes]);

  if (resultado.estado === "cargando") return <p className="ayuda" role="status">Cargando…</p>;
  if (resultado.estado === "error") {
    return (
      <p role="alert" className="error">
        {resultado.mensaje}
      </p>
    );
  }
  const { transacciones, truncado } = resultado.lista;
  const suyos = transacciones.filter((t) => t.categoria === categoria); // la API ya los da del más reciente al más antiguo
  return (
    <>
      {truncado && <p className="nota-truncado">Este mes tiene más de 500 movimientos: puede faltar alguno de los más antiguos.</p>}
      {suyos.length === 0 ? (
        <p className="ayuda">No hay movimientos de {nombreDe(categoria)}. Si acabas de cambiar algo, pulsa Actualizar en unos segundos.</p>
      ) : (
        <ul className="barras-detalle" aria-label={`Movimientos de ${nombreDe(categoria)}`}>
          {suyos.map((t) => (
            <li key={t.id}>
              <time dateTime={t.fecha}>{diaMes(t.fecha)}</time>
              <span className="barras-detalle-texto">
                {nombreDe(t.metodoPago)}
                {t.nota !== null && ` · ${t.nota}`}
              </span>
              <span className="barras-valor">{formatearImporte(t.importeCentimos)}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
