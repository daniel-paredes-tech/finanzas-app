// La pantalla "Resumen" (ADR 0017): la tasa de ahorro del mes como cifra principal, ingresos,
// gastos, fijos y variables, los desgloses por categoría y por método de pago, y la evolución de
// los últimos 6 meses (con su tabla). En el mes en curso, la proyección a fin de mes y cuánto se
// puede gastar hoy; en cualquier mes, la comparativa con los anteriores (ADR 0021).
//
// Al pulsar una categoría se despliegan sus movimientos (mejora 07).
//
// El resumen se calcula con los eventos de transacciones: tarda unos segundos en reflejar un
// cambio. Por eso dice cuándo se calculó y tiene un botón para volver a leerlo.

import { useEffect, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import {
  type Comparativa,
  type Evolucion,
  obtenerComparativa,
  obtenerEvolucion,
  obtenerProyeccion,
  obtenerResumen,
  type Proyeccion,
  type ResumenDelMes,
} from "../api/informes";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { CATEGORIAS_INGRESO } from "../dominio/catalogos";
import { formatearImporte } from "../dominio/dinero";
import { mesAnterior, mesConAnio, mesSiguiente, nombreDelMes } from "../fechas";
import { AnilloTasa } from "./AnilloTasa";
import { BarrasOrdenadas, type Parte } from "./BarrasOrdenadas";
import { ComparativaDelMes } from "./ComparativaDelMes";
import { formatearTasa } from "./formato";
import { GraficoIngresosGastos } from "./GraficoIngresosGastos";
import { GraficoTasa } from "./GraficoTasa";
import { MovimientosDeCategoria } from "./MovimientosDeCategoria";
import { ProyeccionDelMes } from "./ProyeccionDelMes";

interface Props {
  cliente: ClienteApi;
  mesInicial: string;
  /** La fecha local de hoy ("2026-12-10"): la proyección solo se pide en su mes (ADR 0021). */
  hoy: string;
}

type Resultado = { consulta: string } & (
  | {
      estado: "listo";
      resumen: ResumenDelMes;
      evolucion: Evolucion;
      comparativa: Comparativa;
      proyeccion: Proyeccion | null;
    }
  | { estado: "error"; mensaje: string }
);

const INGRESOS = new Set<string>(CATEGORIAS_INGRESO.map((c) => c.valor));
const HORA = new Intl.DateTimeFormat("es-ES", { dateStyle: "short", timeStyle: "short" });

function partes(desglose: Record<string, number>, incluir: (codigo: string) => boolean): Parte[] {
  return Object.entries(desglose)
    .filter(([codigo]) => incluir(codigo))
    .map(([codigo, centimos]) => ({ codigo, centimos }));
}

export function PantallaResumen({ cliente, mesInicial, hoy }: Props) {
  const [mes, setMes] = useState(mesInicial);
  const [recargas, setRecargas] = useState(0);
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const [categoriaAbierta, setCategoriaAbierta] = useState<string | null>(null);

  const consulta = JSON.stringify([mes, recargas]);
  const datos = resultado?.consulta === consulta ? resultado : { estado: "cargando" as const };
  // Mientras recarga, se mantiene lo anterior (atenuado) en lugar de vaciar la pantalla.
  const mostrado = datos.estado === "cargando" && resultado?.estado === "listo" ? resultado : datos;

  useEffect(() => {
    let vigente = true;
    const enCurso = mes === hoy.slice(0, 7);
    Promise.all([
      obtenerResumen(cliente, mes),
      obtenerEvolucion(cliente, mes),
      obtenerComparativa(cliente, mes),
      enCurso ? obtenerProyeccion(cliente, hoy) : Promise.resolve(null),
    ]).then(
      ([resumen, evolucion, comparativa, proyeccion]) => {
        if (vigente) setResultado({ consulta, estado: "listo", resumen, evolucion, comparativa, proyeccion });
      },
      (error: unknown) => {
        if (vigente) setResultado({ consulta, estado: "error", mensaje: mensajeDeErrorDeApi(error) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, mes, hoy, consulta]);

  const desplegable = mostrado.estado === "listo" && {
    abierta: categoriaAbierta,
    alPulsar: (codigo: string) => { setCategoriaAbierta((actual) => (actual === codigo ? null : codigo)); },
    // La clave lo monta de nuevo al cambiar de mes o al actualizar: así vuelve a pedir los datos.
    detalle: (codigo: string) => (
      <MovimientosDeCategoria key={mostrado.consulta} cliente={cliente} mes={mostrado.resumen.mes} categoria={codigo} />
    ),
  };

  return (
    <section aria-labelledby="titulo-resumen" aria-busy={datos.estado === "cargando"}>
      <h2 id="titulo-resumen">Resumen de {nombreDelMes(mes)}</h2>

      <nav aria-label="Cambiar de mes" className="acciones">
        <button type="button" className="secundario" onClick={() => { setMes(mesAnterior(mes)); }}>
          ← Mes anterior
        </button>
        <button type="button" className="secundario" onClick={() => { setMes(mesSiguiente(mes)); }}>
          Mes siguiente →
        </button>
        <button type="button" className="secundario" onClick={() => { setRecargas((n) => n + 1); }}>
          Actualizar
        </button>
      </nav>

      {mostrado.estado === "cargando" && <p>Cargando…</p>}
      {mostrado.estado === "error" && (
        <p role="alert" className="error">
          {mostrado.mensaje}
        </p>
      )}
      {mostrado.estado === "listo" && (
        <div
          className={datos.estado === "cargando" ? "informe recargando" : "informe"}
          aria-busy={datos.estado === "cargando"}
        >
          <Cifras resumen={mostrado.resumen} />
          {mostrado.proyeccion !== null && <ProyeccionDelMes proyeccion={mostrado.proyeccion} />}

          <h3 id="titulo-gastos-categoria">Gastos por categoría</h3>
          <BarrasOrdenadas
            etiquetadaPor="titulo-gastos-categoria"
            partes={partes(mostrado.resumen.porCategoria, (c) => !INGRESOS.has(c))}
            vacio="Sin gastos este mes."
            {...(desplegable && { desplegable })}
          />

          <h3 id="titulo-metodo">Gastos por método de pago</h3>
          <BarrasOrdenadas
            etiquetadaPor="titulo-metodo"
            partes={partes(mostrado.resumen.porMetodoPago, () => true)}
            vacio="Sin gastos este mes."
          />

          <h3 id="titulo-ingresos-categoria">Ingresos por categoría</h3>
          <BarrasOrdenadas
            etiquetadaPor="titulo-ingresos-categoria"
            partes={partes(mostrado.resumen.porCategoria, (c) => INGRESOS.has(c))}
            vacio="Sin ingresos este mes."
            {...(desplegable && { desplegable })}
          />

          <ComparativaDelMes comparativa={mostrado.comparativa} />

          <Evolucion meses={mostrado.evolucion.meses} />
        </div>
      )}
    </section>
  );
}

function Cifras({ resumen }: { resumen: ResumenDelMes }) {
  const tasa = resumen.tasaAhorroPuntosBasicos;
  return (
    <>
      <div className="cifra-principal">
        <p className="cifra-etiqueta">Tasa de ahorro</p>
        {/* Sin ingresos, el anillo ya lo dice: aquí no se repite. */}
        <AnilloTasa puntosBasicos={tasa} />
        {tasa !== null && (
          <p className="ayuda">
            {tasa < 0
              ? "⚠ Este mes has gastado más de lo que has ingresado."
              : "De lo que has ingresado este mes, lo que no has gastado."}
          </p>
        )}
      </div>
      <dl className="cifras">
        <div>
          <dt>Ingresos</dt>
          <dd>{formatearImporte(resumen.ingresos)}</dd>
        </div>
        <div>
          <dt>Gastos</dt>
          <dd>{formatearImporte(resumen.gastos)}</dd>
        </div>
        <div>
          <dt>Fijos</dt>
          <dd>{formatearImporte(resumen.fijos)}</dd>
        </div>
        <div>
          <dt>Variables</dt>
          <dd>{formatearImporte(resumen.variables)}</dd>
        </div>
      </dl>
      <p className="ayuda">
        {resumen.numTransacciones === 1 ? "1 movimiento" : `${String(resumen.numTransacciones)} movimientos`}.{" "}
        {resumen.recalculadoEn === null
          ? "Aún no hay resumen de este mes."
          : `Calculado el ${HORA.format(new Date(resumen.recalculadoEn))}. Un movimiento nuevo tarda unos segundos en aparecer.`}
      </p>
    </>
  );
}

function Evolucion({ meses }: { meses: Evolucion["meses"] }) {
  return (
    <>
      <h3>Ingresos y gastos, últimos {meses.length} meses</h3>
      <GraficoIngresosGastos meses={meses} />
      <h3>Tasa de ahorro, últimos {meses.length} meses</h3>
      <GraficoTasa meses={meses} />
      <details className="tabla-datos">
        <summary>Ver los datos en una tabla</summary>
        <table>
          <caption>Evolución mes a mes</caption>
          <thead>
            <tr>
              <th scope="col">Mes</th>
              <th scope="col">Ingresos</th>
              <th scope="col">Gastos</th>
              <th scope="col">Tasa de ahorro</th>
            </tr>
          </thead>
          <tbody>
            {meses.map((m) => (
              <tr key={m.mes}>
                <th scope="row">{mesConAnio(m.mes)}</th>
                <td>{formatearImporte(m.ingresos)}</td>
                <td>{formatearImporte(m.gastos)}</td>
                <td>{formatearTasa(m.tasaAhorroPuntosBasicos)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}
