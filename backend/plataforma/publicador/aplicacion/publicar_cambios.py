"""Caso de uso: publicar como eventos de dominio los cambios de un lote del stream (ADR 0015).

El lote llega en orden, y Lambda reintenta **desde el primer registro que se le devuelva**
(`ReportBatchItemFailures`). Por eso, en cuanto algo falla, se para: lo anterior ya está
publicado y lo siguiente se reintentará. Repetir un evento ya publicado es seguro (lleva el
mismo `idEvento`); saltarse uno, no.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from compartido.eventos import Traductor
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import EventoDeDominio, componer
from plataforma.publicador.aplicacion.publicador_de_eventos import (
    MAXIMO_POR_LLAMADA,
    PublicadorDeEventos,
)


@dataclass(frozen=True, slots=True)
class Fallo:
    """Dónde reintentar y por qué. `motivo` es solo el tipo de error: nunca datos del ítem."""

    posicion: str
    motivo: str


@dataclass(frozen=True, slots=True)
class ResultadoDePublicacion:
    publicados: int
    ignorados: int
    fallo: Fallo | None


class PublicarCambios:
    def __init__(
        self, traductores: Mapping[str, Traductor], publicador: PublicadorDeEventos
    ) -> None:
        """`traductores`: el traductor de cada `tipoEntidad` que produce eventos."""
        self._traductores = traductores
        self._publicador = publicador

    def ejecutar(self, cambios: Sequence[CambioDeItem]) -> ResultadoDePublicacion:
        listos: list[tuple[CambioDeItem, EventoDeDominio]] = []
        ignorados = 0
        fallo: Fallo | None = None

        for cambio in cambios:
            traductor = self._traductor(cambio)
            if traductor is None:
                # No debería pasar el filtro del mapeo. No se reintenta: no hay nada que hacer.
                ignorados += 1
                continue
            try:
                traducido = traductor(cambio.tipo, cambio.nueva, cambio.vieja)
            except Exception as error:  # cualquier fallo del ítem: reintentar desde él
                fallo = Fallo(cambio.posicion, type(error).__name__)
                break
            if traducido is None:
                ignorados += 1
            else:
                listos.append((cambio, componer(cambio, traducido)))

        publicados = 0
        for inicio in range(0, len(listos), MAXIMO_POR_LLAMADA):
            tanda = listos[inicio : inicio + MAXIMO_POR_LLAMADA]
            try:
                primero_fallido = self._publicador.publicar([evento for _, evento in tanda])
            except Exception as error:  # la llamada entera falló: nada de la tanda salió
                return ResultadoDePublicacion(
                    publicados, ignorados, Fallo(tanda[0][0].posicion, type(error).__name__)
                )
            if primero_fallido is not None:
                return ResultadoDePublicacion(
                    publicados + primero_fallido,
                    ignorados,
                    Fallo(tanda[primero_fallido][0].posicion, "EntradaRechazada"),
                )
            publicados += len(tanda)

        return ResultadoDePublicacion(publicados, ignorados, fallo)

    def _traductor(self, cambio: CambioDeItem) -> Traductor | None:
        tipo_entidad = cambio.tipo_entidad
        return self._traductores.get(tipo_entidad) if isinstance(tipo_entidad, str) else None
