"""Qué sobra en informes comparado con transacciones. Puro: sin E/S y sin reloj.

Solo calcula lo que **sobra** (copias y entradas del índice sin transacción que las respalde).
Lo que **falta** o está atrasado lo arregla reescribir cada transacción, como la migración 0002:
esas escrituras son condicionales y no pisan nada más nuevo.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from compartido.mes import Mes
from contextos.informes.aplicacion.cambio_de_transaccion import Registrada
from contextos.informes.aplicacion.repositorio_indice_etiquetas import EntradaDeEtiqueta
from contextos.informes.dominio.movimiento import Movimiento


@dataclass(frozen=True, slots=True)
class CopiaViva:
    usuario: str
    movimiento: Movimiento


@dataclass(frozen=True, slots=True)
class EntradaViva:
    usuario: str
    entrada: EntradaDeEtiqueta


@dataclass(frozen=True, slots=True)
class TransaccionViva:
    usuario: str
    cambio: Registrada


@dataclass(frozen=True, slots=True)
class Diferencias:
    copias_sobrantes: tuple[CopiaViva, ...]
    entradas_sobrantes: tuple[EntradaViva, ...]
    copias_pendientes: int
    """Transacciones sin copia o con una copia de una versión anterior."""
    entradas_pendientes: int
    """Etiquetas de una transacción sin su entrada en el índice, o con una más vieja."""
    meses: tuple[tuple[str, Mes], ...]
    """Los meses que hay que recalcular, por persona: los de cada copia, cada transacción y cada
    resumen guardado. Los resúmenes cuentan: un mes cuyas copias son ya todas lápidas no tiene
    copias vivas ni transacciones, pero su resumen puede seguir contando lo borrado."""


def calcular(
    copias: Iterable[CopiaViva],
    entradas: Iterable[EntradaViva],
    transacciones: Iterable[TransaccionViva],
    meses_con_resumen: Iterable[tuple[str, Mes]] = (),
) -> Diferencias:
    """Una copia sobra si su transacción ya no existe o está en otro mes (cambió de fecha).
    Una entrada del índice sobra si su transacción ya no existe, ya no tiene esa etiqueta o
    tiene otra fecha (la fecha forma parte de la clave de la entrada)."""
    copias = tuple(copias)
    entradas = tuple(entradas)
    vivas = {
        (t.usuario, t.cambio.transaccion.movimiento.id): t.cambio.transaccion for t in transacciones
    }

    copias_sobrantes = tuple(
        c
        for c in copias
        if (actual := vivas.get((c.usuario, c.movimiento.id))) is None
        or actual.movimiento.mes != c.movimiento.mes
    )
    entradas_sobrantes = tuple(
        e
        for e in entradas
        if (actual := vivas.get((e.usuario, e.entrada.id))) is None
        or e.entrada.etiqueta not in actual.etiquetas
        or actual.movimiento.fecha != e.entrada.fecha
    )

    version_copiada = {
        (c.usuario, c.movimiento.id, c.movimiento.mes): c.movimiento.version for c in copias
    }
    copias_pendientes = sum(
        1
        for (usuario, id_), t in vivas.items()
        if version_copiada.get((usuario, id_, t.movimiento.mes), 0) < t.movimiento.version
    )

    version_indexada = {
        (e.usuario, e.entrada.etiqueta, e.entrada.fecha, e.entrada.id): e.entrada.version
        for e in entradas
    }
    entradas_pendientes = sum(
        1
        for (usuario, id_), t in vivas.items()
        for etiqueta in t.etiquetas
        if version_indexada.get((usuario, etiqueta, t.movimiento.fecha, id_), 0)
        < t.movimiento.version
    )

    meses = (
        {(c.usuario, c.movimiento.mes) for c in copias}
        | {(usuario, t.movimiento.mes) for (usuario, _), t in vivas.items()}
        | set(meses_con_resumen)
    )
    return Diferencias(
        copias_sobrantes=copias_sobrantes,
        entradas_sobrantes=entradas_sobrantes,
        copias_pendientes=copias_pendientes,
        entradas_pendientes=entradas_pendientes,
        meses=tuple(sorted(meses, key=lambda par: (par[0], par[1]))),
    )
