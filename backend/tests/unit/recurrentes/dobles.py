"""Doble en memoria de los dos puertos de recurrentes (repositorio y generación), sobre los
mismos datos: así se ve cómo interactúan una edición y la marca del ejecutor.

Imita las escrituras condicionales. Los adaptadores de DynamoDB pasan los mismos tests de
comportamiento en tests/integracion/, así que este doble no puede desviarse sin que se note.
"""

from dataclasses import replace
from datetime import date, datetime

from compartido.mes import Mes
from contextos.recurrentes.aplicacion.generacion import Candidato
from contextos.recurrentes.dominio.errores import (
    RecurrenteNoEncontrado,
    RecurrenteYaExiste,
    VersionDistinta,
)
from contextos.recurrentes.dominio.recurrente import Recurrente
from tests.unit.recurrentes.fabricas import INICIO

Clave = tuple[str, str]  # (usuario_id, id)


class RecurrentesEnMemoria:
    def __init__(self, ahora: datetime = INICIO) -> None:
        self.items: dict[Clave, Recurrente] = {}
        self.correlaciones: dict[Clave, str] = {}
        self.escrituras = 0
        self.ahora = ahora

    # --- RepositorioDeRecurrentes -----------------------------------------------------

    def crear(self, usuario_id: str, recurrente: Recurrente) -> None:
        clave = (usuario_id, recurrente.id)
        if clave in self.items:
            if self.items[clave] == recurrente:
                return
            raise RecurrenteYaExiste()
        self.items[clave] = recurrente
        self.escrituras += 1

    def obtener(self, usuario_id: str, id_: str) -> Recurrente | None:
        return self.items.get((usuario_id, id_))

    def guardar_edicion(
        self, usuario_id: str, recurrente: Recurrente, version_esperada: int
    ) -> None:
        clave = (usuario_id, recurrente.id)
        if self.items.get(clave) == recurrente:
            return
        self._comprobar_version(clave, version_esperada)
        self.items[clave] = recurrente
        self.escrituras += 1

    def eliminar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        clave = (usuario_id, id_)
        self._comprobar_version(clave, version_esperada)
        del self.items[clave]
        self.escrituras += 1

    def listar(self, usuario_id: str, *, limite: int) -> list[Recurrente]:
        return [r for (u, _), r in sorted(self.items.items()) if u == usuario_id][:limite]

    # --- RepositorioDeGeneracion --------------------------------------------------------

    def del_dia(self, dia_del_mes: int) -> list[Candidato]:
        return [
            Candidato(u, i)
            for (u, i), r in sorted(self.items.items())
            if r.datos.dia_del_mes == dia_del_mes
        ]

    def marcar(
        self,
        candidato: Candidato,
        dia_del_mes: int,
        mes: Mes,
        fecha: date,
        correlation_id: str,
        creado_hasta: datetime,
    ) -> bool:
        clave = (candidato.usuario_id, candidato.id)
        actual = self.items.get(clave)
        if (
            actual is None
            or not actual.datos.activo
            or actual.datos.dia_del_mes != dia_del_mes
            or actual.creado_en > creado_hasta
            or (actual.ultimo_mes_generado is not None and actual.ultimo_mes_generado >= mes)
        ):
            return False
        self.items[clave] = replace(
            actual,
            ultimo_mes_generado=mes,
            ultima_fecha_generada=fecha,
            version=actual.version + 1,
            actualizado_en=max(self.ahora, actual.actualizado_en),
        )
        self.correlaciones[clave] = correlation_id
        return True

    def _comprobar_version(self, clave: Clave, version_esperada: int) -> None:
        actual = self.items.get(clave)
        if actual is None:
            raise RecurrenteNoEncontrado()
        if actual.version != version_esperada:
            raise VersionDistinta()
