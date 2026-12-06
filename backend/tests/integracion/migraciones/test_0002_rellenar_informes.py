"""Migración 0002: rellena informes con las transacciones existentes (ADR 0017, decisión 6).

Las transacciones se escriben con el repositorio real de transacciones; lo que deja la
migración se compara con lo que dejaría el camino de los eventos.
"""

import importlib
from datetime import date, timedelta
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from compartido.mes import Mes
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.infraestructura.repositorio_copias_dynamodb import (
    RepositorioDeCopiasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_indice_etiquetas_dynamodb import (
    RepositorioDeIndiceDeEtiquetasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from tests.unit.transacciones.aplicacion.fabricas import (
    ID,
    INICIO,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    datos,
)

migracion = importlib.import_module("migraciones.0002_rellenar_informes")
DICIEMBRE, NOVIEMBRE = Mes(2026, 12), Mes(2026, 11)


def cliente(tabla: Table) -> DynamoDBClient:
    """Un cliente de bajo nivel (el de `tabla.meta.client` convierte los tipos otra vez)."""
    return boto3.client("dynamodb", region_name=tabla.meta.client.meta.region_name)


def transacciones(tabla: Table) -> RepositorioDeTransaccionesDynamoDB:
    return RepositorioDeTransaccionesDynamoDB(cliente(tabla), tabla.name)


def resumen(tabla: Table, mes: Mes, usuario: str = USUARIO) -> ResumenMensual | None:
    guardado = RepositorioDeResumenesDynamoDB(cliente(tabla), tabla.name).obtener(usuario, mes)
    return None if guardado is None else guardado.resumen


def items(tabla: Table) -> list[dict[str, Any]]:
    return sorted(tabla.scan(ConsistentRead=True)["Items"], key=lambda i: (i["PK"], i["SK"]))


def test_crea_copias_etiquetas_y_resumenes(tabla_datos: Table) -> None:
    repo = transacciones(tabla_datos)
    cena = Transaccion.registrar(ID, datos(etiquetas=["viaje"], nota="Ana"), INICIO)
    editada = cena.editar(datos(importe_centimos=999, etiquetas=["viaje"]), INICIO)
    repo.crear(USUARIO, cena)
    repo.guardar_edicion(USUARIO, date(2026, 12, 3), editada, 1)
    nomina = Transaccion.registrar(
        OTRO_ID,
        datos(
            fecha="2026-11-28",
            tipo="INGRESO",
            categoria="NOMINA",
            importe_centimos=200000,
            naturaleza_gasto=None,
            etiquetas=[],
        ),
        INICIO,
    )
    repo.crear(USUARIO, nomina)
    repo.crear(OTRO_USUARIO, Transaccion.registrar(ID, datos(importe_centimos=5), INICIO))

    migracion.subir(tabla_datos)

    copias = RepositorioDeCopiasDynamoDB(cliente(tabla_datos), tabla_datos.name)
    assert [m.version for m in copias.movimientos_del_mes(USUARIO, DICIEMBRE)] == [2]
    assert resumen(tabla_datos, DICIEMBRE) is not None
    assert resumen(tabla_datos, DICIEMBRE).gastos == 999  # type: ignore[union-attr]
    assert resumen(tabla_datos, NOVIEMBRE).ingresos == 200000  # type: ignore[union-attr]
    assert resumen(tabla_datos, DICIEMBRE, OTRO_USUARIO).gastos == 5  # type: ignore[union-attr]
    indice = RepositorioDeIndiceDeEtiquetasDynamoDB(cliente(tabla_datos), tabla_datos.name)
    assert [e.importe_centimos for e in indice.con_etiqueta(USUARIO, "viaje")] == [999]
    # Lo de transacciones no se toca, y la nota no llega a ningún ítem de informes.
    assert sum(1 for i in items(tabla_datos) if str(i["SK"]).startswith("TX#")) == 3
    assert not any(
        "Ana" in str(i) for i in items(tabla_datos) if not str(i["SK"]).startswith("TX#")
    )


def test_ejecutarla_dos_veces_no_cambia_nada(tabla_datos: Table) -> None:
    repo = transacciones(tabla_datos)
    repo.crear(USUARIO, Transaccion.registrar(ID, datos(etiquetas=["viaje"]), INICIO))
    migracion.subir(tabla_datos)
    antes = items(tabla_datos)

    migracion.subir(tabla_datos)

    assert items(tabla_datos) == antes  # ni siquiera recalculadoEn ni la versión del resumen


def test_no_pisa_lo_que_ya_han_escrito_los_proyectores(tabla_datos: Table) -> None:
    """Si un evento más nuevo llegó antes (copia v3), la migración (que lee v2) no la pisa."""
    repo = transacciones(tabla_datos)
    original = Transaccion.registrar(ID, datos(), INICIO)
    repo.crear(USUARIO, original)
    v2 = original.editar(datos(importe_centimos=999), INICIO + timedelta(minutes=1))
    repo.guardar_edicion(USUARIO, date(2026, 12, 3), v2, 1)
    copias = RepositorioDeCopiasDynamoDB(cliente(tabla_datos), tabla_datos.name)
    from tests.unit.informes.falsos import movimiento

    v3 = movimiento(ID, version=3, importe_centimos=7)
    copias.guardar(USUARIO, v3, INICIO)

    migracion.subir(tabla_datos)

    assert copias.movimientos_del_mes(USUARIO, DICIEMBRE) == [v3]


def test_una_tabla_sin_transacciones_no_escribe_nada(tabla_datos: Table) -> None:
    migracion.subir(tabla_datos)

    assert items(tabla_datos) == []


def test_un_tx_corrupto_para_sin_mostrar_datos(tabla_datos: Table) -> None:
    tabla_datos.put_item(
        Item={
            "PK": f"USER#{USUARIO}",
            "SK": "TX#2026-12-03#roto",
            "tipoEntidad": "Transaccion",
            "schemaVersion": 1,
            "importeCentimos": 987654,
        }
    )

    with pytest.raises(migracion.TransaccionIlegible) as error:
        migracion.subir(tabla_datos)

    assert "987654" not in str(error.value) and USUARIO not in str(error.value)
    assert error.value.__cause__ is None


def test_recorre_todas_las_paginas_del_scan(
    tabla_datos: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = transacciones(tabla_datos)
    for n in range(5):
        repo.crear(
            USUARIO,
            Transaccion.registrar(f"6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5{n}", datos(), INICIO),
        )
    escanear = tabla_datos.scan

    def a_paginas_de_2(**argumentos: Any) -> Any:
        return escanear(**argumentos, Limit=2)

    monkeypatch.setattr(tabla_datos, "scan", a_paginas_de_2)

    migracion.subir(tabla_datos)

    assert resumen(tabla_datos, DICIEMBRE).num_transacciones == 5  # type: ignore[union-attr]
