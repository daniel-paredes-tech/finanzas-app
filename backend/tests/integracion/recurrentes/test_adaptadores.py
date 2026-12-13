"""Los puertos de recurrentes, igual en memoria y en DynamoDB (moto), y lo propio de los
adaptadores reales: formato del ítem, índice GSI1, upcasters y paginación."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters
from contextos.recurrentes.aplicacion.generacion import Candidato
from contextos.recurrentes.dominio.errores import (
    RecurrenteNoEncontrado,
    RecurrenteYaExiste,
    VersionDistinta,
)
from contextos.recurrentes.dominio.recurrente import Recurrente
from contextos.recurrentes.infraestructura.generacion_dynamodb import GeneracionDynamoDB
from contextos.recurrentes.infraestructura.item_recurrente import ItemDeRecurrenteCorrupto
from contextos.recurrentes.infraestructura.repositorio_dynamodb import (
    RepositorioDeRecurrentesDynamoDB,
)
from tests.unit.recurrentes.dobles import RecurrentesEnMemoria
from tests.unit.recurrentes.fabricas import (
    ID,
    INICIO,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
    id_numero,
)

TABLA = "finanzas-datos-test"
DICIEMBRE = Mes(2026, 12)
# Para los casos en que la fecha de alta no importa: cualquier recurrente se creó antes.
SIEMPRE = datetime(2099, 1, 1, tzinfo=UTC)


class EnDynamoDB:
    """Los dos adaptadores reales juntos, con la misma forma que el doble en memoria."""

    def __init__(self, cliente: DynamoDBClient, tamano_pagina: int | None = None) -> None:
        self.repositorio = RepositorioDeRecurrentesDynamoDB(cliente, TABLA)
        self.generacion = GeneracionDynamoDB(cliente, TABLA, RelojFalso(INICIO), tamano_pagina)

    def __getattr__(self, nombre: str) -> Any:
        if nombre in ("del_dia", "marcar"):
            return getattr(self.generacion, nombre)
        return getattr(self.repositorio, nombre)


@pytest.fixture(params=["memoria", "dynamodb"])
def puertos(request: pytest.FixtureRequest) -> Any:
    if request.param == "memoria":
        return RecurrentesEnMemoria()
    return EnDynamoDB(request.getfixturevalue("cliente_dynamodb"))


def nuevo(id_: str = ID, **cambios: object) -> Recurrente:
    return Recurrente.crear(id_, datos(**cambios), INICIO)


# --- Repositorio (memoria y DynamoDB) -------------------------------------------------------


def test_crear_obtener_y_reintento(puertos: Any) -> None:
    puertos.crear(USUARIO, nuevo())
    puertos.crear(USUARIO, nuevo())  # reintento idéntico: no es un error

    assert puertos.obtener(USUARIO, ID) == nuevo()
    assert puertos.obtener(OTRO_USUARIO, ID) is None
    with pytest.raises(RecurrenteYaExiste):
        puertos.crear(USUARIO, nuevo(nombre="Otro"))


def test_editar_y_eliminar_con_version(puertos: Any) -> None:
    puertos.crear(USUARIO, nuevo())
    editado = nuevo().editar(datos(dia_del_mes=20), INICIO + timedelta(minutes=1))

    puertos.guardar_edicion(USUARIO, editado, 1)
    with pytest.raises(VersionDistinta):
        puertos.guardar_edicion(USUARIO, editado.editar(datos(), INICIO + timedelta(hours=1)), 1)
    with pytest.raises(RecurrenteNoEncontrado):
        puertos.eliminar(OTRO_USUARIO, ID, 2)
    with pytest.raises(VersionDistinta):
        puertos.eliminar(USUARIO, ID, 1)
    puertos.eliminar(USUARIO, ID, 2)

    assert puertos.obtener(USUARIO, ID) is None


def test_listar_solo_los_del_usuario_con_limite(puertos: Any) -> None:
    for n in range(5):
        puertos.crear(USUARIO, nuevo(id_numero(n)))
    puertos.crear(OTRO_USUARIO, nuevo())

    assert len(puertos.listar(USUARIO, limite=40)) == 5
    assert len(puertos.listar(USUARIO, limite=3)) == 3


# --- Generación (memoria y DynamoDB) --------------------------------------------------------


def test_del_dia_encuentra_los_de_todas_las_personas(puertos: Any) -> None:
    puertos.crear(USUARIO, nuevo(dia_del_mes=15))
    puertos.crear(OTRO_USUARIO, nuevo(dia_del_mes=15))
    puertos.crear(USUARIO, nuevo(OTRO_ID, dia_del_mes=5))

    assert sorted(puertos.del_dia(15), key=lambda c: c.usuario_id) == [
        Candidato(USUARIO, ID),
        Candidato(OTRO_USUARIO, ID),
    ]
    assert puertos.del_dia(31) == []


def test_marcar_una_sola_vez_por_mes_y_solo_hacia_delante(puertos: Any) -> None:
    puertos.crear(USUARIO, nuevo(dia_del_mes=15))
    candidato = Candidato(USUARIO, ID)

    assert puertos.marcar(candidato, 15, DICIEMBRE, date(2026, 12, 15), "c-1", SIEMPRE) is True
    assert puertos.marcar(candidato, 15, DICIEMBRE, date(2026, 12, 15), "c-2", SIEMPRE) is False
    assert puertos.marcar(candidato, 15, Mes(2026, 11), date(2026, 11, 15), "c-3", SIEMPRE) is False
    marcado = puertos.obtener(USUARIO, ID)
    assert (marcado.ultimo_mes_generado, marcado.ultima_fecha_generada) == (
        DICIEMBRE,
        date(2026, 12, 15),
    )
    assert marcado.version == 2  # la marca sube la versión: el ETag cambia
    assert puertos.marcar(candidato, 15, Mes(2027, 1), date(2027, 1, 15), "c-4", SIEMPRE) is True


@pytest.mark.parametrize(
    ("cambios", "dia"),
    [({"activo": False}, 15), ({"dia_del_mes": 20}, 15)],
    ids=["pausado", "índice atrasado: ya no es su día"],
)
def test_no_marca_si_ya_no_toca(puertos: Any, cambios: dict[str, object], dia: int) -> None:
    puertos.crear(USUARIO, Recurrente.crear(ID, datos(**({"dia_del_mes": 15} | cambios)), INICIO))

    assert (
        puertos.marcar(Candidato(USUARIO, ID), dia, DICIEMBRE, date(2026, 12, dia), "c", SIEMPRE)
        is False
    )


def test_no_marca_uno_creado_despues_del_instante_que_se_procesa(puertos: Any) -> None:
    """Recuperar un día pasado no genera un recurrente que aún no existía ese día."""
    puertos.crear(USUARIO, nuevo(dia_del_mes=15))  # creado el 09/12 a las 10:00
    candidato = Candidato(USUARIO, ID)

    antes = INICIO - timedelta(seconds=1)
    assert puertos.marcar(candidato, 15, Mes(2026, 11), date(2026, 11, 15), "c", antes) is False
    assert puertos.marcar(candidato, 15, DICIEMBRE, date(2026, 12, 15), "c", INICIO) is True


def test_no_marca_uno_borrado(puertos: Any) -> None:
    assert (
        puertos.marcar(Candidato(USUARIO, ID), 15, DICIEMBRE, date(2026, 12, 15), "c", SIEMPRE)
        is False
    )


def test_una_edicion_con_el_etag_de_antes_de_la_marca_da_412(puertos: Any) -> None:
    """La marca sube la versión: una edición basada en la lectura anterior no puede pisarla."""
    puertos.crear(USUARIO, nuevo(dia_del_mes=15))
    puertos.marcar(Candidato(USUARIO, ID), 15, DICIEMBRE, date(2026, 12, 15), "c", SIEMPRE)

    with pytest.raises(VersionDistinta):
        puertos.guardar_edicion(USUARIO, nuevo().editar(datos(), INICIO), 1)


# --- Lo propio de DynamoDB --------------------------------------------------------------


def test_formato_del_item(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> None:
    puertos = EnDynamoDB(cliente_dynamodb)
    puertos.crear(USUARIO, nuevo(dia_del_mes=5))
    puertos.marcar(Candidato(USUARIO, ID), 5, DICIEMBRE, date(2026, 12, 5), "c-1", SIEMPRE)

    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": f"REC#{ID}"})["Item"]

    assert item == {
        "PK": f"USER#{USUARIO}",
        "SK": f"REC#{ID}",
        "GSI1PK": "REC#DIA#05",
        "GSI1SK": f"USER#{USUARIO}#{ID}",
        "tipoEntidad": "Recurrente",
        "schemaVersion": 2,
        "version": 2,
        "creadoEn": "2026-12-09T10:00:00Z",
        "actualizadoEn": "2026-12-09T10:00:00Z",
        "id": ID,
        "nombre": "Alquiler",
        "tipo": "GASTO",
        "importeCentimos": 80000,
        "moneda": "EUR",
        "categoria": "VIVIENDA",
        "metodoPago": "TRANSFERENCIA",
        "naturalezaGasto": "FIJO",
        "diaDelMes": 5,
        "activo": True,
        "etiquetas": [],
        "ultimoMesGenerado": "2026-12",
        "fechaGenerada": "2026-12-05",
        "correlationId": "c-1",
    }


def test_editar_conserva_la_marca_en_el_item(cliente_dynamodb: DynamoDBClient) -> None:
    puertos = EnDynamoDB(cliente_dynamodb)
    puertos.crear(USUARIO, nuevo(dia_del_mes=5))
    puertos.marcar(Candidato(USUARIO, ID), 5, DICIEMBRE, date(2026, 12, 5), "c-1", SIEMPRE)
    marcado = puertos.obtener(USUARIO, ID)

    puertos.guardar_edicion(USUARIO, marcado.editar(datos(dia_del_mes=20), INICIO), 2)

    leido = puertos.obtener(USUARIO, ID)
    assert (leido.ultimo_mes_generado, leido.datos.dia_del_mes) == (DICIEMBRE, 20)
    assert puertos.del_dia(5) == [] and puertos.del_dia(20) == [Candidato(USUARIO, ID)]


def test_del_dia_sigue_la_paginacion(cliente_dynamodb: DynamoDBClient) -> None:
    puertos = EnDynamoDB(cliente_dynamodb, tamano_pagina=2)
    for n in range(5):
        puertos.crear(USUARIO, nuevo(id_numero(n), dia_del_mes=1))

    assert len(puertos.del_dia(1)) == 5


def test_lee_con_los_upcasters(cliente_dynamodb: DynamoDBClient) -> None:
    EnDynamoDB(cliente_dynamodb).crear(USUARIO, nuevo())

    def nunca(item: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("el ítem ya es v2")

    def v2_a_actual(item: dict[str, Any]) -> dict[str, Any]:
        item["nombre"] = item["nombre"].upper()
        return item

    cadena = CadenaDeUpcasters("Recurrente", version_actual=3, pasos={1: nunca, 2: v2_a_actual})

    leido = RepositorioDeRecurrentesDynamoDB(cliente_dynamodb, TABLA, cadena).obtener(USUARIO, ID)

    assert leido is not None and leido.datos.nombre == "ALQUILER"


def test_un_item_v1_se_lee_sin_etiquetas(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    """Los recurrentes de antes del mantenimiento 02 (schemaVersion 1) no tenían etiquetas."""
    EnDynamoDB(cliente_dynamodb).crear(USUARIO, nuevo())
    clave = {"PK": f"USER#{USUARIO}", "SK": f"REC#{ID}"}
    tabla_datos.update_item(
        Key=clave,
        UpdateExpression="SET schemaVersion = :v REMOVE etiquetas",
        ExpressionAttributeValues={":v": 1},
    )

    leido = EnDynamoDB(cliente_dynamodb).obtener(USUARIO, ID)

    assert leido == nuevo() and leido is not None and leido.datos.etiquetas == ()


@pytest.mark.parametrize(
    "cambio",
    [
        {"schemaVersion": 3},  # de un código más nuevo
        {"importeCentimos": 0},
        {"GSI1PK": "REC#DIA#02"},  # el índice no coincide con el día
        {"ultimoMesGenerado": "2026-12"},  # sin su fecha
        {"activo": "true"},
    ],
)
def test_un_item_corrupto_no_lleva_valores_en_el_error(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table, cambio: dict[str, Any]
) -> None:
    EnDynamoDB(cliente_dynamodb).crear(USUARIO, nuevo(importe_centimos=987654))
    clave = {"PK": f"USER#{USUARIO}", "SK": f"REC#{ID}"}
    tabla_datos.put_item(Item=tabla_datos.get_item(Key=clave)["Item"] | cambio)

    with pytest.raises(ItemDeRecurrenteCorrupto) as error:
        RepositorioDeRecurrentesDynamoDB(cliente_dynamodb, TABLA).obtener(USUARIO, ID)

    assert "987654" not in str(error.value)
