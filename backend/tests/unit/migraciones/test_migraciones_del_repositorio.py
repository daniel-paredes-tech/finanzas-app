"""Las migraciones reales de backend/migraciones/ son coherentes (sin tocar AWS).

Si alguien añade 0003 sin 0002, o un archivo sin DESCRIPCION, falla aquí y no en AWS.
"""

import sys
from pathlib import Path

import pytest

import migraciones
from migraciones.motor.aplicar_pendientes import AplicarMigracionesPendientes
from migraciones.motor.descubrir import descubrir
from migraciones.motor.migracion import Migracion

CARPETA = Path(migraciones.__file__).parent


class RegistroVacio:
    def aplicadas(self) -> set[int]:
        return set()

    def registrar(self, numero: int, descripcion: str) -> bool:
        raise AssertionError("simular no debe registrar nada")


def test_hay_al_menos_una_migracion() -> None:
    assert descubrir(CARPETA)


def test_son_contiguas_desde_0001_y_todas_se_pueden_cargar() -> None:
    archivos = descubrir(CARPETA)
    sin_ejecutar = [Migracion(a.numero, a.descripcion, lambda: None) for a in archivos]

    informe = AplicarMigracionesPendientes(RegistroVacio()).ejecutar(sin_ejecutar, simular=True)

    assert informe.pendientes == tuple(range(1, len(archivos) + 1))


def test_importar_las_migraciones_no_toca_aws(monkeypatch: pytest.MonkeyPatch) -> None:
    """Una migración no hace nada al importarse (seguridad, R1): descubrirlas solo las carga."""
    import boto3

    def prohibido(*_: object, **__: object) -> None:
        raise AssertionError("una migración ha usado AWS al importarse")

    for nombre in ("client", "resource", "Session"):
        monkeypatch.setattr(boto3, nombre, prohibido)
    for modulo in [m for m in sys.modules if m.startswith("migraciones.0")]:
        monkeypatch.delitem(sys.modules, modulo)

    assert descubrir(CARPETA)
