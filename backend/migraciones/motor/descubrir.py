"""Lee la carpeta de migraciones y carga cada archivo `NNNN_descripcion.py`.

Un módulo de Python no puede empezar por un dígito (`import 0001_x` es un error de sintaxis),
así que cada archivo se carga desde su ruta con importlib.
"""

import importlib.util
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

_NOMBRE = re.compile(r"(?P<numero>[0-9]{4})_[a-z0-9]+(?:_[a-z0-9]+)*\.py")


class ArchivoDeMigracionInvalido(Exception):
    """Un archivo de migración tiene mal el nombre o le falta DESCRIPCION o subir()."""


@dataclass(frozen=True, slots=True)
class ArchivoDeMigracion:
    numero: int
    descripcion: str
    subir: Callable[..., None]
    """La función del archivo, tal cual: la entrada le ata la tabla antes de usarla."""
    ruta: Path


def descubrir(carpeta: Path) -> list[ArchivoDeMigracion]:
    """Migraciones de la carpeta, ordenadas por número.

    Ignora los archivos que no empiezan por un dígito (`__init__.py`, módulos auxiliares).
    Los que sí empiezan por un dígito deben tener el formato exacto: si no, es un error,
    para que una errata no deje una migración sin ejecutar sin avisar.
    No comprueba huecos ni repetidos: eso lo hace el caso de uso.
    """
    archivos = []
    for ruta in sorted(carpeta.iterdir()):
        if not ruta.name[:1].isdigit():
            continue
        coincidencia = _NOMBRE.fullmatch(ruta.name)
        if coincidencia is None:
            raise ArchivoDeMigracionInvalido(
                f"{ruta.name}: el nombre debe ser NNNN_descripcion.py "
                "(4 dígitos, guion bajo y minúsculas, números o guiones bajos)."
            )
        archivos.append(_cargar(ruta, int(coincidencia["numero"])))
    return sorted(archivos, key=lambda a: a.numero)


def _cargar(ruta: Path, numero: int) -> ArchivoDeMigracion:
    modulo = _importar(ruta)

    descripcion = getattr(modulo, "DESCRIPCION", None)
    if not isinstance(descripcion, str) or not descripcion.strip():
        raise ArchivoDeMigracionInvalido(f"{ruta.name}: falta DESCRIPCION (un texto no vacío).")

    subir = getattr(modulo, "subir", None)
    if not callable(subir):
        raise ArchivoDeMigracionInvalido(f"{ruta.name}: falta la función subir(tabla).")

    return ArchivoDeMigracion(numero=numero, descripcion=descripcion, subir=subir, ruta=ruta)


def _importar(ruta: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"migraciones._archivo_{ruta.stem}", ruta)
    if spec is None or spec.loader is None:
        raise ArchivoDeMigracionInvalido(f"{ruta.name}: no se puede cargar como módulo.")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo
