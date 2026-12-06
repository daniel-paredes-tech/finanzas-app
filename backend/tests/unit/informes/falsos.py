"""Puertos falsos de informes, con la misma semántica que los adaptadores de DynamoDB.

tests/integracion/informes/ pasa la misma batería por estos falsos y por los reales, para que
los falsos no mientan.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

from compartido.mes import Mes
from contextos.informes.aplicacion.repositorio_indice_etiquetas import EntradaDeEtiqueta
from contextos.informes.aplicacion.repositorio_resumenes import ResumenCambiado, ResumenGuardado
from contextos.informes.dominio.movimiento import Movimiento, Naturaleza, TipoMovimiento

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
AHORA = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)
DICIEMBRE = Mes(2026, 12)


def movimiento(id_: str = "tx-1", **cambios: object) -> Movimiento:
    valores: dict[str, object] = {
        "id": id_,
        "fecha": date(2026, 12, 3),
        "version": 1,
        "tipo": TipoMovimiento.GASTO,
        "importe_centimos": 1250,
        "categoria": "RESTAURANTES",
        "metodo_pago": "TARJETA",
        "naturaleza": Naturaleza.VARIABLE,
    }
    valores |= cambios
    if valores["tipo"] is TipoMovimiento.INGRESO and "naturaleza" not in cambios:
        valores["naturaleza"] = None
    return Movimiento(**valores)  # type: ignore[arg-type]


@dataclass
class _Copia:
    movimiento: Movimiento
    eliminada: bool


class CopiasEnMemoria:
    def __init__(self) -> None:
        self.copias: dict[tuple[str, Mes, str], _Copia] = {}

    def guardar(self, usuario_id: str, movimiento: Movimiento, ahora: datetime) -> None:
        clave = (usuario_id, movimiento.mes, movimiento.id)
        actual = self.copias.get(clave)
        if actual is None or actual.movimiento.version < movimiento.version:
            self.copias[clave] = _Copia(movimiento, eliminada=False)

    def marcar_eliminado(
        self, usuario_id: str, movimiento: Movimiento, ahora: datetime, expira_en: datetime
    ) -> None:
        clave = (usuario_id, movimiento.mes, movimiento.id)
        actual = self.copias.get(clave)
        if actual is None or actual.movimiento.version <= movimiento.version:
            self.copias[clave] = _Copia(movimiento, eliminada=True)

    def movimientos_del_mes(self, usuario_id: str, mes: Mes) -> list[Movimiento]:
        return sorted(
            (
                c.movimiento
                for (u, m, _), c in self.copias.items()
                if u == usuario_id and m == mes and not c.eliminada
            ),
            key=lambda m: m.id,
        )


class ResumenesEnMemoria:
    def __init__(self) -> None:
        self.guardados: dict[tuple[str, Mes], ResumenGuardado] = {}
        self.escrituras = 0
        # Se llama justo antes de comprobar la versión: simula otro recálculo entre medias.
        self.antes_de_guardar: Callable[[], None] | None = None

    def obtener(self, usuario_id: str, mes: Mes) -> ResumenGuardado | None:
        return self.guardados.get((usuario_id, mes))

    def guardar(
        self, usuario_id: str, guardado: ResumenGuardado, version_esperada: int | None
    ) -> None:
        if self.antes_de_guardar is not None:
            accion, self.antes_de_guardar = self.antes_de_guardar, None
            accion()
        actual = self.guardados.get((usuario_id, guardado.resumen.mes))
        if (None if actual is None else actual.version) != version_esperada:
            raise ResumenCambiado()
        self.guardados[(usuario_id, guardado.resumen.mes)] = guardado
        self.escrituras += 1

    def listar(self, usuario_id: str, desde: Mes, hasta: Mes) -> list[ResumenGuardado]:
        return [
            g
            for (u, m), g in sorted(self.guardados.items(), key=lambda par: par[0][1])
            if u == usuario_id and desde <= m <= hasta
        ]


class RelojFalso:
    def __init__(self, inicio: datetime = AHORA) -> None:
        self.actual = inicio

    def __call__(self) -> datetime:
        return self.actual


@dataclass
class _Entrada:
    version: int
    entrada: EntradaDeEtiqueta | None  # None = lápida


class IndiceEnMemoria:
    def __init__(self) -> None:
        self.entradas: dict[tuple[str, str, date, str], _Entrada] = {}

    def indexar(
        self, usuario_id: str, etiqueta: str, movimiento: Movimiento, ahora: datetime
    ) -> None:
        clave = (usuario_id, etiqueta, movimiento.fecha, movimiento.id)
        actual = self.entradas.get(clave)
        if actual is None or actual.version < movimiento.version:
            self.entradas[clave] = _Entrada(
                movimiento.version,
                EntradaDeEtiqueta(
                    etiqueta,
                    movimiento.fecha,
                    movimiento.id,
                    movimiento.version,
                    movimiento.tipo,
                    movimiento.importe_centimos,
                ),
            )

    def desindexar(
        self,
        usuario_id: str,
        etiqueta: str,
        movimiento: Movimiento,
        version: int,
        ahora: datetime,
        expira_en: datetime,
    ) -> None:
        clave = (usuario_id, etiqueta, movimiento.fecha, movimiento.id)
        actual = self.entradas.get(clave)
        if actual is None or actual.version <= version:
            self.entradas[clave] = _Entrada(version, None)

    def con_etiqueta(self, usuario_id: str, etiqueta: str) -> list[EntradaDeEtiqueta]:
        return [
            e.entrada
            for (u, et, _, _), e in sorted(self.entradas.items(), key=lambda par: par[0])
            if u == usuario_id and et == etiqueta and e.entrada is not None
        ]
