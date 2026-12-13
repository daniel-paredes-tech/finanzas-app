"""Reconciliación de informes contra DynamoDB (moto): lápidas de lo que sobra, reescritura de lo
que falta y recálculo de los meses. Los eventos "perdidos" se simulan escribiendo con el
repositorio de transacciones sin pasar por los proyectores."""

from datetime import date, timedelta
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from compartido.mes import Mes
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
from migraciones.reconciliar_informes import __main__ as entrada
from migraciones.reconciliar_informes.lectura import ItemIlegible
from migraciones.reconciliar_informes.reconciliar import reconciliar
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, OTRO_ID, USUARIO, datos

DICIEMBRE, NOVIEMBRE = Mes(2026, 12), Mes(2026, 11)


def cliente(tabla: Table) -> DynamoDBClient:
    return boto3.client("dynamodb", region_name=tabla.meta.client.meta.region_name)


def items(tabla: Table) -> list[dict[str, Any]]:
    return sorted(tabla.scan(ConsistentRead=True)["Items"], key=lambda i: (i["PK"], i["SK"]))


def reloj() -> Any:
    return INICIO + timedelta(days=1)


@pytest.fixture
def transacciones(tabla_datos: Table) -> RepositorioDeTransaccionesDynamoDB:
    return RepositorioDeTransaccionesDynamoDB(cliente(tabla_datos), tabla_datos.name)


def gastos(tabla: Table, mes: Mes) -> int:
    guardado = RepositorioDeResumenesDynamoDB(cliente(tabla), tabla.name).obtener(USUARIO, mes)
    return 0 if guardado is None else guardado.resumen.gastos


def test_corrige_borrados_cambios_de_mes_y_etiquetas_quitadas(
    tabla_datos: Table, transacciones: RepositorioDeTransaccionesDynamoDB
) -> None:
    cena = Transaccion.registrar(ID, datos(etiquetas=["viaje"], importe_centimos=1000), INICIO)
    taxi = Transaccion.registrar(OTRO_ID, datos(etiquetas=["viaje"], importe_centimos=300), INICIO)
    transacciones.crear(USUARIO, cena)
    transacciones.crear(USUARIO, taxi)
    reconciliar(tabla_datos, aplicar=True, reloj=reloj)  # informes al día con las dos
    assert gastos(tabla_datos, DICIEMBRE) == 1300

    # Eventos perdidos: la cena se borra y el taxi se mueve a noviembre sin la etiqueta.
    transacciones.eliminar(USUARIO, date(2026, 12, 3), ID, 1)
    movido = taxi.editar(datos(fecha="2026-11-20", importe_centimos=300, etiquetas=[]), INICIO)
    transacciones.guardar_edicion(USUARIO, date(2026, 12, 3), movido, 1)

    simulado = reconciliar(tabla_datos, aplicar=False, reloj=reloj)
    assert (simulado.copias_sobrantes, simulado.entradas_sobrantes) == (2, 2)
    assert simulado.copias_pendientes == 1 and simulado.resumenes_reescritos is None
    assert gastos(tabla_datos, DICIEMBRE) == 1300  # simular no escribe

    aplicado = reconciliar(tabla_datos, aplicar=True, reloj=reloj)

    assert aplicado.resumenes_reescritos == 2
    assert gastos(tabla_datos, DICIEMBRE) == 0
    assert gastos(tabla_datos, NOVIEMBRE) == 300
    copias = RepositorioDeCopiasDynamoDB(cliente(tabla_datos), tabla_datos.name)
    assert copias.movimientos_del_mes(USUARIO, DICIEMBRE) == []
    indice = RepositorioDeIndiceDeEtiquetasDynamoDB(cliente(tabla_datos), tabla_datos.name)
    assert indice.con_etiqueta(USUARIO, "viaje") == []
    assert reconciliar(tabla_datos, aplicar=False, reloj=reloj).al_dia


def test_aplicar_dos_veces_no_cambia_nada(
    tabla_datos: Table, transacciones: RepositorioDeTransaccionesDynamoDB
) -> None:
    transacciones.crear(USUARIO, Transaccion.registrar(ID, datos(etiquetas=["viaje"]), INICIO))
    reconciliar(tabla_datos, aplicar=True, reloj=reloj)
    transacciones.eliminar(USUARIO, date(2026, 12, 3), ID, 1)
    reconciliar(tabla_datos, aplicar=True, reloj=reloj)
    antes = items(tabla_datos)

    segunda = reconciliar(tabla_datos, aplicar=True, reloj=reloj)

    assert items(tabla_datos) == antes
    assert segunda.al_dia and segunda.resumenes_reescritos == 0


