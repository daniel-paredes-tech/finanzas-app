"""`python -m migraciones` de principio a fin contra DynamoDB simulado (moto).

Es el criterio de "terminado" de la etapa 1, antes de probarlo en AWS: la migración se
registra una sola vez aunque se ejecute dos.
"""

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from migraciones.__main__ import main


def claves(tabla: Table) -> list[str]:
    return sorted(str(item["SK"]) for item in tabla.scan()["Items"])


def test_ejecutar_dos_veces_registra_una_sola_vez(
    tabla_datos: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)

    assert main([]) == 0
    primera = capsys.readouterr().out
    registro = tabla_datos.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0001"})["Item"]

    assert main([]) == 0
    segunda = capsys.readouterr().out

    assert claves(tabla_datos) == ["CONFIG", "MIGRACION#0001"]
    # El registro no se ha reescrito: misma hora de aplicación.
    assert tabla_datos.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0001"})["Item"] == registro
    assert "Aplicada 0001" in primera
    assert "Nada que aplicar" in segunda


def test_simular_no_escribe_nada(
    tabla_datos: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)

    assert main(["--simular"]) == 0

    assert claves(tabla_datos) == []
    assert "Pendiente 0001" in capsys.readouterr().out


def test_sin_tabla_configurada_termina_con_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("TABLA_DATOS", raising=False)

    assert main([]) == 2
    assert "TABLA_DATOS" in capsys.readouterr().err
