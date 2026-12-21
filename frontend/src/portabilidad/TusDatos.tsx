// "Tus datos" en Mi cuenta (mejora 05, ADR 0036): descargar todos los datos en un archivo y
// cargarlos en otra instalación de la app.
//
// Exportar: pide la exportación (id y Idempotency-Key preparados antes del primer intento), la
// consulta cada 2 s (como mucho 15 minutos) y, cuando está lista, enseña un enlace de descarga:
// navegación, no fetch. Si el enlace caducó, "Descargar" vuelve a consultar y trae uno nuevo.
// Importar: comprueba el tamaño en el navegador, pide la presigned POST, sube el ZIP directo a S3,
// espera a que se valide y enseña el resumen; tras confirmar en un diálogo, los resultados.
// Un 429 (3 al día) se explica sin reintento automático.

import { type MouseEvent, type SyntheticEvent, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { type Motivo, textosDeMotivos } from "./motivos";
import { ErrorDeApi, esErrorDeRed } from "../api/errores";
import { nuevoUuid } from "../api/ids";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import {
  confirmarImportacionDePortabilidad,
  type Exportacion,
  type ImportacionDePortabilidad,
  obtenerExportacion,
  obtenerImportacionDePortabilidad,
  pedirExportacion,
  pedirUrlDeSubidaDePortabilidad,
  TAMANO_MAXIMO_BYTES,
} from "../api/portabilidad";
import { ErrorDeSubida, subirArchivo } from "../api/subidaS3";
import { DialogoConfirmacion } from "../comun/DialogoConfirmacion";
import { useEnvioIdempotente } from "../comun/useEnvioIdempotente";

const ESPERA_ENTRE_CONSULTAS_MS = 2000;
const CONSULTAS_DE_EXPORTACION = 450; // 15 minutos
const CONSULTAS_DE_VALIDACION = 150; // 5 minutos
const CONSULTAS_DE_CARGA = 450;
const MAX_MOVIMIENTOS_IMPORTABLES = 5000;

interface Props {
  cliente: ClienteApi;
  /** Para las pruebas: el fetch de la subida a S3 y la espera entre consultas. */
  hacerFetch?: typeof fetch;
  esperar?: (ms: number) => Promise<void>;
}

type EstadoExportar =
  | { tipo: "inicial" }
  | { tipo: "preparando" }
  | { tipo: "lista"; exportacion: Exportacion }
  | { tipo: "tarda" }
  | { tipo: "error"; mensaje: string }
  | { tipo: "caducada" };

type EstadoImportar =
  | { tipo: "inicial" }
  | { tipo: "trabajando"; paso: string }
  | { tipo: "error"; mensaje: string }
  | { tipo: "borrador"; importacion: ImportacionDePortabilidad }
  | { tipo: "cargando"; importacion: ImportacionDePortabilidad | null }
  | { tipo: "terminada"; importacion: ImportacionDePortabilidad };

const esperarDeVerdad = (ms: number) =>
  new Promise<void>((seguir) => setTimeout(seguir, ms));

const EN_VALIDACION = new Set(["ESPERANDO_ARCHIVO", "VALIDANDO"]);
const TRAS_CONFIRMAR = new Set(["CONFIRMADA", "COMPLETADA", "INCOMPLETA"]);

export function TusDatos({
  cliente,
  hacerFetch = fetch,
  esperar = esperarDeVerdad,
}: Props) {
  return (
    <div>
      <h3 id="titulo-tus-datos">Tus datos</h3>
      <Exportar cliente={cliente} esperar={esperar} />
      <Importar cliente={cliente} hacerFetch={hacerFetch} esperar={esperar} />
    </div>
  );
}

function Exportar({
  cliente,
  esperar,
}: {
  cliente: ClienteApi;
  esperar: (ms: number) => Promise<void>;
}) {
  const [estado, setEstado] = useState<EstadoExportar>({ tipo: "inicial" });
  const [id, setId] = useState<string | null>(null);
  const { enviar, enviando } = useEnvioIdempotente<Exportacion>();
  const ocupado = enviando || estado.tipo === "preparando";

  async function exportar() {
    if (ocupado) return;
    setEstado({ tipo: "preparando" });
    try {
      const creada = await enviar((nuevo, clave) =>
        pedirExportacion(cliente, nuevo, clave),
      );
      setId(creada.id);
      for (let consulta = 0; consulta < CONSULTAS_DE_EXPORTACION; consulta++) {
        if (consulta > 0) await esperar(ESPERA_ENTRE_CONSULTAS_MS);
        const exportacion = await obtenerExportacion(cliente, creada.id);
        if (exportacion.estado !== "PREPARANDO") {
          setEstado(estadoDeExportacion(exportacion));
          return;
        }
      }
      setEstado({ tipo: "tarda" });
    } catch (error) {
      setEstado({
        tipo: "error",
        mensaje: mensajeDeError(error, "exportaciones"),
      });
    }
  }

  async function descargar(
    evento: MouseEvent<HTMLAnchorElement>,
    exportacion: Exportacion,
  ) {
    const caduca =
      exportacion.urlCaducaEn === null
        ? 0
        : Date.parse(exportacion.urlCaducaEn);
    if (caduca > Date.now() || id === null) return; // el enlace aún vale: navegación normal
    evento.preventDefault();
    try {
      setEstado(estadoDeExportacion(await obtenerExportacion(cliente, id)));
    } catch (error) {
      setEstado({
        tipo: "error",
        mensaje: mensajeDeError(error, "exportaciones"),
      });
    }
  }

  return (
    <section aria-labelledby="titulo-exportar">
      <h4 id="titulo-exportar">Descargar tus datos</h4>
      <p className="ayuda">
        Un archivo ZIP con tus movimientos, plantillas, presupuestos y
        recurrentes, para guardarlo o cargarlo en otra instalación de la app.
        Hasta 3 al día. No lo compartas: lleva toda tu información financiera.
      </p>
      <button type="button" onClick={() => void exportar()} disabled={ocupado}>
        Descargar mis datos
      </button>
      {(estado.tipo === "preparando" ||
        estado.tipo === "lista" ||
        estado.tipo === "tarda") && (
        <p role="status">
          <span>
            Preparando tu archivo…{estado.tipo === "lista" && " Listo."}
          </span>{" "}
          {estado.tipo === "lista" && (
            <span>Lleva {recuento(estado.exportacion.recuento)}.</span>
          )}
          {estado.tipo === "tarda" && (
            <span>
              Tu archivo tarda más de lo normal en prepararse. Vuelve a
              intentarlo dentro de un rato.
            </span>
          )}
        </p>
      )}
      {estado.tipo === "lista" &&
        (estado.exportacion.recuento?.transacciones ?? 0) >
          MAX_MOVIMIENTOS_IMPORTABLES && (
          <p>
            Tu archivo tiene más de 5.000 movimientos: sirve como copia, pero
            otra instalación de la app no podrá cargarlo (el máximo son 5.000
            por archivo).
          </p>
        )}
      {estado.tipo === "lista" && estado.exportacion.urlDescarga !== null && (
        <p>
          <a
            href={estado.exportacion.urlDescarga}
            onClick={(e) => void descargar(e, estado.exportacion)}
          >
            Descargar el archivo de tus datos
          </a>
        </p>
      )}
      {estado.tipo === "caducada" && (
        <p>El archivo ha caducado: pide otro con «Descargar mis datos».</p>
      )}
      {estado.tipo === "error" && (
        <p role="alert" className="error">
          {estado.mensaje}
        </p>
      )}
    </section>
  );
}

function estadoDeExportacion(exportacion: Exportacion): EstadoExportar {
  if (exportacion.estado === "LISTA") return { tipo: "lista", exportacion };
  if (exportacion.estado === "CADUCADA") return { tipo: "caducada" };
  if (exportacion.estado === "FALLIDA") {
    return {
      tipo: "error",
      mensaje: "No se ha podido preparar tu archivo. Vuelve a intentarlo.",
    };
  }
  return { tipo: "preparando" };
}

function Importar({ cliente, hacerFetch, esperar }: Required<Props>) {
  const [archivo, setArchivo] = useState<File | null>(null);
  const [estado, setEstado] = useState<EstadoImportar>({ tipo: "inicial" });
  const [preguntando, setPreguntando] = useState(false);
  const { enviar, enviando } = useEnvioIdempotente<ImportacionDePortabilidad>();
  const trabajando = estado.tipo === "trabajando" || estado.tipo === "cargando";

  async function revisar(evento: SyntheticEvent) {
    evento.preventDefault();
    if (archivo === null || trabajando) return;
    if (archivo.size > TAMANO_MAXIMO_BYTES) {
      setEstado({
        tipo: "error",
        mensaje:
          "El archivo pasa de 5 MB: no es un archivo de tus datos de la app.",
      });
      return;
    }
    const id = nuevoUuid();
    try {
      setEstado({ tipo: "trabajando", paso: "Preparando la subida…" });
      const subida = await pedirUrlDeSubidaDePortabilidad(
        cliente,
        id,
        nuevoUuid(),
      );
      setEstado({ tipo: "trabajando", paso: "Subiendo el archivo…" });
      await subirArchivo(subida, archivo, hacerFetch);
      setEstado({ tipo: "trabajando", paso: "Comprobando el archivo…" });
      for (let consulta = 0; consulta < CONSULTAS_DE_VALIDACION; consulta++) {
        if (consulta > 0) await esperar(ESPERA_ENTRE_CONSULTAS_MS);
        const importacion = await obtenerImportacionDePortabilidad(cliente, id);
        if (!EN_VALIDACION.has(importacion.estado)) {
          setEstado(
            importacion.estado === "BORRADOR"
              ? { tipo: "borrador", importacion }
              : { tipo: "terminada", importacion },
          );
          return;
        }
      }
      setEstado({
        tipo: "error",
        mensaje:
          "La comprobación está tardando demasiado. Vuelve a intentarlo.",
      });
    } catch (error) {
      setEstado({
        tipo: "error",
        mensaje: mensajeDeError(error, "importaciones"),
      });
    }
  }

  async function confirmar(id: string) {
    setEstado({ tipo: "cargando", importacion: null });
    try {
      await enviar((_, clave) =>
        confirmarImportacionDePortabilidad(cliente, id, clave),
      );
      for (let consulta = 0; consulta < CONSULTAS_DE_CARGA; consulta++) {
        if (consulta > 0) await esperar(ESPERA_ENTRE_CONSULTAS_MS);
        const importacion = await obtenerImportacionDePortabilidad(cliente, id);
        if (importacion.estado !== "CONFIRMADA") {
          setEstado({ tipo: "terminada", importacion });
          return;
        }
        setEstado({ tipo: "cargando", importacion });
      }
    } catch (error) {
      setEstado({
        tipo: "error",
        mensaje: mensajeDeError(error, "importaciones"),
      });
    }
  }

  function alDecidir(confirmado: boolean) {
    setPreguntando(false);
    if (confirmado && estado.tipo === "borrador" && !enviando)
      void confirmar(estado.importacion.id);
  }

  const importacion =
    estado.tipo === "terminada" || estado.tipo === "cargando"
      ? estado.importacion
      : null;
  const enCarga =
    estado.tipo === "cargando" ||
    (estado.tipo === "terminada" &&
      TRAS_CONFIRMAR.has(estado.importacion.estado));

  return (
    <section aria-labelledby="titulo-importar-datos">
      <h4 id="titulo-importar-datos">Cargar tus datos</h4>
      <p className="ayuda">
        El archivo que descargaste aquí o en otra instalación de la app (5 MB
        como mucho). Primero verás qué lleva; nada se carga hasta que lo
        confirmes.
      </p>
      <form onSubmit={(e) => void revisar(e)} className="formulario">
        <label htmlFor="archivo-tus-datos">Archivo ZIP de tus datos</label>
        <input
          id="archivo-tus-datos"
          type="file"
          accept=".zip,application/zip"
          disabled={trabajando}
          onChange={(e) => {
            setArchivo(e.target.files?.[0] ?? null);
            setEstado({ tipo: "inicial" });
          }}
        />
        <button type="submit" disabled={archivo === null || trabajando}>
          Revisar archivo
        </button>
      </form>

      {estado.tipo === "trabajando" && <p aria-live="polite">{estado.paso}</p>}
      {estado.tipo === "error" && (
        <p role="alert" className="error">
          {estado.mensaje}
        </p>
      )}
      {estado.tipo === "borrador" && (
        <>
          <Resumen importacion={estado.importacion} />
          <p>
            Si ya tienes alguno de estos datos, se conserva el tuyo. No se
            duplica nada.
          </p>
          <button
            type="button"
            disabled={enviando}
            onClick={() => {
              setPreguntando(true);
            }}
          >
            Importar estos datos
          </button>
          {preguntando && (
            <DialogoConfirmacion
              abierto
              titulo="¿Importar estos datos?"
              detalle="Se añadirán a tu cuenta. Lo que ya tengas no cambia."
              accion="Importar"
              alDecidir={alDecidir}
            />
          )}
        </>
      )}
      {estado.tipo === "terminada" &&
        estado.importacion.estado === "RECHAZADA" && (
          <p role="alert" className="error">
            No se ha importado nada: {estado.importacion.motivoRechazo}
          </p>
        )}
      {estado.tipo === "terminada" &&
        estado.importacion.estado === "CADUCADA" && (
          <p role="alert" className="error">
            Pasó el plazo para confirmar. Vuelve a revisar el archivo.
          </p>
        )}
      {enCarga && (
        <div role="status">
          {importacion === null || importacion.estado === "CONFIRMADA" ? (
            <p>Importando tus datos…</p>
          ) : null}
          {importacion?.estado === "COMPLETADA" && (
            <p>
              {faltaAlgunaParte(importacion)
                ? "Importación terminada con avisos."
                : "Importación terminada."}
            </p>
          )}
          {importacion !== null && <Resultados importacion={importacion} />}
          {importacion?.estado === "INCOMPLETA" && (
            <p>
              Algo no terminó; vuelve a importar el mismo archivo, no se
              duplicará nada.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

function Resumen({ importacion }: { importacion: ImportacionDePortabilidad }) {
  const resumen = importacion.resumen;
  if (resumen === null) return null;
  const desde = resumen.primeraFecha;
  const hasta = resumen.ultimaFecha;
  return (
    <>
      <p>El archivo lleva {recuento(resumen.recuento)}.</p>
      {TIPOS.map(([clave, singular, plural_]) => {
        const descartes = resumen.descartes[clave];
        if (descartes.noValidos === 0) return null;
        const verbo =
          descartes.noValidos === 1 ? "no se importará" : "no se importarán";
        return (
          <p key={clave}>
            {plural(descartes.noValidos, singular, plural_)} {verbo}:{" "}
            {textosDeMotivos(descartes.motivos)}.
          </p>
        );
      })}
      <p>
        {desde !== null && hasta !== null
          ? `Movimientos del ${fecha(desde)} al ${fecha(hasta)}, e`
          : "E"}
        xportado el {fecha(resumen.exportadoEn.slice(0, 10))}.
      </p>
    </>
  );
}

const TIPOS = [
  ["transacciones", "movimiento", "movimientos"],
  ["plantillas", "plantilla", "plantillas"],
  ["presupuestos", "presupuesto", "presupuestos"],
  ["recurrentes", "recurrente", "recurrentes"],
] as const;

/** Algún tipo no se ha podido leer: no es un éxito (D10, sin falso éxito). */
function faltaAlgunaParte(importacion: ImportacionDePortabilidad): boolean {
  const resultados = importacion.resultados;
  if (resultados === null) return false;
  return TIPOS.some(
    ([clave]) =>
      resultados[clave]?.motivos.includes("parte-no-encontrada") ?? false,
  );
}

function entreParentesis(motivos: readonly Motivo[]): string {
  const textos = textosDeMotivos(motivos);
  return textos === "" ? "" : ` (${textos})`;
}

function Resultados({
  importacion,
}: {
  importacion: ImportacionDePortabilidad;
}) {
  const resultados = importacion.resultados;
  if (resultados === null) return null;
  const { transacciones } = resultados;
  const partes = [
    ["Plantillas", "plantillas", resultados.plantillas],
    ["Presupuestos", "presupuestos", resultados.presupuestos],
    ["Recurrentes", "recurrentes", resultados.recurrentes],
  ] as const;
  const sinLeer = partes.filter(
    ([, , parte]) => parte?.motivos.includes("parte-no-encontrada") ?? false,
  );
  return (
    <>
      <ul>
        {transacciones !== null && (
          <li>
            Movimientos: {String(transacciones.pedidas)} pedidos y{" "}
            {String(transacciones.yaPedidas)} que ya se habían pedido antes.
            Aparecerán en la lista poco a poco.
            {transacciones.noImportadas > 0 &&
              ` ${String(transacciones.noImportadas)} no se han importado${entreParentesis(transacciones.motivos)}.`}
          </li>
        )}
        {partes.map(([nombre, , parte]) =>
          parte === null ? null : (
            <li key={nombre}>
              {nombre}: {plural(parte.nuevas, "nueva", "nuevas")},{" "}
              {String(parte.yaExistian)} ya las tenías,{" "}
              {String(parte.noImportadas)} no importadas
              {entreParentesis(parte.motivos)}.
            </li>
          ),
        )}
      </ul>
      {sinLeer.map(([, tipo]) => (
        <p key={tipo} role="alert" className="error">
          No se han podido cargar tus {tipo}. Vuelve a importar el mismo
          archivo: no se duplicará nada.
        </p>
      ))}
    </>
  );
}

function recuento(valor: Exportacion["recuento"]): string {
  if (valor === null) return "tus datos";
  return [
    plural(valor.transacciones, "movimiento", "movimientos"),
    plural(valor.plantillas, "plantilla", "plantillas"),
    plural(valor.presupuestos, "presupuesto", "presupuestos"),
    plural(valor.recurrentes, "recurrente", "recurrentes"),
  ].join(", ");
}

function plural(n: number, singular: string, plural_: string): string {
  return `${String(n)} ${n === 1 ? singular : plural_}`;
}

/** "2026-12-19" → "19/12/2026". */
function fecha(texto: string): string {
  return `${texto.slice(8, 10)}/${texto.slice(5, 7)}/${texto.slice(0, 4)}`;
}

function mensajeDeError(
  error: unknown,
  que: "exportaciones" | "importaciones",
): string {
  if (error instanceof ErrorDeApi && error.tipo === "cupo-agotado") {
    return `Ya has hecho las 3 ${que} de hoy. Vuelve a intentarlo mañana.`;
  }
  if (error instanceof ErrorDeSubida) {
    return "No se ha podido subir el archivo. Comprueba que es el ZIP que descargaste y vuelve a intentarlo.";
  }
  if (esErrorDeRed(error) || error instanceof ErrorDeApi)
    return mensajeDeErrorDeApi(error);
  return "Algo ha fallado. Vuelve a intentarlo.";
}
