// "He olvidado mi contraseña" (Modern Web Guidance: todo formulario de entrada debe tenerlo).
//
// 1. Email → Cognito manda un código al email verificado.
// 2. Código + contraseña nueva → se cambia la contraseña.
//
// Privacidad: el pool tiene PreventUserExistenceErrors, así que Cognito responde igual exista o
// no la cuenta, y el mensaje tampoco lo dice ("si ese email tiene cuenta...").

import { type SubmitEvent, useState } from "react";

import { CampoContrasena } from "./CampoContrasena";
import { mensajeDeError } from "./mensajes";
import type { ServicioAuth } from "./servicio";

interface Props {
  servicio: ServicioAuth;
  /** La contraseña se ha cambiado: volver a la entrada con un aviso. */
  alTerminar: () => void;
  alVolver: () => void;
}

export function RecuperarContrasena({ servicio, alTerminar, alVolver }: Props) {
  const [email, setEmail] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function intentar(accion: () => Promise<void>) {
    if (enviando) return;
    setEnviando(true);
    setError(null);
    try {
      await accion();
    } catch (e) {
      setError(mensajeDeError(e));
    } finally {
      setEnviando(false);
    }
  }

  function pedirCodigo(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    const escrito = texto(new FormData(evento.currentTarget), "email-recuperar").trim();
    void intentar(async () => {
      await servicio.pedirCodigoDeRecuperacion(escrito);
      setEmail(escrito);
    });
  }

  function cambiar(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    const datos = new FormData(evento.currentTarget);
    void intentar(async () => {
      await servicio.recuperarContrasena(email ?? "", texto(datos, "codigo-recuperar"), texto(datos, "nueva-recuperar"));
      alTerminar();
    });
  }

  return (
    <>
      {/* Una key por formulario: están en la misma posición, y sin ella React reutilizaría los
          mismos <input> (el email acabaría dentro del campo del código). */}
      {email === null ? (
        <form key="pedir-codigo" aria-labelledby="titulo-recuperar" onSubmit={pedirCodigo}>
          <h2 id="titulo-recuperar">Recuperar la contraseña</h2>
          <p>Te enviaremos un código por email para elegir una contraseña nueva.</p>
          <label htmlFor="email-recuperar">Email</label>
          <input
            id="email-recuperar"
            name="email-recuperar"
            type="email"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            enterKeyHint="send"
            required
          />
          <div className="acciones">
            <button type="submit" disabled={enviando}>
              {enviando ? "Enviando…" : "Enviar código"}
            </button>
            <button type="button" className="secundario" onClick={alVolver}>
              Volver
            </button>
          </div>
        </form>
      ) : (
        <form key="cambiar-contrasena" aria-labelledby="titulo-codigo-recuperar" onSubmit={cambiar}>
          <h2 id="titulo-codigo-recuperar">Elige tu contraseña nueva</h2>
          <p id="ayuda-recuperar" role="status">
            Si ese email tiene cuenta, te hemos enviado un código. Puede tardar un par de minutos
            (mira también en spam).
          </p>
          <label htmlFor="codigo-recuperar">Código del email</label>
          <input
            id="codigo-recuperar"
            name="codigo-recuperar"
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            aria-describedby="ayuda-recuperar"
            enterKeyHint="next"
            required
          />
          <CampoContrasena
            id="nueva-recuperar"
            name="nueva-recuperar"
            etiqueta="Contraseña nueva"
            autoComplete="new-password"
            enterKeyHint="done"
            minLength={8}
            describedBy="reglas-recuperar"
          />
          <p id="reglas-recuperar" className="ayuda">
            Al menos 8 caracteres, con mayúscula, minúscula y número.
          </p>
          <div className="acciones">
            <button type="submit" disabled={enviando}>
              {enviando ? "Guardando…" : "Cambiar la contraseña"}
            </button>
            <button type="button" className="secundario" onClick={alVolver}>
              Volver
            </button>
          </div>
        </form>
      )}
      {error !== null && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </>
  );
}

function texto(datos: FormData, campo: string): string {
  const valor = datos.get(campo);
  return typeof valor === "string" ? valor : "";
}
