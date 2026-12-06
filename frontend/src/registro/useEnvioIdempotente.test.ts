// El hook aislado. La pantalla ya desactiva el botón tras el primer toque (React pinta antes
// del siguiente clic), así que su test no llega a esta segunda defensa: aquí se llama a
// enviar dos veces en el mismo instante, sin dar tiempo a pintar.
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ErrorDeApi } from "../api/errores";
import { useEnvioIdempotente } from "./useEnvioIdempotente";

function promesaControlada<T>() {
  let resolver!: (valor: T) => void;
  let rechazar!: (error: unknown) => void;
  const promesa = new Promise<T>((res, rej) => {
    resolver = res;
    rechazar = rej;
  });
  return { promesa, resolver, rechazar };
}

describe("useEnvioIdempotente", () => {
  it("dos envíos a la vez: una sola operación y la misma promesa", async () => {
    const { result } = renderHook(() => useEnvioIdempotente<string>());
    const enCurso = promesaControlada<string>();
    const operacion = vi.fn<(id: string, clave: string) => Promise<string>>(() => enCurso.promesa);

    let primera!: Promise<string>;
    let segunda!: Promise<string>;
    act(() => {
      primera = result.current.enviar(operacion);
      segunda = result.current.enviar(operacion);
    });
    await act(async () => {
      enCurso.resolver("hecho");
      await primera;
    });

    expect(operacion).toHaveBeenCalledOnce();
    expect(segunda).toBe(primera);
  });

  it("tras un éxito, el siguiente envío lleva otro id y otra clave", async () => {
    const { result } = renderHook(() => useEnvioIdempotente<string>());
    const operacion = vi.fn<(id: string, clave: string) => Promise<string>>(() => Promise.resolve("ok"));

    await act(() => result.current.enviar(operacion));
    await act(() => result.current.enviar(operacion));

    const [[id1, clave1], [id2, clave2]] = operacion.mock.calls as [[string, string], [string, string]];
    expect(id2).not.toBe(id1);
    expect(clave2).not.toBe(clave1);
  });

  it("tras un fallo de red, conserva id y clave (repetir no duplica)", async () => {
    const { result } = renderHook(() => useEnvioIdempotente<string>());
    const operacion = vi
      .fn<(id: string, clave: string) => Promise<string>>()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce("ok");

    await act(() => result.current.enviar(operacion).catch(() => undefined));
    await act(() => result.current.enviar(operacion));

    expect(operacion.mock.calls[1]).toEqual(operacion.mock.calls[0]);
  });

  it("tras una respuesta de error, prepara otros (corregir y reenviar no choca con un 422)", async () => {
    const { result } = renderHook(() => useEnvioIdempotente<string>());
    const operacion = vi
      .fn<(id: string, clave: string) => Promise<string>>()
      .mockRejectedValueOnce(new ErrorDeApi(400, "validacion"))
      .mockResolvedValueOnce("ok");

    await act(() => result.current.enviar(operacion).catch(() => undefined));
    await act(() => result.current.enviar(operacion));

    expect(operacion.mock.calls[1]?.[1]).not.toBe(operacion.mock.calls[0]?.[1]);
  });
});
