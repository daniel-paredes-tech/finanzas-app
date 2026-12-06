"""Traducción entre la entidad Plantilla y su ítem de `finanzas-datos` (docs/modelo-datos.md).

Sin E/S: trabaja con diccionarios de Python ya deserializados (los números de DynamoDB
llegan como Decimal). El repositorio se encarga de hablar con DynamoDB.

Formato del ítem (schemaVersion 1):
    PK = USER#<usuario>, SK = TEMPLATE#<id>
    tipoEntidad, schemaVersion, version, creadoEn, actualizadoEn
    id, nombre, tipo, categoria, etiquetas, orden
    importeCentimos y moneda, metodoPago y naturalezaGasto solo si tienen valor
"""

from datetime import UTC, datetime
from typing import Any

from compartido.dinero import Dinero
from compartido.enteros import a_entero
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.plantillas.dominio.categoria import Categoria
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla
from contextos.plantillas.dominio.metodo_pago import MetodoPago
from contextos.plantillas.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.plantillas.dominio.plantilla import Plantilla
from contextos.plantillas.dominio.tipo import Tipo

TIPO_ENTIDAD = "Plantilla"
# La versión actual de la forma del ítem y los pasos para llegar a ella (ADR 0006).
# Al cambiar la forma: subir version_actual, añadir el paso y su test.
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})
PREFIJO_SK = "TEMPLATE#"

_FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"


class ItemDePlantillaCorrupto(Exception):
    """El ítem guardado no se puede convertir en una Plantilla válida. Es un fallo de los
    datos (500), no de la petición. El mensaje no incluye el contenido del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def sk(id_: str) -> str:
    return f"{PREFIJO_SK}{id_}"


def a_item(
    usuario_id: str, plantilla: Plantilla, cadena: CadenaDeUpcasters = CADENA
) -> dict[str, Any]:
    """El ítem completo, siempre en la versión actual de la cadena."""
    datos = plantilla.datos
    item: dict[str, Any] = {
        "PK": pk(usuario_id),
        "SK": sk(plantilla.id),
        "tipoEntidad": cadena.tipo_entidad,
        "schemaVersion": cadena.version_actual,
        "version": plantilla.version,
        "creadoEn": _instante_a_texto(plantilla.creado_en),
        "actualizadoEn": _instante_a_texto(plantilla.actualizado_en),
        "id": plantilla.id,
        "nombre": datos.nombre,
        "tipo": datos.tipo.value,
        "categoria": datos.categoria.value,
        "etiquetas": list(datos.etiquetas),
        "orden": datos.orden,
    }
    if datos.importe is not None:
        item["importeCentimos"] = datos.importe.centimos
        item["moneda"] = datos.importe.moneda
    if datos.metodo_pago is not None:
        item["metodoPago"] = datos.metodo_pago.value
    if datos.naturaleza_gasto is not None:
        item["naturalezaGasto"] = datos.naturaleza_gasto.value
    return item


def desde_item(item: dict[str, Any], cadena: CadenaDeUpcasters = CADENA) -> Plantilla:
    """Pasa el ítem por los upcasters y lo convierte en una Plantilla.

    Cualquier problema (falta un atributo, un tipo inesperado, una regla del dominio que no
    se cumple) es `ItemDePlantillaCorrupto`.
    """
    try:
        actual = cadena.actualizar(item)
        importe = None
        if "importeCentimos" in actual:
            importe = Dinero(
                a_entero(actual["importeCentimos"], "importeCentimos"), actual["moneda"]
            )
        datos = DatosPlantilla(
            nombre=actual["nombre"],
            tipo=Tipo(actual["tipo"]),
            importe=importe,
            categoria=Categoria(actual["categoria"]),
            metodo_pago=MetodoPago(actual["metodoPago"]) if "metodoPago" in actual else None,
            naturaleza_gasto=(
                NaturalezaGasto(actual["naturalezaGasto"]) if "naturalezaGasto" in actual else None
            ),
            etiquetas=tuple(actual["etiquetas"]),
            orden=a_entero(actual["orden"], "orden"),
        )
        plantilla = Plantilla(
            id=actual["id"],
            datos=datos,
            version=a_entero(actual["version"], "version"),
            creado_en=_texto_a_instante(actual["creadoEn"]),
            actualizado_en=_texto_a_instante(actual["actualizadoEn"]),
        )
        # La SK repite el id: si no coinciden, el ítem es incoherente.
        if actual["SK"] != sk(plantilla.id):
            raise ValueError("La SK no coincide con el id.")
        return plantilla
    except (
        KeyError,
        TypeError,
        ValueError,  # incluye PlantillaInvalida, NoEsUnEntero, DineroInvalido y enums
        ErrorDeUpcasters,
    ) as error:
        # Solo el tipo de error, nunca valores: pueden ser nombres o importes. "from None" corta
        # la cadena para que logger.exception no imprima el error original con su valor.
        raise ItemDePlantillaCorrupto(
            f"Ítem de plantilla no válido ({type(error).__name__})."
        ) from None


def _instante_a_texto(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime(_FORMATO_INSTANTE)


def _texto_a_instante(texto: str) -> datetime:
    return datetime.strptime(texto, _FORMATO_INSTANTE).replace(tzinfo=UTC)
