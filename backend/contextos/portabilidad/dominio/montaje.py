"""El montaje del ZIP de una exportación (plan 3.1 y 3.6; ADR 0036).

Determinista: las mismas partes dan los mismos bytes, aunque lleguen en otro orden y aunque se
monten dos veces a la vez. Entradas en orden fijo con la fecha de la exportación, JSON con las
claves ordenadas y listas ordenadas (transacciones por fecha e id, plantillas por orden e id,
presupuestos por categoría y recurrentes por id), también con elementos raros (plan 18.2).

D10: solo se comprueba la **estructura** de cada parte (`$defs/EstructuraDeParte`); los
elementos salen tal cual, sin topes ni reglas. Lo inválido lo deja fuera la importación, que lo
cuenta. Si una parte falta o no tiene esa estructura, `ParteNoValida` dice de qué contexto.
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from contextos.portabilidad.dominio.archivo import APP
from contextos.portabilidad.dominio.csv_transacciones import csv_de_transacciones
from contextos.portabilidad.dominio.errores import ParteNoValida
from contextos.portabilidad.dominio.formato import FORMAT_VERSION_ACTUAL
from contextos.portabilidad.dominio.partes import PARTES

LEEME = """finanzas-app: tus datos

Este archivo contiene todos tus datos de finanzas-app: movimientos, plantillas, presupuestos y
recurrentes.

- datos.json: el archivo para volver a cargarlos en otra instalación de finanzas-app, desde
  "Mi cuenta", en "Tus datos". No lo modifiques: si cambia, puede no importarse.
- transacciones.csv: tus movimientos, para abrirlos con una hoja de cálculo (separador ";").

Guárdalo en un sitio seguro y no lo compartas: lleva toda tu información financiera.
"""
# Por contexto, los campos que ordenan la lista y el tipo que se espera de cada uno.
_CAMPOS_DE_ORDEN: dict[str, tuple[tuple[str, type], ...]] = {
    "transacciones": (("fecha", str), ("id", str)),
    "plantillas": (("orden", int), ("id", str)),
    "presupuestos": (("categoria", str),),
    "recurrentes": (("id", str),),
}


def montar_zip(partes: Mapping[str, Any], exportado_en: datetime) -> bytes:
    """El ZIP con `LEEME.txt`, `datos.json` y `transacciones.csv`, en ese orden."""
    instante = exportado_en.astimezone(UTC).replace(microsecond=0)
    cabecera: dict[str, Any] = {
        "formatVersion": FORMAT_VERSION_ACTUAL,
        "app": APP,
        "exportadoEn": instante.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    listas = {contexto: _lista_de_la_parte(partes, contexto) for contexto in PARTES}
    datos = cabecera | {c: sorted(listas[c], key=_clave_de_orden(c)) for c in PARTES}
    texto = json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fecha = (
        instante.year,
        instante.month,
        instante.day,
        instante.hour,
        instante.minute,
        instante.second,
    )
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as zf:
        _escribir(zf, "LEEME.txt", LEEME.encode("utf-8"), fecha)
        _escribir(zf, "datos.json", texto.encode("utf-8"), fecha)
        _escribir(zf, "transacciones.csv", csv_de_transacciones(datos["transacciones"]), fecha)
    return memoria.getvalue()


def _lista_de_la_parte(partes: Mapping[str, Any], contexto: str) -> list[Any]:
    parte = partes.get(contexto)
    if (
        not isinstance(parte, dict)
        or set(parte) != {"formatVersion", contexto}
        or type(parte["formatVersion"]) is not int
        or parte["formatVersion"] != FORMAT_VERSION_ACTUAL
        or not isinstance(parte[contexto], list)
    ):
        raise ParteNoValida(contexto)
    return list(parte[contexto])


def _clave_de_orden(contexto: str) -> Callable[[Any], tuple[Any, ...]]:
    """`(0, valor)` si el campo tiene el tipo esperado y `(1, JSON)` si no (o falta), y al final
    el JSON del elemento entero como desempate: nunca compara tipos distintos (`TypeError`)."""
    campos = _CAMPOS_DE_ORDEN[contexto]

    def clave(elemento: Any) -> tuple[Any, ...]:
        valores = elemento if isinstance(elemento, dict) else {}
        return (*(_posicion(valores.get(c), tipo) for c, tipo in campos), _canonico(elemento))

    return clave


def _posicion(valor: Any, tipo: type) -> tuple[int, Any]:
    # type() y no isinstance(): True no es un `orden`.
    return (0, valor) if type(valor) is tipo else (1, _canonico(valor))


def _canonico(valor: Any) -> str:
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _escribir(
    zf: zipfile.ZipFile,
    nombre: str,
    contenido: bytes,
    fecha: tuple[int, int, int, int, int, int],
) -> None:
    entrada = zipfile.ZipInfo(nombre, date_time=fecha)
    entrada.compress_type = zipfile.ZIP_DEFLATED
    entrada.external_attr = 0o644 << 16
    zf.writestr(entrada, contenido)
