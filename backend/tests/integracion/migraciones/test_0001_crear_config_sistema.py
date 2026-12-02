"""La migración 0001 crea SISTEMA/CONFIG y es idempotente por sí sola."""

from pathlib import Path

from mypy_boto3_dynamodb.service_resource import Table

import migraciones
from migraciones.motor.descubrir import ArchivoDeMigracion, descubrir


def migracion_0001() -> ArchivoDeMigracion:
    archivos = descubrir(Path(migraciones.__file__).parent)
    return next(a for a in archivos if a.numero == 1)


def config(tabla: Table) -> dict[str, object]:
    return dict(tabla.get_item(Key={"PK": "SISTEMA", "SK": "CONFIG"})["Item"])


def test_crea_el_item_config(tabla_datos: Table) -> None:
    migracion_0001().subir(tabla_datos)

    item = config(tabla_datos)
    assert item["tipoEntidad"] == "ConfiguracionSistema"
    assert item["schemaVersion"] == 1
    assert item["creadoPorMigracion"] == "0001"
    assert isinstance(item["creadoEn"], str)
    assert str(item["creadoEn"]).endswith("Z")


def test_ejecutarla_dos_veces_no_duplica_ni_sobrescribe(tabla_datos: Table) -> None:
    subir = migracion_0001().subir

    subir(tabla_datos)
    primera = config(tabla_datos)
    subir(tabla_datos)  # sin registro de por medio: la idempotencia es de la propia migración

    assert config(tabla_datos) == primera
    assert len(tabla_datos.scan()["Items"]) == 1
