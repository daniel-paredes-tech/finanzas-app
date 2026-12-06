// La aplicación: sin sesión, la pantalla de entrada; con sesión, la principal y "Mi cuenta".

import { useCallback, useEffect, useState } from "react";

import type { ClienteApi } from "./api/cliente";
import { PantallaCuenta } from "./autenticacion/PantallaCuenta";
import { PantallaEntrada } from "./autenticacion/PantallaEntrada";
import type { ServicioAuth, Usuario } from "./autenticacion/servicio";
import { mesLocal } from "./fechas";
import { ListaDelMes } from "./lista/ListaDelMes";
import { PantallaRegistro } from "./registro/PantallaRegistro";

type Sesion = { estado: "comprobando" } | { estado: "fuera" } | { estado: "dentro"; usuario: Usuario };
type Vista = "inicio" | "cuenta";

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
          <button type="button" aria-current={vista === "inicio" ? "page" : undefined} onClick={() => { setVista("inicio"); }}>
            Inicio
          </button>
          <button type="button" aria-current={vista === "cuenta" ? "page" : undefined} onClick={() => { setVista("cuenta"); }}>
            Mi cuenta
          </button>
          <button type="button" onClick={() => void salir()}>
            Salir
          </button>
        </nav>
      </header>
      <main>
        {vista === "inicio" ? (
          <PantallaRegistro
            cliente={cliente}
            hoy={hoy()}
            lista={(version) => <ListaDelMes cliente={cliente} mesInicial={mesLocal(hoy())} version={version} />}
          />
        ) : (
          <PantallaCuenta servicio={servicio} email={sesion.usuario.email} />
        )}
      </main>
    </>
  );
}
