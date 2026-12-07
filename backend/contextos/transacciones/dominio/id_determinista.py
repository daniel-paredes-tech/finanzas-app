"""IDs deterministas (ADR 0020, E7): los que no elige el cliente, sino el sistema.

- `IMP-<hash>`: una fila de un extracto importado (importacion).
- `REC-<recurrente>-<YYYY-MM>`: un recurrente de un mes (recurrentes, etapa 7).

Un ID así se puede volver a pedir (reimportar, el cron dos veces). Por eso, al borrar una
transacción con un ID determinista se deja una marca (`TXBORRADA#`) y no se recrea. Los IDs del
cliente son UUID v4 (la API lo exige): nunca empiezan por estos prefijos.
"""

PREFIJOS = ("IMP-", "REC-")


def es_id_determinista(id_: str) -> bool:
    return id_.startswith(PREFIJOS)
