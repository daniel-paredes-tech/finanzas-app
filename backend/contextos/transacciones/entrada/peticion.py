"""Lectura y validación de la petición HTTP en el borde (CLAUDE.md, sección 4).

Aquí se comprueba la **forma** de la entrada: identidad, cabeceras, parámetros de la ruta y
de la query, que el cuerpo sea un objeto JSON y que no falten ni sobren campos. Las **reglas**
(categoría según el tipo, importe máximo, etiquetas...) son del dominio.

No depende de Powertools: recibe textos y diccionarios, así se prueba sin eventos de Lambda.
"""

import json
import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from compartido.etag import IfMatchInvalido, version_de_if_match
from compartido.ids import es_uuid_v4
from compartido.mes import Mes, MesInvalido
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.metodo_pago import MetodoPago

# Identidad temporal de la etapa 2. En la etapa 3, el usuario sale siempre del token JWT:
# event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"].
CABECERA_USUARIO = "x-usuario-prueba"

_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ID_TRANSACCION = re.compile(r"[A-Za-z0-9-]{1,128}")

# Una transacción válida ocupa como mucho unos 2 KB (una nota de 500 caracteres con tildes y
# 10 etiquetas). 16 KB deja margen y evita procesar cuerpos de hasta 6 MB (seguridad, R3).
MAX_BYTES_CUERPO = 16 * 1024
# Las respuestas de error no crecen con la petición: como mucho 20 errores, y los nombres de
# campo que manda el cliente, recortados.
MAX_ERRORES = 20
MAX_LONGITUD_CAMPO = 64

# Campos del cuerpo, con los nombres de la API (contratos/api/openapi.yaml).
CAMPOS_OBLIGATORIOS = frozenset({"fecha", "tipo", "importeCentimos", "categoria", "metodoPago"})
CAMPOS_OPCIONALES = frozenset({"naturalezaGasto", "etiquetas", "nota"})


class PeticionInvalida(Exception):
    """La forma de la petición no es válida (400). Lleva (campo, mensaje) por cada fallo."""

    def __init__(self, *errores: tuple[str, str]) -> None:
        self.errores = errores
        super().__init__("; ".join(campo for campo, _ in errores))


class NoAutenticado(Exception):
    """Falta la identidad o no es válida (401)."""


def cabeceras_en_minusculas(cabeceras: Mapping[str, str] | None) -> dict[str, str]:
    """HTTP API ya entrega los nombres en minúsculas; esto lo garantiza en cualquier caso."""
    return {nombre.lower(): valor for nombre, valor in (cabeceras or {}).items()}


def usuario(cabeceras: Mapping[str, str]) -> str:
    valor = cabeceras.get(CABECERA_USUARIO)
    if valor is None or not es_uuid_v4(valor):
        raise NoAutenticado()
    return valor


def clave_de_idempotencia(cabeceras: Mapping[str, str]) -> str:
    valor = cabeceras.get("idempotency-key")
    if valor is None or not es_uuid_v4(valor):
        raise PeticionInvalida(("Idempotency-Key", "Es obligatoria y debe ser un UUID v4."))
    return valor


def version_esperada(cabeceras: Mapping[str, str]) -> int:
    """La versión del If-Match. Sin la cabecera, FaltaIfMatch (428) se propaga tal cual."""
    try:
        return version_de_if_match(cabeceras.get("if-match"))
    except IfMatchInvalido as error:
        raise PeticionInvalida(("If-Match", str(error))) from error


def fecha_de_ruta(texto: str) -> date:
    if _FECHA.fullmatch(texto):
        try:
            return date.fromisoformat(texto)
        except ValueError:
            pass
    raise PeticionInvalida(("fecha", "Debe ser una fecha válida con el formato YYYY-MM-DD."))


def id_de_ruta(texto: str) -> str:
    if not _ID_TRANSACCION.fullmatch(texto):
        raise PeticionInvalida(("id", "Solo letras, números y guiones (de 1 a 128)."))
    return texto


def mes_de_query(texto: str | None) -> Mes:
    try:
        return Mes.desde_texto(texto)
    except MesInvalido as error:
        mensaje = "Es obligatorio y debe tener el formato YYYY-MM."
        raise PeticionInvalida(("mes", mensaje)) from error


def metodo_pago_de_query(texto: str | None) -> MetodoPago | None:
    if texto is None:
        return None
    if texto not in MetodoPago.__members__.values():
        raise PeticionInvalida(("metodoPago", f"Debe ser uno de: {', '.join(MetodoPago)}."))
    return MetodoPago(texto)


def cuerpo_json(texto: str | None) -> dict[str, Any]:
    if texto is not None and len(texto.encode("utf-8")) > MAX_BYTES_CUERPO:
        raise PeticionInvalida(("cuerpo", f"Como máximo {MAX_BYTES_CUERPO // 1024} KB."))
    try:
        cuerpo = json.loads(texto) if texto else None
    except ValueError:  # JSONDecodeError, o un número de miles de cifras
        cuerpo = None
    if not isinstance(cuerpo, dict):
        raise PeticionInvalida(("cuerpo", "Debe ser un objeto JSON."))
    return cuerpo


def comprobar_campos(cuerpo: Mapping[str, Any], obligatorios: frozenset[str]) -> None:
    """Que no falte ningún obligatorio ni sobre ninguno desconocido (additionalProperties)."""
    admitidos = obligatorios | CAMPOS_OPCIONALES
    errores = [(campo, "Es obligatorio.") for campo in sorted(obligatorios - cuerpo.keys())]
    errores += [(_recortar(campo), "No se admite.") for campo in sorted(cuerpo.keys() - admitidos)]
    if errores:
        raise PeticionInvalida(*errores[:MAX_ERRORES])


def _recortar(campo: str) -> str:
    """El nombre de un campo que manda el cliente, recortado para no reflejarlo entero."""
    if len(campo) <= MAX_LONGITUD_CAMPO:
        return campo
    return campo[: MAX_LONGITUD_CAMPO - 1] + "…"


def datos_de_cuerpo(cuerpo: Mapping[str, Any]) -> DatosTransaccion:
    """Los campos ya comprobados, a DatosTransaccion. Las reglas las valida el dominio."""
    return DatosTransaccion.desde_valores(
        fecha=cuerpo["fecha"],
        tipo=cuerpo["tipo"],
        importe_centimos=cuerpo["importeCentimos"],
        categoria=cuerpo["categoria"],
        metodo_pago=cuerpo["metodoPago"],
        naturaleza_gasto=cuerpo.get("naturalezaGasto"),
        etiquetas=cuerpo.get("etiquetas"),
        nota=cuerpo.get("nota"),
    )
