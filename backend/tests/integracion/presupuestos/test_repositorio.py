"""El puerto RepositorioDePresupuestos, igual en memoria y en DynamoDB (moto), más lo propio del
adaptador real: formato del ítem, upcasters y propiedad de los ítems."""

from datetime import timedelta
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from compartido.upcasters import CadenaDeUpcasters
from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import (
    PresupuestoNoEncontrado,
    PresupuestoYaExiste,
    VersionDistinta,
)
from contextos.presupuestos.dominio.presupuesto import Presupuesto
from contextos.presupuestos.infraestructura.item_presupuesto import ItemDePresupuestoCorrupto
from contextos.presupuestos.infraestructura.repositorio_dynamodb import (
    RepositorioDePresupuestosDynamoDB,
)
from tests.unit.presupuestos.dobles import INICIO, OTRO_USUARIO, USUARIO, RepositorioEnMemoria

TABLA = "finanzas-datos-test"
OCIO = CategoriaGasto.OCIO


@pytest.fixture(params=["memoria", "dynamodb"])
def repositorio(request: pytest.FixtureRequest) -> RepositorioDePresupuestos:
    if request.param == "memoria":
        return RepositorioEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    return RepositorioDePresupuestosDynamoDB(cliente, TABLA)


def nuevo(categoria: CategoriaGasto = OCIO, limite: int = 20000) -> Presupuesto:
    return Presupuesto.crear(categoria, limite, INICIO)


# --- Comportamiento del puerto (memoria y DynamoDB) ------------------------------------------


def test_crear_y_obtener(repositorio: RepositorioDePresupuestos) -> None:
    repositorio.crear(USUARIO, nuevo())

    assert repositorio.obtener(USUARIO, OCIO) == nuevo()
    assert repositorio.obtener(OTRO_USUARIO, OCIO) is None


def test_crear_sobre_uno_existente_falla_salvo_el_reintento_identico(
    repositorio: RepositorioDePresupuestos,
) -> None:
    repositorio.crear(USUARIO, nuevo())

    repositorio.crear(USUARIO, nuevo())  # idéntico: un reintento de la misma escritura
    with pytest.raises(PresupuestoYaExiste):
        repositorio.crear(USUARIO, nuevo(limite=1))
    with pytest.raises(PresupuestoYaExiste):  # el mismo límite, pero otra creación
        repositorio.crear(USUARIO, Presupuesto.crear(OCIO, 20000, INICIO + timedelta(seconds=1)))


def test_guardar_edicion(repositorio: RepositorioDePresupuestos) -> None:
    repositorio.crear(USUARIO, nuevo())
    cambiado = nuevo().cambiar_limite(5000, INICIO + timedelta(minutes=1))

    repositorio.guardar_edicion(USUARIO, cambiado, 1)
    repositorio.guardar_edicion(USUARIO, cambiado, 1)  # reintento de la misma edición

    assert repositorio.obtener(USUARIO, OCIO) == cambiado


def test_guardar_edicion_con_otra_version(repositorio: RepositorioDePresupuestos) -> None:
    repositorio.crear(USUARIO, nuevo())
    despues = INICIO + timedelta(minutes=1)
    repositorio.guardar_edicion(USUARIO, nuevo().cambiar_limite(5000, despues), 1)

    with pytest.raises(VersionDistinta):
        repositorio.guardar_edicion(USUARIO, nuevo().cambiar_limite(7000, despues), 1)
    with pytest.raises(PresupuestoNoEncontrado):
        repositorio.guardar_edicion(OTRO_USUARIO, nuevo().cambiar_limite(7000, despues), 1)


def test_eliminar(repositorio: RepositorioDePresupuestos) -> None:
    repositorio.crear(USUARIO, nuevo())

    with pytest.raises(VersionDistinta):
        repositorio.eliminar(USUARIO, OCIO, 2)
    repositorio.eliminar(USUARIO, OCIO, 1)

    assert repositorio.obtener(USUARIO, OCIO) is None
    with pytest.raises(PresupuestoNoEncontrado):
        repositorio.eliminar(USUARIO, OCIO, 1)


def test_listar_solo_los_del_usuario_por_categoria(repositorio: RepositorioDePresupuestos) -> None:
    repositorio.crear(USUARIO, nuevo(CategoriaGasto.ROPA))
    repositorio.crear(USUARIO, nuevo(CategoriaGasto.ALIMENTACION))
    repositorio.crear(OTRO_USUARIO, nuevo())

    categorias = [p.categoria for p in repositorio.listar(USUARIO)]

    assert categorias == [CategoriaGasto.ALIMENTACION, CategoriaGasto.ROPA]


# --- Lo propio de DynamoDB ------------------------------------------------------------------


def test_formato_del_item(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> None:
    RepositorioDePresupuestosDynamoDB(cliente_dynamodb, TABLA).crear(USUARIO, nuevo())

    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": "BUDGET#OCIO"})["Item"]

    assert item == {
        "PK": f"USER#{USUARIO}",
        "SK": "BUDGET#OCIO",
        "tipoEntidad": "Presupuesto",
        "schemaVersion": 1,
        "version": 1,
        "creadoEn": "2026-12-08T10:00:00Z",
        "actualizadoEn": "2026-12-08T10:00:00Z",
        "categoria": "OCIO",
        "limiteMensualCentimos": 20000,
    }


def test_listar_no_lee_otros_items_del_usuario(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    """Las marcas `AVISOPRES#` y los ítems de otros contextos no son presupuestos."""
    for sk in ("AVISOPRES#OCIO#2026-12", "TX#2026-12-08#x", "TEMPLATE#x", "BUDGETZ"):
        tabla_datos.put_item(Item={"PK": f"USER#{USUARIO}", "SK": sk})
    repositorio = RepositorioDePresupuestosDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, nuevo())

    assert repositorio.listar(USUARIO) == [nuevo()]


def test_lee_con_los_upcasters(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> None:
    """Un ítem v1 se lee con una cadena v2 (un paso que renombra el límite)."""
    RepositorioDePresupuestosDynamoDB(cliente_dynamodb, TABLA).crear(USUARIO, nuevo())

    def v1_a_v2(item: dict[str, Any]) -> dict[str, Any]:
        item["limite"] = item.pop("limiteMensualCentimos")
        return item

    def v2_a_actual(item: dict[str, Any]) -> dict[str, Any]:
        item["limiteMensualCentimos"] = item.pop("limite")
        return item

    cadena = CadenaDeUpcasters("Presupuesto", version_actual=3, pasos={1: v1_a_v2, 2: v2_a_actual})
    leido = RepositorioDePresupuestosDynamoDB(cliente_dynamodb, TABLA, cadena).obtener(
        USUARIO, OCIO
    )

    assert leido == nuevo()


@pytest.mark.parametrize(
    "cambio",
    [
        {"schemaVersion": 2},  # de un código más nuevo
        {"limiteMensualCentimos": 0},
        {"categoria": "NOMINA"},
        {"SK": "BUDGET#ROPA"},  # la SK no coincide con la categoría
    ],
)
def test_un_item_corrupto_no_lleva_valores_en_el_error(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table, cambio: dict[str, Any]
) -> None:
    repositorio = RepositorioDePresupuestosDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, nuevo(limite=987654))
    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": "BUDGET#OCIO"})["Item"]
    tabla_datos.delete_item(Key={"PK": item["PK"], "SK": item["SK"]})
    tabla_datos.put_item(Item=item | cambio)

    with pytest.raises(ItemDePresupuestoCorrupto) as error:
        repositorio.listar(USUARIO)

    assert "987654" not in str(error.value)
