// Inicio de sesión con email y contraseña (SRP), con los dos retos que puede pedir Cognito:
// la contraseña nueva de la primera entrada y el código de la app de autenticación si la
// cuenta tiene el MFA activado (ADR 0011). Y los enlaces a "He olvidado mi contraseña" y a
// "Crear una cuenta" con el código de invitación (ADR 0030).
//
// Formularios (Modern Web Guidance): autocomplete para el gestor de contraseñas, teclado
// numérico y one-time-code para el código, y el botón desactivado solo mientras se envía.

import { type SubmitEvent, useState } from "react";

import { CampoContrasena } from "./CampoContrasena";
import { MENSAJE_GENERICO, mensajeDeError } from "./mensajes";
import { PantallaRegistro } from "./PantallaRegistro";
import { RecuperarContrasena } from "./RecuperarContrasena";
import type { PasoDeEntrada, ServicioAuth } from "./servicio";

type Fase = "credenciales" | "nueva-contrasena" | "codigo-totp" | "recuperar" | "registro";

interface Props {
  servicio: ServicioAuth;
  alEntrar: () => void;
}

export function PantallaEntrada({ servicio, alEntrar }: Props) {
  const [fase, setFase] = useState<Fase>("credenciales");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  async function enviar(evento: SubmitEvent<HTMLFormElement>, paso: (datos: FormData) => Promise<PasoDeEntrada>) {
    evento.preventDefault();
    if (enviando) {
      return; // un segundo Enter mientras se envía no repite la petición
    }
    setEnviando(true);
    setError(null);
    setAviso(null);
    try {
      const siguiente = await paso(new FormData(evento.currentTarget));
      if (siguiente.tipo === "dentro") {
        alEntrar();
        return;
      }
      if (siguiente.tipo === "no-admitido") {
        setError(MENSAJE_GENERICO);
        return;
      }
      setFase(siguiente.tipo);
    } catch (e) {
      setError(mensajeDeError(e));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <main className="pantalla-entrada">
      <h1>finanzas-app</h1>
      {fase === "credenciales" && (
        <form
          aria-labelledby="titulo-entrada"
          onSubmit={(e) =>
            void enviar(e, (datos) => servicio.iniciarSesion(texto(datos, "email"), texto(datos, "contrasena")))
          }
        >
          <h2 id="titulo-entrada">Entrar</h2>
          <label htmlFor="email">Email</label>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            enterKeyHint="next"
            required
          />
          <CampoContrasena
            id="contrasena"
            name="contrasena"
            etiqueta="Contraseña"
            autoComplete="current-password"
            enterKeyHint="go"
          />
          <button type="submit" disabled={enviando}>
            {enviando ? "Entrando…" : "Entrar"}
          </button>
          <button
            type="button"
            className="enlace"
            onClick={() => {
              setError(null);
              setAviso(null);
              setFase("recuperar");
            }}
          >
            ¿Has olvidado tu contraseña?
          </button>
          <button
            type="button"
            className="enlace"
            onClick={() => {
              setError(null);
              setAviso(null);
              setFase("registro");
            }}
          >
            ¿No tienes cuenta? Crear una con tu código de invitación
          </button>
        </form>
      )}

      {fase === "registro" && (
        <PantallaRegistro
          servicio={servicio}
          alTerminar={() => {
            setAviso("Cuenta creada. Ya puedes entrar con tu email y tu contraseña.");
            setFase("credenciales");
          }}
          alVolver={() => {
            setFase("credenciales");
          }}
        />
      )}

      {fase === "recuperar" && (
        <RecuperarContrasena
          servicio={servicio}
          alTerminar={() => {
            setAviso("Contraseña cambiada. Entra con la nueva.");
            setFase("credenciales");
          }}
          alVolver={() => {
            setFase("credenciales");
          }}
        />
      )}

      {fase === "nueva-contrasena" && (
        <form
          aria-labelledby="titulo-nueva"
          onSubmit={(e) =>
            void enviar(e, (datos) => servicio.fijarContrasenaNueva(texto(datos, "nueva")))
          }
        >
          <h2 id="titulo-nueva">Elige tu contraseña</h2>
          <p id="reglas-contrasena">
            Es tu primera entrada. Al menos 8 caracteres, con mayúscula, minúscula y número. Pulsa
            «Mostrar» para comprobar lo que has escrito.
          </p>
          <CampoContrasena
            id="nueva"
            name="nueva"
            etiqueta="Contraseña nueva"
            autoComplete="new-password"
            enterKeyHint="done"
            minLength={8}
            describedBy="reglas-contrasena"
          />
          <button type="submit" disabled={enviando}>
            {enviando ? "Guardando…" : "Guardar y entrar"}
          </button>
        </form>
      )}

      {fase === "codigo-totp" && (
        <form
          aria-labelledby="titulo-codigo"
          onSubmit={(e) => void enviar(e, (datos) => servicio.confirmarCodigo(texto(datos, "codigo")))}
        >
          <h2 id="titulo-codigo">Código de verificación</h2>
          <p id="ayuda-codigo">Escribe el código de 6 cifras de tu app de autenticación.</p>
          <label htmlFor="codigo">Código</label>
          <input
            id="codigo"
            name="codigo"
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            aria-describedby="ayuda-codigo"
            enterKeyHint="go"
            required
          />
          <button type="submit" disabled={enviando}>
            {enviando ? "Comprobando…" : "Entrar"}
          </button>
        </form>
      )}

      {aviso !== null && (
        <p role="status" className="aviso-lista">
          {aviso}
        </p>
      )}
      {error !== null && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </main>
  );
}

function texto(datos: FormData, campo: string): string {
  const valor = datos.get(campo);
  return typeof valor === "string" ? valor : "";
}
