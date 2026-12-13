// Crear una cuenta con el código de invitación (ADR 0030). Un solo enlace (la web) y un solo
// código, el mismo para todas las personas; el tope de cuentas lo pone el backend.
//
// 1. Email, contraseña, código de invitación y la nota de privacidad aceptada.
// 2. El código de 6 cifras que Cognito manda al email → cuenta confirmada → a entrar.
//
// Si alguien cierra la web entre los dos pasos, vuelve con "Ya tengo el código del email".

import { type SubmitEvent, useState } from "react";

import { CampoContrasena } from "./CampoContrasena";
import { mensajeDeError } from "./mensajes";
import type { ServicioAuth } from "./servicio";

interface Props {
  servicio: ServicioAuth;
  /** Cuenta confirmada: volver a la entrada con un aviso. */
  alTerminar: () => void;
  alVolver: () => void;
}

// El de la app de autenticación no sirve aquí: este código llega por email.
const ERRORES_DEL_CODIGO: Record<string, string> = {
  CodeMismatchException: "El código no es correcto. Copia el del último email.",
  ExpiredCodeException: "El código ha caducado. Pide otro con «Reenviar el código».",
};

export function PantallaRegistro({ servicio, alTerminar, alVolver }: Props) {
  // null: aún en el primer paso. "": segundo paso sin email conocido (vuelve otro día).
  const [email, setEmail] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  async function intentar(accion: () => Promise<void>) {
    if (enviando) return;
    setEnviando(true);
    setError(null);
    setAviso(null);
    try {
      await accion();
    } catch (e) {
      const nombre = e instanceof Error ? e.name : "";
      setError(ERRORES_DEL_CODIGO[nombre] ?? mensajeDeError(e));
    } finally {
      setEnviando(false);
    }
  }

  function registrar(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    const datos = new FormData(evento.currentTarget);
    const escrito = texto(datos, "email-registro").trim();
    void intentar(async () => {
      await servicio.registrar(escrito, texto(datos, "contrasena-registro"), texto(datos, "invitacion"));
      setEmail(escrito);
    });
  }

  function confirmar(evento: SubmitEvent<HTMLFormElement>) {
    evento.preventDefault();
    const datos = new FormData(evento.currentTarget);
    // "" (vuelve otro día): el email sale del campo del formulario.
    const cuenta = email !== null && email !== "" ? email : texto(datos, "email-confirmar").trim();
    void intentar(async () => {
      await servicio.confirmarRegistro(cuenta, texto(datos, "codigo-registro"));
      alTerminar();
    });
  }

  function reenviar(cuenta: string) {
    void intentar(async () => {
      await servicio.reenviarCodigoDeRegistro(cuenta);
      setAviso("Te hemos enviado otro código.");
    });
  }

  return (
    <>
      {email === null ? (
        <form key="registro" aria-labelledby="titulo-registro" onSubmit={registrar}>
          <h2 id="titulo-registro">Crear una cuenta</h2>
          <p>Necesitas el código de invitación que te ha dado quien te invitó.</p>
          <label htmlFor="email-registro">Email</label>
          <input
            id="email-registro"
            name="email-registro"
            type="email"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            enterKeyHint="next"
            required
          />
          <CampoContrasena
            id="contrasena-registro"
            name="contrasena-registro"
            etiqueta="Contraseña"
            autoComplete="new-password"
            enterKeyHint="next"
            minLength={8}
            describedBy="reglas-registro"
          />
          <p id="reglas-registro" className="ayuda">
            Al menos 8 caracteres, con mayúscula, minúscula y número.
          </p>
          <label htmlFor="invitacion">Código de invitación</label>
          <input
            id="invitacion"
            name="invitacion"
            type="text"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            maxLength={64}
            enterKeyHint="next"
            required
          />
          <section aria-labelledby="titulo-privacidad" className="ayuda">
            <h3 id="titulo-privacidad">Tus datos</h3>
            <ul>
              <li>
                La app solo te enseña tus datos a ti. Se guardan en una cuenta de AWS de quien te invitó, en España, que
                como administrador podría acceder a ellos.
              </li>
              <li>
                Si fotografías un ticket, la foto la lee una IA de AWS en la Unión Europea y se borra en cuanto se ha
                leído.
              </li>
              <li>El resumen mensual lo escribe esa IA solo con cifras agregadas del mes, nunca con tus movimientos.</li>
              <li>Recibirás por email tus avisos de presupuesto y el resumen del mes.</li>
              <li>
                Puedes pedir que se borre todo: desaparece de la app al momento y de las copias de seguridad en 35 días.
              </li>
            </ul>
          </section>
          <label className="opcion">
            <input type="checkbox" name="acepto" required />
            He leído cómo se tratan mis datos
          </label>
          <div className="acciones">
            <button type="submit" disabled={enviando}>
              {enviando ? "Creando…" : "Crear la cuenta"}
            </button>
            <button type="button" className="secundario" onClick={alVolver}>
              Volver
            </button>
          </div>
          <button
            type="button"
            className="enlace"
            onClick={() => {
              setError(null);
              setEmail("");
            }}
          >
            Ya tengo el código del email
          </button>
        </form>
      ) : (
        <form key="confirmar" aria-labelledby="titulo-confirmar" onSubmit={confirmar}>
          <h2 id="titulo-confirmar">Confirma tu email</h2>
          <p id="ayuda-confirmar" role="status">
            {email
              ? "Te hemos enviado un código de 6 cifras. Puede tardar un par de minutos (mira también en spam)."
              : "Escribe tu email y el código de 6 cifras que te enviamos."}
          </p>
          {!email && (
            <>
              <label htmlFor="email-confirmar">Email</label>
              <input
                id="email-confirmar"
                name="email-confirmar"
                type="email"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                enterKeyHint="next"
                required
              />
            </>
          )}
          <label htmlFor="codigo-registro">Código del email</label>
          <input
            id="codigo-registro"
            name="codigo-registro"
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            aria-describedby="ayuda-confirmar"
            enterKeyHint="done"
            required
          />
          <div className="acciones">
            <button type="submit" disabled={enviando}>
              {enviando ? "Confirmando…" : "Confirmar"}
            </button>
            <button type="button" className="secundario" onClick={alVolver}>
              Volver
            </button>
          </div>
          <button
            type="button"
            className="enlace"
            onClick={(e) => {
              // Al volver otro día, el email sale del campo (el código puede haber caducado).
              const campo = e.currentTarget.form?.elements.namedItem("email-confirmar");
              const escrito = campo instanceof HTMLInputElement ? campo.value.trim() : "";
              const cuenta = email !== "" ? email : escrito;
              if (cuenta === "") {
                setError("Escribe tu email para reenviarte el código.");
                return;
              }
              reenviar(cuenta);
            }}
          >
            Reenviar el código
          </button>
        </form>
      )}
      {aviso !== null && <p role="status">{aviso}</p>}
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
