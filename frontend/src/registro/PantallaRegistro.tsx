// Pantalla principal: el registro en 5 segundos (docs/producto.md, 2).
//
// Arriba, los botones de plantilla (un toque = movimiento registrado); debajo, el formulario
// rápido; y el aviso con Deshacer tras cada registro. La lista del mes la recibe como hijo
// (`lista`) para no saber cómo se pinta: solo le avisa de que hay cambios (`version`).

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";

import type { ClienteApi } from "../api/cliente";
import { mensajeDeErrorDeApi } from "../api/mensajes";
import { listarPlantillas, type Plantilla } from "../api/plantillas";
import { eliminar, listarMes, registrar, type Transaccion } from "../api/transacciones";
import { nombreDe } from "../dominio/catalogos";
import { categoriasFrecuentes } from "../dominio/categoriasFrecuentes";
import { METODO_INICIAL, transaccionDesdePlantilla, ultimoMetodoUsado } from "../dominio/desdePlantilla";
import { formatearImporte } from "../dominio/dinero";
import { fechaLocal, mesLocal } from "../fechas";
import { type Aviso, AvisoRegistro } from "./AvisoRegistro";
import { BotonPlantilla } from "./BotonPlantilla";
import { type CategoriasFrecuentes, FormularioRapido } from "./FormularioRapido";

interface Props {
  cliente: ClienteApi;
  hoy: Date;
  /** La lista del mes; recibe `version`, que cambia tras cada registro o deshacer. */
  lista?: (version: number) => ReactNode;
}

type Plantillas = { estado: "cargando" } | { estado: "listas"; plantillas: Plantilla[] } | { estado: "error"; mensaje: string };

export function PantallaRegistro({ cliente, hoy, lista }: Props) {
  const [plantillas, setPlantillas] = useState<Plantillas>({ estado: "cargando" });
  const [metodoPorDefecto, setMetodoPorDefecto] = useState(METODO_INICIAL);
  const [frecuentes, setFrecuentes] = useState<CategoriasFrecuentes | null>(null);
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const [desdePlantilla, setDesdePlantilla] = useState<Plantilla | null>(null);
  const [version, setVersion] = useState(0);
  const numeroDeAviso = useRef(0);
  const fechaHoy = fechaLocal(hoy);
  const mesActual = mesLocal(hoy);

  useEffect(() => {
    let vigente = true;
    Promise.all([listarPlantillas(cliente), listarMes(cliente, mesActual)]).then(
      ([cargadas, delMes]) => {
        if (!vigente) return;
        setPlantillas({ estado: "listas", plantillas: cargadas });
        setMetodoPorDefecto(ultimoMetodoUsado(delMes.transacciones));
        // Una vez por carga: tras registrar o deshacer no se recalculan (nada se mueve bajo el dedo).
        setFrecuentes({
          GASTO: categoriasFrecuentes(delMes.transacciones, "GASTO"),
          INGRESO: categoriasFrecuentes(delMes.transacciones, "INGRESO"),
        });
      },
      (error: unknown) => {
        if (vigente) setPlantillas({ estado: "error", mensaje: mensajeDeErrorDeApi(error) });
      },
    );
    return () => {
      vigente = false;
    };
  }, [cliente, mesActual]);

  const avisar = useCallback((nuevo: Omit<Aviso, "numero">) => {
    numeroDeAviso.current += 1;
    setAviso({ ...nuevo, numero: numeroDeAviso.current });
  }, []);

  const registrado = useCallback(
    (transaccion: Transaccion, nombre: string) => {
      setMetodoPorDefecto(transaccion.metodoPago);
      setVersion((v) => v + 1);
      avisar({
        tipo: "exito",
        texto: `Registrado: ${nombre} ${formatearImporte(transaccion.importeCentimos)}`,
        deshacer: async () => {
          try {
            await eliminar(cliente, transaccion);
            avisar({ tipo: "exito", texto: `Deshecho: ${nombre} ${formatearImporte(transaccion.importeCentimos)}` });
          } catch (error) {
            avisar({ tipo: "error", texto: mensajeDeErrorDeApi(error) });
          } finally {
            setVersion((v) => v + 1);
          }
        },
      });
    },
    [avisar, cliente],
  );

  const registrarDesde = useCallback(
    (plantilla: Plantilla, id: string, clave: string) => {
      const nueva = transaccionDesdePlantilla(plantilla, { id, fecha: fechaHoy, metodoPorDefecto });
      return nueva && registrar(cliente, nueva, clave);
    },
    [cliente, fechaHoy, metodoPorDefecto],
  );

  return (
    <>
      <section aria-labelledby="titulo-plantillas-rapidas">
        <h2 id="titulo-plantillas-rapidas">Registrar con un toque</h2>
        {plantillas.estado === "cargando" && <p>Cargando plantillas…</p>}
        {plantillas.estado === "error" && (
          <p role="alert" className="error">
            {plantillas.mensaje}
          </p>
        )}
        {plantillas.estado === "listas" && plantillas.plantillas.length === 0 && (
          <p>Aún no tienes plantillas. Créalas en «Plantillas» para registrar con un toque.</p>
        )}
        {plantillas.estado === "listas" && plantillas.plantillas.length > 0 && (
          <div className="rejilla-plantillas">
            {plantillas.plantillas.map((plantilla) => (
              <BotonPlantilla
                key={plantilla.id}
                plantilla={plantilla}
                registrar={registrarDesde}
                alRegistrar={(transaccion) => {
                  registrado(transaccion, plantilla.nombre);
                }}
                alFallar={(error) => {
                  avisar({ tipo: "error", texto: mensajeDeErrorDeApi(error) });
                  // Quizá sí se guardó (un 409 en curso, un 5xx tardío): la lista lo dirá.
                  setVersion((v) => v + 1);
                }}
                alAbrirFormulario={setDesdePlantilla}
              />
            ))}
          </div>
        )}
      </section>

      <AvisoRegistro
        aviso={aviso}
        alCerrar={() => {
          setAviso(null);
        }}
      />

      {/* Tras la carga: así el formulario nace con el último método usado del mes. */}
      {plantillas.estado !== "cargando" && (
        <FormularioRapido
          // Una plantilla distinta (o volver al formulario vacío) empieza un formulario nuevo.
          key={desdePlantilla?.id ?? "nuevo"}
          cliente={cliente}
          hoy={fechaHoy}
          metodoPorDefecto={metodoPorDefecto}
          {...(frecuentes && { categoriasFrecuentes: frecuentes })}
          plantilla={desdePlantilla}
          alRegistrar={(transaccion) => {
            registrado(transaccion, desdePlantilla?.nombre ?? nombreDe(transaccion.categoria));
            setDesdePlantilla(null);
          }}
          alFallar={() => {
            setVersion((v) => v + 1);
          }}
          {...(desdePlantilla && {
            alCancelar: () => {
              setDesdePlantilla(null);
            },
          })}
        />
      )}

      {lista?.(version)}
    </>
  );
}
