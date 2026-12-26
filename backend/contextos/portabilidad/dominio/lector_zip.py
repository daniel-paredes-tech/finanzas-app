"""El lector seguro del ZIP que sube la persona (plan 8, "ZIP bomb"; ADR 0036).

Todo en memoria, nunca a disco. Solo se lee `datos.json` (el CSV y el LEEME son para personas).
Antes de leer se miran las entradas (cuántas, sus nombres, cifrado, método y tamaño declarado);
al leer se cuentan los bytes **reales**, por trozos, porque el tamaño declarado puede mentir.

ZIP rehecho por el Mac (mantenimiento 05): Safari descomprime la descarga y el Finder, al volver a
comprimir, mete todo en una carpeta y añade metadatos en `__MACOSX/`. Se ignora `__MACOSX/` y se
acepta **una** carpeta común. Siguen fuera `..`, `\\`, rutas absolutas, carpetas anidadas o
distintas, y raíz y carpeta mezcladas. Nada se escribe a disco: solo se lee `datos.json`.
"""

from __future__ import annotations

import io
import json
import zipfile
import zlib
from typing import Any

from contextos.portabilidad.dominio.errores import ArchivoNoValido

NOMBRE_DATOS = "datos.json"
MAX_ENTRADAS = 10
MAX_BYTES_DATOS = 10 * 1024 * 1024
MAX_RELACION_DE_COMPRESION = 100
_TROZO = 64 * 1024
_METODOS = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})
_CIFRADO = 0x1
_METADATOS_DEL_MAC = "__MACOSX/"

MOTIVO_NO_ES_ZIP = "El archivo no es un ZIP de finanzas-app."
MOTIVO_SIN_DATOS = "El ZIP no contiene datos.json."
MOTIVO_ENTRADAS = "El ZIP tiene entradas que no se pueden leer con seguridad."
MOTIVO_DEMASIADO_GRANDE = "datos.json es demasiado grande."
MOTIVO_JSON = "datos.json no es un JSON válido."


def leer_datos(contenido: bytes) -> dict[str, Any]:
    """El objeto de `datos.json`, o `ArchivoNoValido` con un motivo fijo."""
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as zf:
            entrada = _entrada_de_datos(zf.infolist())
            texto = _leer_acotado(zf, entrada)
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        zlib.error,  # el directorio está bien, pero los datos comprimidos no
        NotImplementedError,
        OSError,
        EOFError,
    ):
        raise ArchivoNoValido(MOTIVO_NO_ES_ZIP) from None
    return _json(texto)


def _entrada_de_datos(entradas: list[zipfile.ZipInfo]) -> zipfile.ZipInfo:
    if len(entradas) > MAX_ENTRADAS:
        raise ArchivoNoValido(MOTIVO_ENTRADAS)
    for entrada in entradas:
        nombre = entrada.filename
        if nombre.startswith("/") or "\\" in nombre or ".." in nombre:
            raise ArchivoNoValido(MOTIVO_ENTRADAS)
    utiles = [e for e in entradas if not e.filename.startswith(_METADATOS_DEL_MAC)]
    carpeta = _carpeta_comun(utiles)
    datos = [e for e in utiles if e.filename == carpeta + NOMBRE_DATOS]
    if len(datos) != 1:
        raise ArchivoNoValido(MOTIVO_SIN_DATOS)
    entrada = datos[0]
    if entrada.flag_bits & _CIFRADO or entrada.compress_type not in _METODOS:
        raise ArchivoNoValido(MOTIVO_ENTRADAS)
    if entrada.file_size > MAX_BYTES_DATOS:
        raise ArchivoNoValido(MOTIVO_DEMASIADO_GRANDE)
    return entrada


def _carpeta_comun(entradas: list[zipfile.ZipInfo]) -> str:
    """`""` si todo está en la raíz y `"<carpeta>/"` si está en una sola carpeta; si no, fuera."""
    nombres = [e.filename for e in entradas]
    if all("/" not in n for n in nombres):
        return ""
    carpeta = nombres[0].split("/", 1)[0] + "/"
    for nombre in nombres:
        resto = nombre.removeprefix(carpeta)
        if not nombre.startswith(carpeta) or "/" in resto:
            raise ArchivoNoValido(MOTIVO_ENTRADAS)
    return carpeta


def _leer_acotado(zf: zipfile.ZipFile, entrada: zipfile.ZipInfo) -> bytes:
    """Lee por trozos y corta en cuanto pasa del límite o de la relación de compresión."""
    comprimido = max(entrada.compress_size, 1)
    leido = bytearray()
    with zf.open(entrada) as flujo:
        while trozo := flujo.read(_TROZO):
            leido += trozo
            if len(leido) > MAX_BYTES_DATOS:
                raise ArchivoNoValido(MOTIVO_DEMASIADO_GRANDE)
            if len(leido) > comprimido * MAX_RELACION_DE_COMPRESION:
                raise ArchivoNoValido(MOTIVO_ENTRADAS)
    return bytes(leido)


def _json(texto: bytes) -> dict[str, Any]:
    try:
        datos = json.loads(texto.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise ArchivoNoValido(MOTIVO_JSON) from None
    if not isinstance(datos, dict):
        raise ArchivoNoValido(MOTIVO_JSON)
    return datos
