"""Tests del adaptador RegistroDeMigracionesDynamoDB contra DynamoDB simulado (moto)."""

from datetime import UTC, datetime

import boto3
import pytest
from botocore.exceptions import ClientError
from mypy_boto3_dynamodb.service_resource import Table

from compartido.upcasters import VersionDeEsquemaFutura
from migraciones.motor.registro_dynamodb import RegistroDeMigracionesDynamoDB

AHORA = datetime(2026, 12, 2, 22, 15, 0, tzinfo=UTC)


def registro(tabla: Table) -> RegistroDeMigracionesDynamoDB:
    return RegistroDeMigracionesDynamoDB(tabla, ahora=lambda: AHORA)


def test_una_tabla_sin_migraciones_no_tiene_ninguna_aplicada(tabla_datos: Table) -> None:
    assert registro(tabla_datos).aplicadas() == set()


def test_registrar_la_marca_como_aplicada(tabla_datos: Table) -> None:
    reg = registro(tabla_datos)

    assert reg.registrar(1, "primera") is True
    assert reg.aplicadas() == {1}


def test_registrar_dos_veces_la_misma_deja_un_solo_item(tabla_datos: Table) -> None:
    reg = registro(tabla_datos)

    assert reg.registrar(1, "primera") is True
    assert reg.registrar(1, "primera") is False  # attribute_not_exists(PK) la frena

    items = tabla_datos.scan()["Items"]
    assert len(items) == 1


def test_el_item_sigue_el_modelo_de_datos(tabla_datos: Table) -> None:
    registro(tabla_datos).registrar(7, "rellena algo")

    item = tabla_datos.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0007"})["Item"]

    assert item == {
        "PK": "SISTEMA",
        "SK": "MIGRACION#0007",
        "tipoEntidad": "Migracion",
        "schemaVersion": 1,
        "creadoEn": "2026-12-02T22:15:00Z",
        "actualizadoEn": "2026-12-02T22:15:00Z",
        "aplicadaEn": "2026-12-02T22:15:00Z",
        "descripcion": "rellena algo",
    }


def test_guarda_la_hora_en_utc_aunque_llegue_en_otra_zona(tabla_datos: Table) -> None:
    madrid = datetime.fromisoformat("2026-12-02T23:15:00+01:00")
    RegistroDeMigracionesDynamoDB(tabla_datos, ahora=lambda: madrid).registrar(1, "primera")

    item = tabla_datos.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0001"})["Item"]

    assert item["aplicadaEn"] == "2026-12-02T22:15:00Z"


def test_solo_cuenta_los_items_de_migracion(tabla_datos: Table) -> None:
    tabla_datos.put_item(
        Item={"PK": "SISTEMA", "SK": "CONFIG", "tipoEntidad": "ConfiguracionSistema"}
    )
    tabla_datos.put_item(Item={"PK": "USER#u1", "SK": "MIGRACION#0099"})  # otra PK
    reg = registro(tabla_datos)
    reg.registrar(1, "primera")
    reg.registrar(2, "segunda")

    assert reg.aplicadas() == {1, 2}


def test_lee_a_traves_de_la_cadena_de_upcasters(tabla_datos: Table) -> None:
    # Un ítem de una versión futura del registro no se interpreta a ciegas.
    tabla_datos.put_item(
        Item={
            "PK": "SISTEMA",
            "SK": "MIGRACION#0001",
            "tipoEntidad": "Migracion",
            "schemaVersion": 2,
        }
    )

    with pytest.raises(VersionDeEsquemaFutura):
        registro(tabla_datos).aplicadas()


def test_otros_errores_de_dynamodb_no_se_esconden(tabla_datos: Table) -> None:
    # Solo el fallo de la condición significa "ya estaba": cualquier otro error sube.
    inexistente = boto3.resource("dynamodb", region_name="eu-south-2").Table("no-existe")

    with pytest.raises(ClientError, match="ResourceNotFoundException"):
        registro(inexistente).registrar(1, "primera")
