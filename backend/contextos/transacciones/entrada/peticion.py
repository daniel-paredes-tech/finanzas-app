"""Lectura de la petición HTTP de transacciones en el borde (CLAUDE.md, sección 4).

Lo que es de este contexto: los campos de su cuerpo, sus parámetros de ruta y de query y los
orígenes que admite la API. Las piezas técnicas comunes (cabeceras, Idempotency-Key, If-Match,
cuerpo JSON, campos que faltan o sobran) están en `compartido/peticion_http.py`. Las
**reglas** (categoría según el tipo, importe máximo, etiquetas...) son del dominio.

No depende de Powertools: recibe textos y diccionarios, así se prueba sin eventos de Lambda.
"""

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from compartido.ids import es_uuid_v4
from compartido.mes import Mes, MesInvalido
from compartido.peticion_http import PeticionInvalida
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.origen import Origen

_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ID_TRANSACCION = re.compile(r"[A-Za-z0-9-]{1,128}")

# Campos del cuerpo, con los nombres de la API (contratos/api/openapi.yaml).
CAMPOS_OBLIGATORIOS = frozenset({"fecha", "tipo", "importeCentimos", "categoria", "metodoPago"})
CAMPOS_OPCIONALES = frozenset({"naturalezaGasto", "etiquetas", "nota"})
# Solo en el POST: el origen no se edita (ADR 0005).
CAMPOS_DE_ORIGEN = frozenset({"origen", "origenId"})
# Los orígenes que puede pedir el cliente. RECURRENTE e IMPORTACION solo los crea el sistema,
# con el evento TransaccionSolicitada.
ORIGENES_DE_LA_API = (Origen.MANUAL, Origen.PLANTILLA, Origen.TICKET)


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


def origen_de_cuerpo(cuerpo: Mapping[str, Any]) -> tuple[Origen, str | None]:
    """El origen (MANUAL si no viene) y su origenId, con las reglas del contrato.

    Se comprueba aquí, en el borde, porque es una regla de la API (qué puede pedir un
    cliente), no del dominio: el dominio admite todos los orígenes.
    """
    texto = cuerpo.get("origen", Origen.MANUAL.value)
    if texto not in [o.value for o in ORIGENES_DE_LA_API]:
        validos = ", ".join(o.value for o in ORIGENES_DE_LA_API)
        raise PeticionInvalida(("origen", f"Debe ser uno de: {validos}."))
    origen = Origen(texto)

    origen_id = cuerpo.get("origenId")
    if origen is Origen.MANUAL:
        if "origenId" in cuerpo:
            raise PeticionInvalida(("origenId", "No se admite en una transacción MANUAL."))
        return origen, None
    if not isinstance(origen_id, str) or not es_uuid_v4(origen_id):
        raise PeticionInvalida(
            ("origenId", "Es obligatorio y debe ser el UUID v4 de la plantilla o del ticket.")
        )
    return origen, origen_id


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
