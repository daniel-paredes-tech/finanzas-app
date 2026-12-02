"""`python -m migraciones` de principio a fin contra DynamoDB simulado (moto).

Es el criterio de "terminado" de la etapa 1, antes de probarlo en AWS: la migración se
registra una sola vez aunque se ejecute dos.
"""

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from migraciones.__main__ import main

REGION = "eu-south-2"  # la del fixture tabla_datos (tests/integracion/conftest.py)


@pytest.fixture
def entorno(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Table:
    """Lo que exporta scripts/migrar.sh: la tabla y la región del proyecto."""
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("AWS_REGION", REGION)
    return tabla_datos


def claves(tabla: Table) -> list[str]:
    return sorted(str(item["SK"]) for item in tabla.scan()["Items"])


def test_ejecutar_dos_veces_registra_una_sola_vez(
    entorno: Table, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([]) == 0
    primera = capsys.readouterr().out
    registro = entorno.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0001"})["Item"]

    assert main([]) == 0
    segunda = capsys.readouterr().out

    assert claves(entorno) == ["CONFIG", "MIGRACION#0001"]
    # El registro no se ha reescrito: misma hora de aplicación.
    assert entorno.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0001"})["Item"] == registro
    assert "Aplicada 0001" in primera
    assert "Nada que aplicar" in segunda


def test_simular_no_escribe_nada(entorno: Table, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--simular"]) == 0

    assert claves(entorno) == []
    assert "Pendiente 0001" in capsys.readouterr().out


def test_usa_aws_region_aunque_aws_default_region_diga_otra(
    entorno: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # boto3 elige la región con AWS_DEFAULT_REGION (o el perfil), no con AWS_REGION.
    # Una AWS_DEFAULT_REGION olvidada en la terminal no debe desviar las migraciones.
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    assert main([]) == 0

    assert claves(entorno) == ["CONFIG", "MIGRACION#0001"]
    assert f"Región: {REGION}" in capsys.readouterr().out


def test_muestra_la_cuenta_y_la_region_que_usa_boto3(
    entorno: Table, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--simular"]) == 0

    salida = capsys.readouterr().out
    assert "Cuenta: 123456789012" in salida  # la cuenta de moto
    assert f"Región: {REGION}" in salida
    assert f"Tabla: {entorno.name}" in salida


@pytest.mark.parametrize("variable", ["TABLA_DATOS", "AWS_REGION"])
def test_sin_configuracion_termina_con_error_sin_tocar_aws(
    entorno: Table,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variable: str,
) -> None:
    monkeypatch.delenv(variable)

    assert main([]) == 2
    assert variable in capsys.readouterr().err
    assert claves(entorno) == []
