"""`transacciones.csv`: las transacciones para leerlas en Excel (plan 8; D1).

UTF-8 con BOM, `;` como separador, fecha `dd/mm/aaaa`, importe con coma decimal, punto de
millares y signo `-` en los gastos, y la categoría por su nombre en español (ADR 0020, E1).

Inyección de fórmulas: toda celda de texto (todas salvo la fecha y el importe, que formatea este
código) que empieza por `=`, `+`, `-`, `@`, tabulador o retorno de carro lleva delante un `'`,
para que la hoja de cálculo no la ejecute.

Tolerante (D10, plan 18.2): la exportación lleva los datos tal cual, así que un elemento que no es
un objeto no genera fila y un campo que falta o de otro tipo da una celda vacía.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

from contextos.portabilidad.dominio.categorias import CATEGORIAS_GASTO, CATEGORIAS_INGRESO

COLUMNAS = (
    "fecha",
    "tipo",
    "importe",
    "categoria",
    "metodo",
    "naturaleza",
    "concepto",
    "etiquetas",
    "origen",
)
_INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")
_BOM = "\ufeff"
_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def csv_de_transacciones(transacciones: Iterable[Any]) -> bytes:
    salida = io.StringIO(newline="")
    escritor = csv.writer(salida, delimiter=";", lineterminator="\n")
    escritor.writerow(COLUMNAS)
    filas = [t for t in transacciones if isinstance(t, Mapping)]
    for t in sorted(filas, key=_orden):
        escritor.writerow(_fila(t))
    return (_BOM + salida.getvalue()).encode("utf-8")


def _orden(t: Mapping[str, Any]) -> tuple[str, str, str]:
    canonico = json.dumps(t, ensure_ascii=False, sort_keys=True, default=str)
    return (_solo_texto(t.get("fecha")), _solo_texto(t.get("id")), canonico)


def _fila(t: Mapping[str, Any]) -> list[str]:
    es_gasto = t.get("tipo") == "GASTO"
    nombres = CATEGORIAS_GASTO if es_gasto else CATEGORIAS_INGRESO
    categoria = t.get("categoria")
    etiquetas = t.get("etiquetas")
    return [
        _fecha(t.get("fecha")),
        _texto(t.get("tipo")),
        _importe(t.get("importeCentimos"), es_gasto),
        _texto(nombres.get(categoria, categoria) if isinstance(categoria, str) else None),
        _texto(t.get("metodoPago")),
        _texto(t.get("naturalezaGasto")),
        _texto(t.get("nota")),
        _texto(
            ", ".join(e for e in etiquetas if isinstance(e, str))
            if isinstance(etiquetas, list)
            else None
        ),
        _texto(t.get("origen")),
    ]


def _fecha(valor: object) -> str:
    if not isinstance(valor, str) or not _FECHA.fullmatch(valor):
        return ""
    anio, mes, dia = valor.split("-")
    return f"{dia}/{mes}/{anio}"


def _importe(centimos: object, es_gasto: bool) -> str:
    if type(centimos) is not int:  # True no es un importe
        return ""
    signo = "-" if es_gasto or centimos < 0 else ""
    euros, resto = divmod(abs(centimos), 100)
    return signo + f"{euros:,}".replace(",", ".") + f",{resto:02d}"


def _solo_texto(valor: object) -> str:
    return valor if isinstance(valor, str) else ""


def _texto(valor: object) -> str:
    texto = _solo_texto(valor)
    return f"'{texto}" if texto.startswith(_INICIO_DE_FORMULA) else texto
