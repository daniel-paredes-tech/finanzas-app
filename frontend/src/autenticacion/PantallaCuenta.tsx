// Mi cuenta: activar el MFA con una app de autenticación (TOTP), opcional para cada persona
// (ADR 0011). Sin código QR, para no añadir una dependencia: la clave para escribirla a mano y
// un enlace otpauth:// que en el móvil abre la app de autenticación con la cuenta rellena.

import { type SubmitEvent, useEffect, useState } from "react";

import { mensajeDeError } from "./mensajes";
import type { ConfiguracionTotp, ServicioAuth } from "./servicio";
import type { ClienteApi } from "../api/cliente";
import { TusDatos } from "../portabilidad/TusDatos";
import { SelectorTema } from "../tema/SelectorTema";

type Estado =
  | { fase: "cargando" }
  | { fase: "activado" }
  | { fase: "desactivado" }
  | { fase: "configurando"; totp: ConfiguracionTotp };

interface Props {
  servicio: ServicioAuth;
  email: string;
  /** Con él, la sección "Tus datos" (exportar e importar, mejora 05). */
  cliente?: ClienteApi;
}

export function PantallaCuenta({ servicio, email, cliente }: Props) {
  const [estado, setEstado] = useState<Estado>({ fase: "cargando" });
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let vigente = true;
    servicio.mfaActivado().then(
      (activado) => {
        if (vigente) setEstado({ fase: activado ? "activado" : "desactivado" });
      },
      (e: unknown) => {
        if (vigente) {
          setEstado({ fase: "desactivado" });
          setError(mensajeDeError(e));
        }
      },
    );
    return () => {
      vigente = false;
    };
  }, [servicio]);

  async function empezar() {
    setEnviando(true);
    setError(null);
    try {
      setEstado({ fase: "configurando", totp: await servicio.prepararTotp(email) });
    } catch (e) {
      setError(mensajeDeError(e));
    } finally {
      setEnviando(false);
    }
  }

  async function verificar(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    if (enviando) return;
    const codigo = new FormData(evento.currentTarget).get("codigo-mfa");
    setEnviando(true);
    setError(null);
    try {
      await servicio.activarTotp(typeof codigo === "string" ? codigo : "");
      setEstado({ fase: "activado" });
    } catch (e) {
      setError(mensajeDeError(e));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <section aria-labelledby="titulo-cuenta" className="tarjeta">
      <h2 id="titulo-cuenta">Mi cuenta</h2>
      <p>{email}</p>
      <h3>Apariencia</h3>
      <SelectorTema />
      <h3>Verificación en dos pasos</h3>
      {estado.fase === "cargando" && <p>Comprobando…</p>}
      {estado.fase === "activado" && (
        <p>Activada: al entrar te pediremos el código de tu app de autenticación.</p>
      )}
      {estado.fase === "desactivado" && (
        <>
          <p>
            Sin ella, tu cuenta depende solo de la contraseña. Con ella, al entrar te pediremos
            también un código de una app de autenticación del móvil.
          </p>
          <button type="button" onClick={() => void empezar()} disabled={enviando}>
            Activar
          </button>
        </>
      )}
      {estado.fase === "configurando" && (
        <form aria-labelledby="titulo-totp" onSubmit={(e) => void verificar(e)}>
          <h4 id="titulo-totp">Añade la cuenta a tu app de autenticación</h4>
          <p>
            <a href={estado.totp.uri}>Abrir en la app de autenticación</a> (desde el móvil), o
            escribe esta clave en la app:
          </p>
          <p>
            <code className="clave-totp">{agrupar(estado.totp.secreto)}</code>
          </p>
          <label htmlFor="codigo-mfa">Código que muestra la app</label>
          <input
            id="codigo-mfa"
            name="codigo-mfa"
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            enterKeyHint="done"
            required
          />
          <button type="submit" disabled={enviando}>
            {enviando ? "Comprobando…" : "Activar"}
          </button>
        </form>
      )}
      {error !== null && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {cliente !== undefined && <TusDatos cliente={cliente} />}
    </section>
  );
}

/** "ABCDEFGH" → "ABCD EFGH": más fácil de copiar a mano. */
function agrupar(secreto: string): string {
  return secreto.match(/.{1,4}/g)?.join(" ") ?? secreto;
}
