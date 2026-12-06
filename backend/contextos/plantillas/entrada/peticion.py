"""Lectura de la petición HTTP de plantillas en el borde (CLAUDE.md, sección 4).

Lo que es de este contexto: los campos de su cuerpo y el id de la ruta. Las piezas técnicas
comunes están en `compartido/peticion_http.py`; las **reglas**, en el dominio.
"""

from collections.abc import Mapping
from typing import Any

from compartido.ids import es_uuid_v4
from compartido.peticion_http import PeticionInvalida
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla

# Campos del cuerpo, con los nombres de la API (contratos/api/openapi.yaml).
CAMPOS_OBLIGATORIOS = frozenset({"nombre", "tipo", "categoria"})
CAMPOS_OPCIONALES = frozenset(
    {"importeCentimos", "metodoPago", "naturalezaGasto", "etiquetas", "orden"}
)


def id_de_ruta(texto: str) -> str:
    if not es_uuid_v4(texto):
        raise PeticionInvalida(("id", "Debe ser un UUID v4 en minúsculas."))
    return texto


def datos_de_cuerpo(cuerpo: Mapping[str, Any]) -> DatosPlantilla:
    """Los campos ya comprobados, a DatosPlantilla. Las reglas las valida el dominio."""
    return DatosPlantilla.desde_valores(
        nombre=cuerpo["nombre"],
        tipo=cuerpo["tipo"],
        importe_centimos=cuerpo.get("importeCentimos"),
        categoria=cuerpo["categoria"],
        metodo_pago=cuerpo.get("metodoPago"),
        naturaleza_gasto=cuerpo.get("naturalezaGasto"),
        etiquetas=cuerpo.get("etiquetas"),
        orden=cuerpo.get("orden"),
    )
