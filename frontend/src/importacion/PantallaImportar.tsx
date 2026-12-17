// La pantalla "Importar" (ADR 0020): subir un extracto en CSV y ver su informe.
//
// 1. Pide a la API una presigned POST (gasta una de las 3 importaciones del día).
// 2. Sube el archivo directo a S3: no pasa por la API. Más de 1 MB se rechaza aquí, sin enviarlo.
// 3. Consulta la importación cada 2 s hasta que termina y muestra el informe: lo nuevo, lo que
//    ya estaba importado, las posibles duplicadas (se avisa, no se bloquea) y las filas con error.
//
// Las transacciones nuevas aparecen después, poco a poco (unas 4 por segundo): lo dice.

import { type SyntheticEvent, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { ErrorDeApi, esErrorDeRed } from "../api/errores";
import { nuevoUuid } from "../api/ids";
import {
  ErrorDeSubida,
  type Importacion,
  obtenerImportacion,
  pedirUrlDeSubida,
  subirArchivo,
  TAMANO_MAXIMO_BYTES,
  terminada,
} from "../api/importaciones";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { formatearImporte } from "../dominio/dinero";
import { fechaCorta } from "../fechas";

const ESPERA_ENTRE_CONSULTAS_MS = 2000;
const CONSULTAS_MAXIMAS = 90; // 3 minutos: 500 filas tardan unos 2

interface Props {
  cliente: ClienteApi;
  /** Para las pruebas: el fetch de la subida a S3 y la espera entre consultas. */
  hacerFetch?: typeof fetch;
  esperar?: (ms: number) => Promise<void>;
}

type Estado =
  | { tipo: "inicial" }
  | { tipo: "trabajando"; paso: string }
  | { tipo: "error"; mensaje: string }
  | { tipo: "terminada"; importacion: Importacion }
  | { tipo: "sigue"; id: string };

const esperarDeVerdad = (ms: number) => new Promise<void>((seguir) => setTimeout(seguir, ms));

function plural(n: number, singular: string, plural_: string): string {
  return `${String(n)} ${n === 1 ? singular : plural_}`;
}

export function PantallaImportar({ cliente, hacerFetch = fetch, esperar = esperarDeVerdad }: Props) {
  const [archivo, setArchivo] = useState<File | null>(null);
  const [estado, setEstado] = useState<Estado>({ tipo: "inicial" });
  const trabajando = estado.tipo === "trabajando";

  async function importar(evento: SyntheticEvent) {
    evento.preventDefault();
    if (archivo === null || trabajando) return;
    if (archivo.size > TAMANO_MAXIMO_BYTES) {
      setEstado({ tipo: "error", mensaje: "El archivo pasa de 1 MB. Divídelo en varios más pequeños." });
      return;
    }
    const id = nuevoUuid();
    try {
      setEstado({ tipo: "trabajando", paso: "Preparando la subida…" });
      const subida = await pedirUrlDeSubida(cliente, id, nuevoUuid());
      setEstado({ tipo: "trabajando", paso: "Subiendo el archivo…" });
      await subirArchivo(subida, archivo, hacerFetch);
      setEstado({ tipo: "trabajando", paso: "Procesando el extracto…" });
      for (let consulta = 0; consulta < CONSULTAS_MAXIMAS; consulta++) {
        const importacion = await obtenerImportacion(cliente, id);
        if (terminada(importacion)) {
          setEstado({ tipo: "terminada", importacion });
          return;
        }
        await esperar(ESPERA_ENTRE_CONSULTAS_MS);
      }
      setEstado({ tipo: "sigue", id });
    } catch (error) {
      setEstado({ tipo: "error", mensaje: mensajeDeError(error) });
    }
  }

  return (
    <section aria-labelledby="titulo-importar" className="tarjeta">
      <h2 id="titulo-importar">Importar un extracto</h2>
      <p>
        Un archivo CSV con una fila por movimiento, separado por punto y coma, como lo guarda Excel:
      </p>
      <pre className="ejemplo-csv">
        <code>{"fecha;concepto;importe;categoria\n28/11/2026;SUPERMERCADO EJEMPLO;-23,40;Alimentación\n30/11/2026;NÓMINA;1.850,00;"}</code>
      </pre>
      <ul className="ayuda">
        <li>Fecha como 28/11/2026. Importe en euros con coma: negativo si es un gasto.</li>
        <li>La categoría es opcional (con su nombre, como en la web). Sin ella, «Otros».</li>
        <li>Hasta 500 filas y 1 MB, y 3 importaciones al día. Reimportar el mismo archivo no duplica nada.</li>
      </ul>
      <p>
        <a href="/ejemplo-importacion.csv" download>
          Descargar un ejemplo
        </a>
      </p>

      <form onSubmit={(e) => void importar(e)} className="formulario">
        <label htmlFor="archivo-csv">Archivo CSV</label>
        <input
          id="archivo-csv"
          type="file"
          accept=".csv,text/csv"
          disabled={trabajando}
          onChange={(e) => {
            setArchivo(e.target.files?.[0] ?? null);
            setEstado({ tipo: "inicial" });
          }}
        />
        <button type="submit" disabled={archivo === null || trabajando}>
          Importar
        </button>
      </form>

      {estado.tipo === "trabajando" && <p aria-live="polite">{estado.paso}</p>}
      {estado.tipo === "error" && (
        <p role="alert" className="error">
          {estado.mensaje}
        </p>
      )}
      {estado.tipo === "sigue" && (
        <p role="status">
          Está tardando más de lo normal. Mira dentro de unos minutos la lista del mes; si no aparece, vuelve a subir el
          archivo: lo que ya se haya importado no se duplica.
        </p>
      )}
      {estado.tipo === "terminada" && <Informe importacion={estado.importacion} />}
    </section>
  );
}

function mensajeDeError(error: unknown): string {
  if (error instanceof ErrorDeApi && error.tipo === "limite-alcanzado") {
    return "Ya has hecho las 3 importaciones de hoy. Vuelve a intentarlo mañana.";
  }
  if (error instanceof ErrorDeSubida) {
    return "No se ha podido subir el archivo. Vuelve a intentarlo (si pasa de 1 MB, divídelo).";
  }
  if (esErrorDeRed(error) || error instanceof ErrorDeApi) return mensajeDeErrorDeApi(error);
  return "Algo ha fallado. Vuelve a intentarlo.";
}

function Informe({ importacion }: { importacion: Importacion }) {
  if (importacion.estado === "RECHAZADA") {
    return (
      <p role="alert" className="error">
        No se ha importado nada: {importacion.motivoRechazo}
      </p>
    );
  }
  const { nuevas, yaImportadas, posiblesDuplicadas, errores } = importacion;
  return (
    <>
      <div role="status">
        <p>
          {plural(nuevas, "movimiento nuevo", "movimientos nuevos")}
          {yaImportadas > 0 && `. ${plural(yaImportadas, "ya estaba importado", "ya estaban importados")}`}.
        </p>
        {nuevas > 0 && <p className="ayuda">Aparecerán en la lista poco a poco, en uno o dos minutos.</p>}
      </div>

      {posiblesDuplicadas.length > 0 && (
        <>
          <h3 id="titulo-duplicados">Posibles duplicados</h3>
          <p className="ayuda">
            Tienen la misma fecha e importe que un movimiento que ya tenías. Se han importado igual: si
            es el mismo, borra uno de los dos.
          </p>
          <ul aria-labelledby="titulo-duplicados">
            {posiblesDuplicadas.map((p) => (
              <li key={p.fila}>
                Fila {p.fila}: {fechaCorta(p.fecha)} · {formatearImporte(p.importeCentimos)} · {p.concepto}
              </li>
            ))}
          </ul>
        </>
      )}

      {errores.length > 0 && (
        <>
          <h3 id="titulo-errores">Filas que no se han importado</h3>
          <ul aria-labelledby="titulo-errores">
            {errores.map((e) => (
              <li key={e.fila}>
                Fila {e.fila}: {e.motivo}
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
