"""Lectura de la petición HTTP de recurrentes en el borde (CLAUDE.md, sección 4).

Lo de este contexto: los campos de su cuerpo y el id de la ruta. Las piezas comunes están en
`compartido/peticion_http.py`; las reglas, en el dominio.
"""

from collections.abc import Mapping
from typing import Any

from compartido.ids import es_uuid_v4
from compartido.peticion_http import PeticionInvalida
from contextos.recurrentes.dominio.datos_recurrente import DatosRecurrente

# Campos del cuerpo, con los nombres de la API (contratos/api/openapi.yaml).
CAMPOS_OBLIGATORIOS = frozenset(
    {"nombre", "tipo", "importeCentimos", "categoria", "metodoPago", "diaDelMes", "activo"}
)
CAMPOS_OPCIONALES = frozenset({"naturalezaGasto", "etiquetas"})


def id_de_ruta(texto: str) -> str:
    if not es_uuid_v4(texto):
        raise PeticionInvalida(("id", "Debe ser un UUID v4 en minúsculas."))
    return texto


def datos_de_cuerpo(cuerpo: Mapping[str, Any]) -> DatosRecurrente:
    """Los campos ya comprobados, a DatosRecurrente. Las reglas las valida el dominio."""
    return DatosRecurrente.desde_valores(
        nombre=cuerpo["nombre"],
        tipo=cuerpo["tipo"],
        importe_centimos=cuerpo["importeCentimos"],
        categoria=cuerpo["categoria"],
        metodo_pago=cuerpo["metodoPago"],
        naturaleza_gasto=cuerpo.get("naturalezaGasto"),
        dia_del_mes=cuerpo["diaDelMes"],
        activo=cuerpo["activo"],
        etiquetas=cuerpo.get("etiquetas"),
    )
