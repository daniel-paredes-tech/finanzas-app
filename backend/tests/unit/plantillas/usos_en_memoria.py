"""Puerto falso de los usos de plantillas, con la misma semántica que el adaptador de DynamoDB.

tests/integracion/plantillas/ pasa la misma batería por este falso y por el real, para que el
falso no mienta (como en informes).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from contextos.plantillas.aplicacion.repositorio_usos import ConteoCambiado, ConteoGuardado
from contextos.plantillas.dominio.uso import UsoDePlantilla


@dataclass
class _Marca:
    version_tx: int
    eliminada: bool


class UsosEnMemoria:
    def __init__(self) -> None:
        self.marcas: dict[tuple[str, str, str], _Marca] = {}
        self.conteos: dict[tuple[str, str], ConteoGuardado] = {}
        # Para simular otro recálculo que escribe entre la lectura y la escritura.
        self.antes_de_guardar_conteo: list[ConteoGuardado] = []

    def registrar_uso(self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime) -> None:
        clave = (usuario_id, uso.id_plantilla, uso.id_transaccion)
        actual = self.marcas.get(clave)
        if actual is None or actual.version_tx < uso.version_tx:
            self.marcas[clave] = _Marca(uso.version_tx, eliminada=False)

    def marcar_eliminado(
        self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime, expira_en: datetime
    ) -> None:
        clave = (usuario_id, uso.id_plantilla, uso.id_transaccion)
        actual = self.marcas.get(clave)
        if actual is None or actual.version_tx <= uso.version_tx:
            self.marcas[clave] = _Marca(uso.version_tx, eliminada=True)

    def contar_vivos(self, usuario_id: str, id_plantilla: str) -> int:
        return sum(
            1
            for (u, p, _), marca in self.marcas.items()
            if u == usuario_id and p == id_plantilla and not marca.eliminada
        )

    def obtener_conteo(self, usuario_id: str, id_plantilla: str) -> ConteoGuardado | None:
        return self.conteos.get((usuario_id, id_plantilla))

    def guardar_conteo(
        self,
        usuario_id: str,
        id_plantilla: str,
        conteo: ConteoGuardado,
        version_esperada: int | None,
        ahora: datetime,
    ) -> None:
        if self.antes_de_guardar_conteo:
            self.conteos[(usuario_id, id_plantilla)] = self.antes_de_guardar_conteo.pop(0)
        actual = self.conteos.get((usuario_id, id_plantilla))
        if (None if actual is None else actual.version) != version_esperada:
            raise ConteoCambiado()
        self.conteos[(usuario_id, id_plantilla)] = conteo

    def conteos_del_usuario(self, usuario_id: str) -> dict[str, int]:
        return {p: c.usos for (u, p), c in self.conteos.items() if u == usuario_id}