def test_recalcula_un_mes_con_resumen_y_solo_lapidas(
    tabla_datos: Table, transacciones: RepositorioDeTransaccionesDynamoDB
) -> None:
    """El proyector dejó la lápida de la copia, pero el recálculo se perdió (a fallidos)."""
    cena = Transaccion.registrar(ID, datos(importe_centimos=1000), INICIO)
    transacciones.crear(USUARIO, cena)
    reconciliar(tabla_datos, aplicar=True, reloj=reloj)
    transacciones.eliminar(USUARIO, date(2026, 12, 3), ID, 1)
    copias = RepositorioDeCopiasDynamoDB(cliente(tabla_datos), tabla_datos.name)
    (copia,) = copias.movimientos_del_mes(USUARIO, DICIEMBRE)
    copias.marcar_eliminado(USUARIO, copia, reloj(), reloj() + timedelta(days=30))
    assert gastos(tabla_datos, DICIEMBRE) == 1000  # el resumen sigue contando lo borrado

    informe = reconciliar(tabla_datos, aplicar=True, reloj=reloj)

    assert informe.resumenes_reescritos == 1
    assert gastos(tabla_datos, DICIEMBRE) == 0


def test_la_lapida_de_una_etiqueta_no_lleva_la_categoria_de_relleno(
    tabla_datos: Table, transacciones: RepositorioDeTransaccionesDynamoDB
) -> None:
    transacciones.crear(USUARIO, Transaccion.registrar(ID, datos(etiquetas=["viaje"]), INICIO))
    reconciliar(tabla_datos, aplicar=True, reloj=reloj)
    transacciones.eliminar(USUARIO, date(2026, 12, 3), ID, 1)

    reconciliar(tabla_datos, aplicar=True, reloj=reloj)

    (lapida,) = [i for i in items(tabla_datos) if str(i["SK"]).startswith("TAG#")]
    assert lapida["eliminada"] is True
    assert "RECONCILIACION" not in str(lapida)


def test_una_tabla_vacia_no_escribe_nada(tabla_datos: Table) -> None:
    informe = reconciliar(tabla_datos, aplicar=True, reloj=reloj)

    assert informe.al_dia and informe.meses == 0
    assert items(tabla_datos) == []


def test_un_item_de_informes_corrupto_para_sin_mostrar_datos(tabla_datos: Table) -> None:
    tabla_datos.put_item(
        Item={
            "PK": f"USER#{USUARIO}",
            "SK": f"INFTX#2026-12#{ID}",
            "tipoEntidad": "CopiaTransaccion",
            "schemaVersion": 1,
            "importeCentimos": 987654,
        }
    )

    with pytest.raises(ItemIlegible) as error:
        reconciliar(tabla_datos, aplicar=False, reloj=reloj)

    assert "987654" not in str(error.value) and USUARIO not in str(error.value)
    assert error.value.__cause__ is None


def test_la_entrada_simula_por_defecto_y_aplica_solo_con_s(
    tabla_datos: Table,
    transacciones: RepositorioDeTransaccionesDynamoDB,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("AWS_REGION", tabla_datos.meta.client.meta.region_name)
    monkeypatch.delenv("CUENTA_AWS_ESPERADA", raising=False)
    transacciones.crear(USUARIO, Transaccion.registrar(ID, datos(), INICIO))

    assert entrada.main([]) == 0
    assert entrada.main(["--aplicar"], preguntar=lambda _: "n") == 1
    assert gastos(tabla_datos, DICIEMBRE) == 0
    assert entrada.main(["--aplicar"], preguntar=lambda _: "s") == 0
    assert gastos(tabla_datos, DICIEMBRE) == 1250

    salida = capsys.readouterr().out
    assert "Simulación" in salida and USUARIO not in salida


def test_la_entrada_no_hace_nada_en_otra_cuenta(
    tabla_datos: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("AWS_REGION", tabla_datos.meta.client.meta.region_name)
    monkeypatch.setenv("CUENTA_AWS_ESPERADA", "000000000000")

    assert entrada.main(["--aplicar"], preguntar=lambda _: "s") == 1
