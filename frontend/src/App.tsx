// La aplicación: sin sesión, la pantalla de entrada; con sesión, Inicio (registro y lista del
// mes), Resumen, Presupuestos, Plantillas, Recurrentes, Tickets, Importar y Mi cuenta. Se navega
// con la barra flotante (Inicio, Resumen, Tickets y Más) y la hoja "Más" (plan de la mejora 03,
// secciones 4.1 y 4.2). Sin router (ADR 0013).

import { useCallback, useEffect, useId, useRef, useState } from "react";

import type { ClienteApi } from "./api/cliente";
import { PantallaCuenta } from "./autenticacion/PantallaCuenta";
import { PantallaEntrada } from "./autenticacion/PantallaEntrada";
import type { ServicioAuth, Usuario } from "./autenticacion/servicio";
import type { Entorno } from "./entorno";
import { fechaLocal, mesLocal } from "./fechas";
import { PantallaImportar } from "./importacion/PantallaImportar";
import { PantallaResumen } from "./informes/PantallaResumen";
import { ListaDelMes } from "./lista/ListaDelMes";
import { HojaMas } from "./navegacion/HojaMas";
import { Icono, type NombreIcono } from "./navegacion/Icono";
import { PantallaPlantillas } from "./plantillas/PantallaPlantillas";
import { PantallaPresupuestos } from "./presupuestos/PantallaPresupuestos";
import { PantallaRecurrentes } from "./recurrentes/PantallaRecurrentes";
import { PantallaRegistro } from "./registro/PantallaRegistro";
import { PantallaTickets } from "./tickets/PantallaTickets";

type Sesion = { estado: "comprobando" } | { estado: "fuera" } | { estado: "dentro"; usuario: Usuario };
type Vista = "inicio" | "resumen" | "presupuestos" | "plantillas" | "recurrentes" | "tickets" | "importar" | "cuenta";

const NOMBRES: Record<Vista, string> = {
  inicio: "Inicio",
  resumen: "Resumen",
  presupuestos: "Presupuestos",
  plantillas: "Plantillas",
  recurrentes: "Recurrentes",
  tickets: "Tickets",
  importar: "Importar",
  cuenta: "Mi cuenta",
};

const EN_BARRA: readonly { vista: Vista; icono: NombreIcono }[] = [
  { vista: "inicio", icono: "inicio" },
  { vista: "resumen", icono: "resumen" },
  { vista: "tickets", icono: "tickets" },
];

const SALIR = "salir";
const EN_HOJA: readonly Vista[] = ["presupuestos", "plantillas", "recurrentes", "importar", "cuenta"];
const DESTINOS_HOJA = [...EN_HOJA.map((vista) => ({ id: vista, nombre: NOMBRES[vista] })), { id: SALIR, nombre: "Salir" }];

function esVistaDeHoja(valor: string): valor is Vista {
  return (EN_HOJA as readonly string[]).includes(valor);
}

interface Props {
  servicio: ServicioAuth;
  cliente: ClienteApi;
  hoy?: () => Date;
  entorno?: Entorno;
}

export function App({ servicio, cliente, hoy = () => new Date(), entorno = "produccion" }: Props) {
  const [sesion, setSesion] = useState<Sesion>({ estado: "comprobando" });
  const [vista, setVista] = useState<Vista>("inicio");
  const [hojaAbierta, setHojaAbierta] = useState(false);
  // Cuenta los cambios de vista pedidos: el foco va a <main> después de pintar la vista nueva, y
  // no al entrar (no se le quita el foco a nadie sin que lo pida).
  const [cambios, setCambios] = useState(0);
  const principal = useRef<HTMLElement>(null);
  const idHoja = useId();

  const comprobarSesion = useCallback(() => {
    void servicio.usuarioActual().then((usuario) => {
      setSesion(usuario === null ? { estado: "fuera" } : { estado: "dentro", usuario });
    });
  }, [servicio]);

  useEffect(comprobarSesion, [comprobarSesion]);

  useEffect(() => {
    if (cambios > 0) principal.current?.focus();
  }, [cambios]);

  function ir(destino: Vista) {
    setVista(destino);
    setCambios((n) => n + 1);
  }

  async function salir() {
    try {
      await servicio.cerrarSesion();
    } finally {
      setVista("inicio");
      setCambios(0);
      setSesion({ estado: "fuera" });
    }
  }

  function hojaCerrada(elegido: string | null) {
    setHojaAbierta(false);
    if (elegido === SALIR) void salir();
    else if (elegido !== null && esVistaDeHoja(elegido)) ir(elegido);
  }

  if (sesion.estado === "comprobando") {
    return <p className="cargando">Cargando…</p>;
  }
  if (sesion.estado === "fuera") {
    return <PantallaEntrada servicio={servicio} alEntrar={comprobarSesion} />;
  }
  const enHoja = esVistaDeHoja(vista);
  return (
    <>
      <header className="cabecera">
        <h1>finanzas-app</h1>
        {entorno === "staging" && (
          <p className="distintivo" role="note">
            Staging · datos reales
          </p>
        )}
      </header>
      <main ref={principal} tabIndex={-1} aria-label={NOMBRES[vista]}>
        {vista === "inicio" && (
          <PantallaRegistro
            cliente={cliente}
            hoy={hoy()}
            lista={(version) => <ListaDelMes cliente={cliente} mesInicial={mesLocal(hoy())} hoy={hoy()} version={version} />}
          />
        )}
        {vista === "resumen" && <PantallaResumen cliente={cliente} mesInicial={mesLocal(hoy())} hoy={fechaLocal(hoy())} />}
        {vista === "presupuestos" && <PantallaPresupuestos cliente={cliente} mes={mesLocal(hoy())} />}
        {vista === "plantillas" && <PantallaPlantillas cliente={cliente} />}
        {vista === "recurrentes" && <PantallaRecurrentes cliente={cliente} mes={mesLocal(hoy())} />}
        {vista === "tickets" && <PantallaTickets cliente={cliente} hoy={fechaLocal(hoy())} />}
        {vista === "importar" && <PantallaImportar cliente={cliente} />}
        {vista === "cuenta" && <PantallaCuenta servicio={servicio} email={sesion.usuario.email} cliente={cliente} />}
      </main>
      <nav className="barra" aria-label="Principal">
        {EN_BARRA.map(({ vista: destino, icono }) => (
          <button
            key={destino}
            type="button"
            aria-current={vista === destino ? "page" : undefined}
            onClick={() => {
              ir(destino);
            }}
          >
            <Icono nombre={icono} />
            {NOMBRES[destino]}
          </button>
        ))}
        {/* No lleva aria-current: la hoja no es una página. Si la vista está en ella, se ve
            activo y el nombre dice cuál es. */}
        <button
          type="button"
          className={enHoja ? "activo" : undefined}
          aria-label={enHoja ? `Más (ahora: ${NOMBRES[vista]})` : undefined}
          aria-haspopup="dialog"
          aria-expanded={hojaAbierta}
          aria-controls={idHoja}
          onClick={() => {
            setHojaAbierta(true);
          }}
        >
          <Icono nombre="mas" />
          Más
        </button>
      </nav>
      <HojaMas id={idHoja} abierta={hojaAbierta} destinos={DESTINOS_HOJA} actual={vista} alCerrar={hojaCerrada} />
    </>
  );
}
