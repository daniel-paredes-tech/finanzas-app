"""Reconciliar informes con transacciones: simular o aplicar.

**Por qué se lee primero informes y después transacciones.** Una copia o una entrada del índice
solo existe después de su `TX#` (outbox: el proyector escribe tras el evento). Leyendo informes
antes, toda copia vista tiene ya su `TX#` escrito, y la lectura consistente posterior lo ve,
salvo que se haya borrado o movido entre medias, y entonces la lápida también es correcta. Al
revés, una transacción creada entre las dos lecturas tendría copia pero no `TX#` en lo leído, y
se le pondría una lápida por error.

**Lápidas con la versión de lo que sobra.** La lápida lleva la `versionTx` de la propia copia o
entrada, con la condición de siempre (`versionTx <= :v`): si mientras tanto llega algo más nuevo,
la lápida no lo pisa.

Al aplicar, en este orden: lápidas, reescritura de cada transacción (como la 0002) y recálculo
de cada mes una sola vez.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import boto3

from contextos.informes.aplicacion.actualizar_indice_de_etiquetas import (
    ActualizarIndiceDeEtiquetas,
)
from contextos.informes.aplicacion.lapidas import VIDA_DE_UNA_LAPIDA
from contextos.informes.aplicacion.recalcular_resumen_del_mes import RecalcularResumenDelMes
from contextos.informes.aplicacion.repositorio_indice_etiquetas import EntradaDeEtiqueta
from contextos.informes.dominio.movimiento import Movimiento, Naturaleza, TipoMovimiento
from contextos.informes.infraestructura.reloj_sistema import ahora_utc
from contextos.informes.infraestructura.repositorio_copias_dynamodb import (
    RepositorioDeCopiasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_indice_etiquetas_dynamodb import (
    RepositorioDeIndiceDeEtiquetasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)
from migraciones.reconciliar_informes.diferencias import Diferencias, TransaccionViva, calcular
from migraciones.reconciliar_informes.lectura import leer_informes, leer_transacciones

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


@dataclass(frozen=True, slots=True)
class Informe:
    """Solo recuentos: ningún `sub`, importe ni etiqueta."""

    personas: int
    transacciones: int
    copias_sobrantes: int
    entradas_sobrantes: int
    copias_pendientes: int
    entradas_pendientes: int
    meses: int
    resumenes_reescritos: int | None
    """`None` al simular (no se recalcula nada)."""

    @property
    def al_dia(self) -> bool:
        """Copias y etiquetas al día. Los resúmenes no se comparan al simular: por eso, tras una
        alarma, se aplica siempre (recalcular un resumen que ya está bien no escribe nada)."""
        return not (
            self.copias_sobrantes
            or self.entradas_sobrantes
            or self.copias_pendientes
            or self.entradas_pendientes
        )


def reconciliar(
    tabla: Table, *, aplicar: bool, reloj: Callable[[], datetime] = ahora_utc
) -> Informe:
    informes = leer_informes(tabla)
    transacciones = leer_transacciones(tabla)
    diferencias = calcular(
        informes.copias, informes.entradas, transacciones, informes.meses_con_resumen
    )

    reescritos = _aplicar(tabla, diferencias, transacciones, reloj) if aplicar else None
    return Informe(
        personas=len({usuario for usuario, _ in diferencias.meses}),
        transacciones=len(transacciones),
        copias_sobrantes=len(diferencias.copias_sobrantes),
        entradas_sobrantes=len(diferencias.entradas_sobrantes),
        copias_pendientes=diferencias.copias_pendientes,
        entradas_pendientes=diferencias.entradas_pendientes,
        meses=len(diferencias.meses),
        resumenes_reescritos=reescritos,
    )


def _aplicar(
    tabla: Table,
    diferencias: Diferencias,
    transacciones: list[TransaccionViva],
    reloj: Callable[[], datetime],
) -> int:
    # Un cliente de bajo nivel propio (como en la 0002): el de `tabla.meta.client` volvería a
    # convertir los tipos que ya envían los repositorios.
    cliente = boto3.client("dynamodb", region_name=tabla.meta.client.meta.region_name)
    copias = RepositorioDeCopiasDynamoDB(cliente, tabla.name)
    indice = RepositorioDeIndiceDeEtiquetasDynamoDB(cliente, tabla.name)
    etiquetas = ActualizarIndiceDeEtiquetas(indice, reloj)
    recalcular = RecalcularResumenDelMes(
        RepositorioDeResumenesDynamoDB(cliente, tabla.name), copias, reloj
    )

    ahora = reloj()
    expira_en = ahora + VIDA_DE_UNA_LAPIDA
    for copia in diferencias.copias_sobrantes:
        copias.marcar_eliminado(copia.usuario, copia.movimiento, ahora, expira_en)
    for sobrante in diferencias.entradas_sobrantes:
        e = sobrante.entrada
        indice.desindexar(sobrante.usuario, e.etiqueta, _clave_de(e), e.version, ahora, expira_en)
    for t in transacciones:
        copias.guardar(t.usuario, t.cambio.transaccion.movimiento, reloj())
        etiquetas.ejecutar(t.usuario, t.cambio)
    return sum(1 for usuario, mes in diferencias.meses if recalcular.ejecutar(usuario, mes))


def _clave_de(entrada: EntradaDeEtiqueta) -> Movimiento:
    """`desindexar` solo usa la fecha y el id del movimiento (la clave de la entrada) y recibe la
    versión aparte. La categoría y el método de pago no se guardan en el índice: se rellenan con
    un código válido que no llega a escribirse."""
    gasto = entrada.tipo is TipoMovimiento.GASTO
    return Movimiento(
        id=entrada.id,
        fecha=entrada.fecha,
        version=entrada.version,
        tipo=entrada.tipo,
        importe_centimos=entrada.importe_centimos,
        categoria="RECONCILIACION",
        metodo_pago="RECONCILIACION",
        naturaleza=Naturaleza.VARIABLE if gasto else None,
    )
