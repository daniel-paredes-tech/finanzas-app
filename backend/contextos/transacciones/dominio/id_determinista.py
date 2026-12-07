"""IDs deterministas (ADR 0020, E7): los que no elige el cliente, sino el sistema.

- `IMP-<hash>`: una fila de un extracto importado (origen `IMPORTACION`).
- `REC-<recurrente>-<YYYY-MM>`: un recurrente de un mes (origen `RECURRENTE`, etapa 7).

Un ID así se puede volver a pedir (reimportar, el cron dos veces). Por eso, al crear una
transacción pedida se deja una guarda permanente del id (`TXID#`) y no se crea dos veces.
Los IDs del cliente son UUID v4 (la API lo exige): nunca empiezan por estos prefijos.

Cada prefijo va con **su** origen: un `IMP-` que dijera venir de un recurrente (o de la API)
mezclaría dos espacios de IDs que se pensaron separados.
"""

from contextos.transacciones.dominio.origen import Origen

PREFIJO_POR_ORIGEN = {Origen.IMPORTACION: "IMP-", Origen.RECURRENTE: "REC-"}
PREFIJOS = tuple(PREFIJO_POR_ORIGEN.values())


def es_id_determinista(id_: str) -> bool:
    return id_.startswith(PREFIJOS)


def id_cuadra_con_origen(id_: str, origen: Origen) -> bool:
    """Un origen del sistema exige su prefijo; los demás, un id sin prefijo del sistema."""
    esperado = PREFIJO_POR_ORIGEN.get(origen)
    if esperado is None:
        return not es_id_determinista(id_)
    return id_.startswith(esperado)
