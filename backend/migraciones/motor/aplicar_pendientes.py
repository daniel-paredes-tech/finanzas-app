"""Caso de uso: aplicar, en orden, las migraciones que aún no están registradas (ADR 0006)."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from migraciones.motor.migracion import Migracion
from migraciones.motor.registro import RegistroDeMigraciones


class MigracionesInconsistentes(Exception):
    """Lo que hay en disco y lo que hay registrado no encaja. No se ejecuta nada."""


class MigracionFallida(Exception):
    """Un `subir()` ha fallado. Las anteriores quedan aplicadas y registradas."""

    def __init__(self, numero: int, aplicadas_antes: tuple[int, ...]) -> None:
        super().__init__(
            f"La migración {numero:04d} ha fallado y no se ha registrado. "
            f"Aplicadas antes del fallo: {list(aplicadas_antes)}."
        )
        self.numero = numero
        self.aplicadas_antes = aplicadas_antes


@dataclass(frozen=True, slots=True)
class Informe:
    aplicadas: tuple[int, ...] = ()
    """Ejecutadas y registradas en esta ejecución."""
    registradas_por_otra: tuple[int, ...] = ()
    """Ejecutadas, pero otra ejecución las registró antes (es inocuo: son idempotentes)."""
    ya_aplicadas: tuple[int, ...] = ()
    """Registradas antes de empezar: no se han tocado."""
    pendientes: tuple[int, ...] = ()
    """Solo al simular: las que se aplicarían."""


class AplicarMigracionesPendientes:
    def __init__(self, registro: RegistroDeMigraciones) -> None:
        self._registro = registro

    def ejecutar(self, migraciones: Sequence[Migracion], *, simular: bool = False) -> Informe:
        ordenadas = sorted(migraciones, key=lambda m: m.numero)
        aplicadas = self._registro.aplicadas()
        _comprobar_coherencia([m.numero for m in ordenadas], aplicadas)

        pendientes = [m for m in ordenadas if m.numero not in aplicadas]
        ya_aplicadas = tuple(sorted(aplicadas))
        if simular:
            numeros = tuple(m.numero for m in pendientes)
            return Informe(ya_aplicadas=ya_aplicadas, pendientes=numeros)

        hechas: list[int] = []
        por_otra: list[int] = []
        for m in pendientes:
            try:
                m.subir()
            except Exception as error:
                raise MigracionFallida(m.numero, tuple(hechas)) from error
            # Se registra DESPUÉS de subir(): si el proceso muere entre las dos cosas, la
            # próxima ejecución la repite. Por eso subir() tiene que ser idempotente.
            if self._registro.registrar(m.numero, m.descripcion):
                hechas.append(m.numero)
            else:
                por_otra.append(m.numero)

        return Informe(
            aplicadas=tuple(hechas), registradas_por_otra=tuple(por_otra), ya_aplicadas=ya_aplicadas
        )


def _comprobar_coherencia(en_disco: list[int], aplicadas: set[int]) -> None:
    repetidas = sorted(n for n, veces in Counter(en_disco).items() if veces > 1)
    if repetidas:
        raise MigracionesInconsistentes(f"Números de migración repetidos: {repetidas}.")

    if en_disco != list(range(1, len(en_disco) + 1)):
        raise MigracionesInconsistentes(
            f"Hay un hueco en la numeración: {en_disco}. Deben ser contiguas desde 0001."
        )

    desconocidas = sorted(aplicadas - set(en_disco))
    if desconocidas:
        raise MigracionesInconsistentes(
            f"Hay migraciones registradas que no están en disco: {desconocidas}. "
            "¿Estás en la rama correcta?"
        )

    pendientes = [n for n in en_disco if n not in aplicadas]
    if pendientes and aplicadas and pendientes[0] < max(aplicadas):
        raise MigracionesInconsistentes(
            f"La migración {pendientes[0]:04d} está pendiente, pero hay una posterior ya "
            f"aplicada ({max(aplicadas):04d}): aplicarla ahora sería anterior a esa."
        )
