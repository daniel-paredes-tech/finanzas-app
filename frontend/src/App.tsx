// La aplicación: sin sesión, la pantalla de entrada; con sesión, Inicio (registro y lista del
// mes), Resumen, Presupuestos, Plantillas, Recurrentes, Tickets, Importar y Mi cuenta.

import { useCallback, useEffect, useState } from "react";

import type { ClienteApi } from "./api/cliente";
import { PantallaCuenta } from "./autenticacion/PantallaCuenta";
import { PantallaEntrada } from "./autenticacion/PantallaEntrada";
import type { ServicioAuth, Usuario } from "./autenticacion/servicio";
import { fechaLocal, mesLocal } from "./fechas";
import { PantallaImportar } from "./importacion/PantallaImportar";
import { PantallaResumen } from "./informes/PantallaResumen";
import { ListaDelMes } from "./lista/ListaDelMes";
import { PantallaPlantillas } from "./plantillas/PantallaPlantillas";
import { PantallaPresupuestos } from "./presupuestos/PantallaPresupuestos";
import { PantallaRecurrentes } from "./recurrentes/PantallaRecurrentes";
import { PantallaRegistro } from "./registro/PantallaRegistro";
import { PantallaTickets } from "./tickets/PantallaTickets";

type Sesion = { estado: "comprobando" } | { estado: "fuera" } | { estado: "dentro"; usuario: Usuario };
type Vista = "inicio" | "resumen" | "presupuestos" | "plantillas" | "recurrentes" | "tickets" | "importar" | "cuenta";

const VISTAS: readonly { vista: Vista; nombre: string }[] = [
  { vista: "inicio", nombre: "Inicio" },
  { vista: "resumen", nombre: "Resumen" },
  { vista: "presupuestos", nombre: "Presupuestos" },
  { vista: "plantillas", nombre: "Plantillas" },
  { vista: "recurrentes", nombre: "Recurrentes" },
  { vista: "tickets", nombre: "Tickets" },
  { vista: "importar", nombre: "Importar" },
  { vista: "cuenta", nombre: "Mi cuenta" },
];

interface Props {
  servicio: ServicioAuth;
  cliente: ClienteApi;
  hoy?: () => Date;
}

export function App({ servicio, cliente, hoy = () => new Date() }: Props) {
  const [sesion, setSesion] = useState<Sesion>({ estado: "comprobando" });
  const [vista, setVista] = useState<Vista>("inicio");

  const comprobarSesion = useCallback(() => {
    void servicio.usuarioActual().then((usuario) => {
      setSesion(usuario === null ? { estado: "fuera" } : { estado: "dentro", usuario });
    });
  }, [servicio]);

  useEffect(comprobarSesion, [comprobarSesion]);

  async function salir() {
    try {
      await servicio.cerrarSesion();
    } finally {
      setVista("inicio");
      setSesion({ estado: "fuera" });
    }
  }

  if (sesion.estado === "comprobando") {
    return <p className="cargando">Cargando…</p>;
  }
  if (sesion.estado === "fuera") {
    return <PantallaEntrada servicio={servicio} alEntrar={comprobarSesion} />;
  }
  return (
    <>
      <header className="cabecera">
        <h1>finanzas-app</h1>
        <nav aria-label="Principal">
          {VISTAS.map(({ vista: destino, nombre }) => (
            <button
              key={destino}
              type="button"
              aria-current={vista === destino ? "page" : undefined}
              onClick={() => {
                setVista(destino);
              }}
            >
              {nombre}
            </button>
          ))}
          <button type="button" onClick={() => void salir()}>
            Salir
          </button>
        </nav>
      </header>
      <main>
        {vista === "inicio" && (
          <PantallaRegistro
            cliente={cliente}
            hoy={hoy()}
            lista={(version) => <ListaDelMes cliente={cliente} mesInicial={mesLocal(hoy())} version={version} />}
          />
        )}
        {vista === "resumen" && <PantallaResumen cliente={cliente} mesInicial={mesLocal(hoy())} hoy={fechaLocal(hoy())} />}
        {vista === "presupuestos" && <PantallaPresupuestos cliente={cliente} mes={mesLocal(hoy())} />}
        {vista === "plantillas" && <PantallaPlantillas cliente={cliente} />}
        {vista === "recurrentes" && <PantallaRecurrentes cliente={cliente} mes={mesLocal(hoy())} />}
        {vista === "tickets" && <PantallaTickets cliente={cliente} hoy={fechaLocal(hoy())} />}
        {vista === "importar" && <PantallaImportar cliente={cliente} />}
        {vista === "cuenta" && <PantallaCuenta servicio={servicio} email={sesion.usuario.email} />}
      </main>
    </>
  );
}
