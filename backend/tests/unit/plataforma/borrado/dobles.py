"""Dobles en memoria de los puertos del borrado (ADR 0027).

Todos apuntan sus llamadas en un mismo `Registro`, para comprobar el **orden** del borrado
(desactivar la cuenta lo primero y borrarla lo último).
"""

from collections.abc import Callable, Sequence

from plataforma.borrado.aplicacion.suscripciones import SuscripcionesEncontradas

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"


class Registro:
    def __init__(self) -> None:
        self.llamadas: list[str] = []


class DatosEnMemoria:
    """Los ítems `USER#<sub>` de cada persona (solo la SK).

    `tras_borrar` imita a los proyectores: en la ronda *n*, tras borrar, aparecen esos ítems
    nuevos (lápidas, el resumen recalculado, la copia de resumen-ia...).
    """

    def __init__(self, registro: Registro, items: dict[str, set[str]]) -> None:
        self._registro = registro
        self.items = items
        self.tras_borrar: list[set[str]] = []
        self.listados = 0

    def claves(self, usuario_id: str) -> list[str]:
        self.listados += 1
        return sorted(self.items.get(usuario_id, set()))

    def borrar(self, usuario_id: str, claves: Sequence[str]) -> None:
        self._registro.llamadas.append(f"datos:{len(claves)}")
        self.items[usuario_id] -= set(claves)
        if self.tras_borrar:
            self.items[usuario_id] |= self.tras_borrar.pop(0)


class ArchivosEnMemoria:
    def __init__(self, registro: Registro, nombre: str, claves: set[str]) -> None:
        self._registro = registro
        self.nombre = nombre
        self.objetos = claves

    def claves(self, usuario_id: str) -> list[str]:
        return sorted(c for c in self.objetos if c.startswith(f"{usuario_id}/"))

    def borrar(self, claves: Sequence[str]) -> None:
        self._registro.llamadas.append(f"archivos:{self.nombre}:{len(claves)}")
        self.objetos -= set(claves)


class SuscripcionesEnMemoria:
    def __init__(
        self,
        registro: Registro,
        propias: dict[str, list[str]],
        compartidas: int = 0,
        sin_filtro: int = 0,
        pendientes: int = 0,
    ) -> None:
        self._registro = registro
        self.propias = propias
        self._compartidas = compartidas
        self._sin_filtro = sin_filtro
        self._pendientes = pendientes

    def buscar(self, usuario_id: str) -> SuscripcionesEncontradas:
        return SuscripcionesEncontradas(
            propias=tuple(self.propias.get(usuario_id, [])),
            compartidas=self._compartidas,
            sin_filtro=self._sin_filtro,
            pendientes=self._pendientes,
        )

    def dar_de_baja(self, arn: str) -> None:
        self._registro.llamadas.append(f"baja:{arn}")
        for arns in self.propias.values():
            if arn in arns:
                arns.remove(arn)


class CuentaEnMemoria:
    def __init__(self, registro: Registro, usuarios: set[str]) -> None:
        self._registro = registro
        self.usuarios = usuarios
        self.desactivados: set[str] = set()

    def existe(self, usuario_id: str) -> bool:
        return usuario_id in self.usuarios

    def desactivar(self, usuario_id: str) -> None:
        self._registro.llamadas.append("desactivar")
        self.desactivados.add(usuario_id)

    def borrar(self, usuario_id: str) -> None:
        self._registro.llamadas.append("borrar-cuenta")
        self.usuarios.discard(usuario_id)


class ColasEnMemoria:
    def __init__(self, con_mensajes: dict[str, int] | None = None) -> None:
        self._con_mensajes = con_mensajes or {}

    def con_mensajes(self) -> dict[str, int]:
        return dict(self._con_mensajes)


class EsperaFalsa:
    """No espera. `al_esperar(segundos)` imita lo que pasa mientras tanto (un reintento que
    escribe un ítem, una foto subida con un token que aún vale...)."""

    def __init__(self, al_esperar: Callable[[float], None] | None = None) -> None:
        self.esperas: list[float] = []
        self.al_esperar = al_esperar

    def __call__(self, segundos: float, /) -> None:
        self.esperas.append(segundos)
        if self.al_esperar is not None:
            self.al_esperar(segundos)
