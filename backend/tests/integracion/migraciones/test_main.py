"""`python -m migraciones` de principio a fin contra DynamoDB simulado (moto).

Es el criterio de "terminado" de la etapa 1, antes de probarlo en AWS: la migración se
registra una sola vez aunque se ejecute dos.
"""

from pathlib import Path

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from migraciones.__main__ import main

REGION = "eu-south-2"  # la del fixture tabla_datos (tests/integracion/conftest.py)
CUENTA_DE_MOTO = "123456789012"


def si(_: str) -> str:
    return "s"


@pytest.fixture
def entorno(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Table:
    """Lo que exporta scripts/migrar.sh: la tabla y la región del proyecto."""
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("AWS_REGION", REGION)
    monkeypatch.delenv("CUENTA_AWS_ESPERADA", raising=False)
    return tabla_datos


def claves(tabla: Table) -> list[str]:
    return sorted(str(item["SK"]) for item in tabla.scan()["Items"])


def test_ejecutar_dos_veces_registra_una_sola_vez(
    entorno: Table, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([], preguntar=si) == 0
    primera = capsys.readouterr().out
    registro = entorno.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0001"})["Item"]

    assert main([], preguntar=si) == 0
    segunda = capsys.readouterr().out

    assert claves(entorno) == ["CONFIG", "MIGRACION#0001", "MIGRACION#0002"]
    # El registro no se ha reescrito: misma hora de aplicación.
    assert entorno.get_item(Key={"PK": "SISTEMA", "SK": "MIGRACION#0001"})["Item"] == registro
    assert "Aplicada 0001" in primera
    assert "Nada que aplicar" in segunda


def test_simular_no_escribe_nada(entorno: Table, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--simular"]) == 0

    assert claves(entorno) == []
    salida = capsys.readouterr().out
    assert "Pendiente 0001" in salida and "Pendiente 0002" in salida


def test_usa_aws_region_aunque_aws_default_region_diga_otra(
    entorno: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # boto3 elige la región con AWS_DEFAULT_REGION (o el perfil), no con AWS_REGION.
    # Una AWS_DEFAULT_REGION olvidada en la terminal no debe desviar las migraciones.
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    assert main([], preguntar=si) == 0

    assert claves(entorno) == ["CONFIG", "MIGRACION#0001", "MIGRACION#0002"]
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

    assert main([], preguntar=si) == 2
    assert variable in capsys.readouterr().err
    assert claves(entorno) == []


# --- Protecciones antes de escribir (seguridad, R1) ----------------------------------------


@pytest.mark.parametrize("respuesta", ["", "n", "no", "sí", "S ", "yes"])
def test_sin_un_si_explicito_no_se_aplica_nada(
    entorno: Table, capsys: pytest.CaptureFixture[str], respuesta: str
) -> None:
    preguntas: list[str] = []

    def preguntar(texto: str) -> str:
        preguntas.append(texto)
        return respuesta

    resultado = main([], preguntar=preguntar)

    if respuesta.strip().lower() == "s":
        assert resultado == 0
        return
    assert resultado == 1
    assert claves(entorno) == []
    assert len(preguntas) == 1
    assert CUENTA_DE_MOTO in preguntas[0] and entorno.name in preguntas[0]
    assert "No se ha ejecutado nada" in capsys.readouterr().out


def test_sin_pendientes_no_pregunta(entorno: Table) -> None:
    assert main([], preguntar=si) == 0

    def no_preguntes(_: str) -> str:
        raise AssertionError("sin pendientes no hay nada que confirmar")

    assert main([], preguntar=no_preguntes) == 0


def test_simular_no_pregunta(entorno: Table) -> None:
    def no_preguntes(_: str) -> str:
        raise AssertionError("simular no escribe: no hay nada que confirmar")

    assert main(["--simular"], preguntar=no_preguntes) == 0


def test_otra_cuenta_que_la_esperada_no_hace_nada(
    entorno: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CUENTA_AWS_ESPERADA", "999999999999")

    assert main([], preguntar=si) == 1

    assert claves(entorno) == []
    assert "CUENTA_AWS_ESPERADA" in capsys.readouterr().err


def test_la_cuenta_esperada_deja_seguir_sin_aviso(
    entorno: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CUENTA_AWS_ESPERADA", CUENTA_DE_MOTO)

    assert main([], preguntar=si) == 0

    assert "MIGRACION#0002" in claves(entorno)
    assert "Aviso" not in capsys.readouterr().out


def test_sin_cuenta_esperada_avisa(entorno: Table, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([], preguntar=si) == 0

    assert "CUENTA_AWS_ESPERADA no está definida" in capsys.readouterr().out


def test_un_fallo_muestra_el_tipo_de_la_causa_y_no_su_mensaje(
    entorno: Table, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import migraciones.__main__ as entrada
    from migraciones.motor.descubrir import ArchivoDeMigracion

    def falla(_: object) -> None:
        raise ValueError("importe 987654 de USER#secreto")

    archivo = ArchivoDeMigracion(1, "falla a propósito", falla, Path("0001_falla.py"))
    monkeypatch.setattr(entrada, "descubrir", lambda _: [archivo])

    assert main([], preguntar=si) == 1

    error = capsys.readouterr().err
    assert "Causa: ValueError" in error
    assert "987654" not in error and "secreto" not in error
