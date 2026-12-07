"""Leer un extracto en CSV (ADR 0020, E1 a E3). Función pura: texto → filas válidas y errores.

Formato: `;` como separador y una cabecera con `fecha`, `concepto` e `importe` (obligatorias) y
`categoria` (opcional), en cualquier orden y sin distinguir mayúsculas, tildes ni espacios. Las
columnas que no conoce (el saldo, por ejemplo) se ignoran. Las líneas en blanco no cuentan.

- Una fila mal (fecha imposible, importe raro, concepto vacío, categoría que no existe) es un
  **error de esa fila**: el resto se importa.
- Un problema del archivo entero (vacío, sin filas, faltan columnas, separador equivocado, más
  de 500 filas) es `ArchivoRechazado`: no se importa nada.

Los mensajes nunca repiten los valores de la fila (ver `errores.py`).
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from contextos.importacion.dominio.categorias import (
    GASTO_POR_DEFECTO,
    INGRESO_POR_DEFECTO,
    categoria_por_nombre,
)
from contextos.importacion.dominio.errores import ArchivoRechazado
from contextos.importacion.dominio.texto import clave

MAX_FILAS = 500
LONGITUD_MAXIMA_CONCEPTO = 500  # el máximo de la `nota` en la API
IMPORTE_MAXIMO = 100_000_000  # 1.000.000,00 €, como en la API
OBLIGATORIAS = ("fecha", "concepto", "importe")
OPCIONALES = ("categoria",)

_FECHA = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
# Con puntos de miles bien puestos (1.250.000) o sin ellos (1250000), y hasta dos decimales.
_IMPORTE = re.compile(r"([+-]?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?")

_FECHA_MAL = "La fecha no es válida (formato dd/mm/aaaa)."
_IMPORTE_MAL = "El importe no es válido (formato -12,50; negativo para un gasto)."
_IMPORTE_CERO = "El importe no puede ser 0."
_IMPORTE_GRANDE = "El importe pasa del máximo (1.000.000,00 €)."
_CONCEPTO_VACIO = "El concepto está vacío."
_CATEGORIA_MAL = "La categoría no existe o no es de este tipo de importe."
_FALTAN_COLUMNAS = "Faltan columnas en esta fila."


class TipoDeFila(StrEnum):
    GASTO = "GASTO"
    INGRESO = "INGRESO"


@dataclass(frozen=True, slots=True)
class FilaDelExtracto:
    numero: int  # la línea del archivo (la 1 es la cabecera)
    fecha: date
    importe_centimos: int  # con signo: negativo es un gasto; nunca 0
    concepto: str
    categoria: str  # código, ya con el valor por defecto

    @property
    def tipo(self) -> TipoDeFila:
        return TipoDeFila.GASTO if self.importe_centimos < 0 else TipoDeFila.INGRESO


@dataclass(frozen=True, slots=True)
class ErrorDeFila:
    fila: int
    motivo: str


@dataclass(frozen=True, slots=True)
class Extracto:
    filas: tuple[FilaDelExtracto, ...]
    errores: tuple[ErrorDeFila, ...]

    @property
    def filas_totales(self) -> int:
        return len(self.filas) + len(self.errores)


class _FilaMal(Exception):
    def __init__(self, motivo: str) -> None:
        self.motivo = motivo


def leer_extracto(texto: str) -> Extracto:
    if not texto.strip():
        raise ArchivoRechazado("El archivo está vacío.")
    lector = csv.reader(io.StringIO(texto, newline=""), delimiter=";")
    try:
        columnas = _columnas(next(lector))
        filas: list[FilaDelExtracto] = []
        errores: list[ErrorDeFila] = []
        for registro in lector:
            if all(not campo.strip() for campo in registro):
                continue
            if len(filas) + len(errores) >= MAX_FILAS:
                raise ArchivoRechazado(f"El archivo tiene más de {MAX_FILAS} filas.")
            try:
                filas.append(_fila(lector.line_num, registro, columnas))
            except _FilaMal as mal:
                errores.append(ErrorDeFila(lector.line_num, mal.motivo))
    except csv.Error:
        raise ArchivoRechazado("El archivo no se puede leer como CSV.") from None
    if not filas and not errores:
        raise ArchivoRechazado("El archivo no tiene filas, solo la cabecera.")
    return Extracto(tuple(filas), tuple(errores))


def _columnas(cabecera: list[str]) -> dict[str, int]:
    claves = [clave(c).replace(" ", "") for c in cabecera]
    conocidas = OBLIGATORIAS + OPCIONALES
    for nombre in conocidas:
        if claves.count(nombre) > 1:
            raise ArchivoRechazado(f"La columna «{nombre}» está repetida.")
    faltan = [n for n in OBLIGATORIAS if n not in claves]
    if faltan:
        if len(cabecera) == 1 and "," in cabecera[0]:
            raise ArchivoRechazado("El separador debe ser punto y coma (;), no coma.")
        raise ArchivoRechazado(f"Falta la columna «{faltan[0]}» en la cabecera.")
    return {n: claves.index(n) for n in conocidas if n in claves}


def _fila(numero: int, registro: list[str], columnas: dict[str, int]) -> FilaDelExtracto:
    if any(columnas[n] >= len(registro) for n in OBLIGATORIAS):
        raise _FilaMal(_FALTAN_COLUMNAS)
    fecha = _fecha(registro[columnas["fecha"]])
    concepto = _concepto(registro[columnas["concepto"]])
    importe = _importe(registro[columnas["importe"]])
    nombre = ""
    if "categoria" in columnas and columnas["categoria"] < len(registro):
        nombre = registro[columnas["categoria"]]
    return FilaDelExtracto(numero, fecha, importe, concepto, _categoria(nombre, importe < 0))


def _fecha(texto: str) -> date:
    coincidencia = _FECHA.fullmatch(texto.strip())
    if coincidencia is None:
        raise _FilaMal(_FECHA_MAL)
    dia, mes, anio = (int(parte) for parte in coincidencia.groups())
    try:
        return date(anio, mes, dia)
    except ValueError:
        raise _FilaMal(_FECHA_MAL) from None


def _importe(texto: str) -> int:
    limpio = texto.strip().removesuffix("€").strip()
    coincidencia = _IMPORTE.fullmatch(limpio)
    if coincidencia is None:
        raise _FilaMal(_IMPORTE_MAL)
    signo, entero, decimales = coincidencia.groups()
    centimos = int(entero.replace(".", "")) * 100 + int((decimales or "0").ljust(2, "0"))
    if centimos == 0:
        raise _FilaMal(_IMPORTE_CERO)
    if centimos > IMPORTE_MAXIMO:
        raise _FilaMal(_IMPORTE_GRANDE)
    return -centimos if signo == "-" else centimos


def _concepto(texto: str) -> str:
    # Fuera los caracteres de control y de formato (incluidos los de cambio de dirección).
    visible = "".join(" " if unicodedata.category(c).startswith("C") else c for c in texto)
    limpio = " ".join(visible.split())[:LONGITUD_MAXIMA_CONCEPTO].strip()
    if not limpio:
        raise _FilaMal(_CONCEPTO_VACIO)
    return limpio


def _categoria(nombre: str, es_gasto: bool) -> str:
    if not nombre.strip():
        return GASTO_POR_DEFECTO if es_gasto else INGRESO_POR_DEFECTO
    codigo = categoria_por_nombre(nombre, es_gasto)
    if codigo is None:
        raise _FilaMal(_CATEGORIA_MAL)
    return codigo
