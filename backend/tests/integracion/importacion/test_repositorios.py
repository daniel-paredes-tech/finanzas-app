"""Comportamiento de los puertos de importacion (ADR 0020), igual en memoria y en DynamoDB (moto).

La misma batería contra el falso y el real: si el falso se desvía, falla aquí. Además, lo que solo
tiene sentido en DynamoDB: la forma de los ítems y que cada adaptador solo toca sus prefijos.
"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer
from mypy_boto3_dynamodb.client import DynamoDBClient

from contextos.importacion.aplicacion.repositorio_huellas import RepositorioDeHuellas
from contextos.importacion.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.importacion.aplicacion.repositorio_solicitudes import (
    RepositorioDeSolicitudes,
    ResultadoDeRegistro,
)
from contextos.importacion.dominio.errores import ImportacionYaExiste, LimiteDeImportaciones
from contextos.importacion.dominio.extracto import ErrorDeFila, FilaDelExtracto
from contextos.importacion.dominio.huella import Huella
from contextos.importacion.dominio.importacion import (
    Estado,
    Importacion,
    Informe,
    PosibleDuplicada,
)
from contextos.importacion.dominio.solicitud import solicitud_de
from contextos.importacion.infraestructura.repositorio_huellas_dynamodb import (
    RepositorioDeHuellasDynamoDB,
)
from contextos.importacion.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from contextos.importacion.infraestructura.repositorio_solicitudes_dynamodb import (
    RepositorioDeSolicitudesDynamoDB,
)
from tests.unit.importacion.falsos import (
    AHORA,
    ID,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    HuellasEnMemoria,
    ImportacionesEnMemoria,
    SolicitudesEnMemoria,
)

TABLA = "finanzas-datos-test"
HOY = date(2026, 12, 7)
CADUCA = AHORA + timedelta(days=30)


def _items(cliente: DynamoDBClient) -> list[dict[str, Any]]:
    lector = TypeDeserializer()
    return [
        {k: lector.deserialize(v) for k, v in item.items()}
        for item in cliente.scan(TableName=TABLA)["Items"]
    ]


# --- Importaciones --------------------------------------------------------------------------


@pytest.fixture(params=["memoria", "dynamodb"])
def importaciones(request: pytest.FixtureRequest) -> RepositorioDeImportaciones:
    if request.param == "memoria":
        return ImportacionesEnMemoria()
    return RepositorioDeImportacionesDynamoDB(request.getfixturevalue("cliente_dynamodb"), TABLA)


INFORME = Informe(
    filas_totales=3,
    nuevas=2,
    ya_importadas=0,
    posibles_duplicadas=(PosibleDuplicada(2, date(2026, 11, 28), 2340, "SÚPER", "tx-1"),),
    errores=(ErrorDeFila(3, "La fecha no es válida."),),
)


def test_crear_obtener_y_terminar(importaciones: RepositorioDeImportaciones) -> None:
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)

    assert importaciones.obtener(USUARIO, ID) == Importacion(ID, Estado.ESPERANDO_ARCHIVO, AHORA)
    assert importaciones.obtener(OTRO_USUARIO, ID) is None
    assert importaciones.empezar_proceso(USUARIO, ID, "etag-1", AHORA) is True
    importaciones.terminar(USUARIO, ID, Estado.COMPLETADA, INFORME, AHORA)
    assert importaciones.obtener(USUARIO, ID) == Importacion(ID, Estado.COMPLETADA, AHORA, INFORME)


def test_una_rechazada_guarda_su_motivo(importaciones: RepositorioDeImportaciones) -> None:
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)
    importaciones.empezar_proceso(USUARIO, ID, "etag-1", AHORA)

    importaciones.terminar(USUARIO, ID, Estado.RECHAZADA, Informe(motivo_rechazo="Vacío."), AHORA)

    importacion = importaciones.obtener(USUARIO, ID)
    assert importacion is not None
    assert (importacion.estado, importacion.informe.motivo_rechazo) == (Estado.RECHAZADA, "Vacío.")


def test_el_cupo_y_el_id_repetido(importaciones: RepositorioDeImportaciones) -> None:
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 2)
    with pytest.raises(ImportacionYaExiste):
        importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 2)
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(OTRO_ID, AHORA), HOY, 2)

    tercera = "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f"
    with pytest.raises(LimiteDeImportaciones):
        importaciones.crear_con_cupo(USUARIO, Importacion.nueva(tercera, AHORA), HOY, 2)
    assert importaciones.obtener(USUARIO, tercera) is None
    # Otro día y otra persona tienen su propio cupo.
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(tercera, AHORA), HOY + timedelta(1), 2)
    importaciones.crear_con_cupo(OTRO_USUARIO, Importacion.nueva(ID, AHORA), HOY, 2)


def test_empezar_el_proceso(importaciones: RepositorioDeImportaciones) -> None:
    assert importaciones.empezar_proceso(USUARIO, ID, "etag-1", AHORA) is False  # no existe
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)

    assert importaciones.empezar_proceso(USUARIO, ID, "etag-1", AHORA) is True
    assert importaciones.empezar_proceso(USUARIO, ID, "etag-1", AHORA) is True  # reintento a medias
    assert importaciones.empezar_proceso(USUARIO, ID, "etag-2", AHORA) is False  # otro archivo
    importaciones.terminar(USUARIO, ID, Estado.COMPLETADA, INFORME, AHORA)
    assert importaciones.empezar_proceso(USUARIO, ID, "etag-1", AHORA) is False  # ya terminada


def test_terminar_solo_si_sigue_procesando(importaciones: RepositorioDeImportaciones) -> None:
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)
    importaciones.terminar(USUARIO, ID, Estado.COMPLETADA, INFORME, AHORA)  # aún esperando

    importacion = importaciones.obtener(USUARIO, ID)
    assert importacion is not None and importacion.estado is Estado.ESPERANDO_ARCHIVO


# --- Solicitudes ----------------------------------------------------------------------------


@pytest.fixture(params=["memoria", "dynamodb"])
def solicitudes(request: pytest.FixtureRequest) -> RepositorioDeSolicitudes:
    if request.param == "memoria":
        return SolicitudesEnMemoria()
    return RepositorioDeSolicitudesDynamoDB(request.getfixturevalue("cliente_dynamodb"), TABLA)


FILA = FilaDelExtracto(2, date(2026, 11, 28), -2340, "SÚPER", "OTROS_GASTOS")
SOLICITUD = solicitud_de(FILA, "IMP-" + "a" * 64, ID)


def test_registrar_una_solicitud(solicitudes: RepositorioDeSolicitudes) -> None:
    assert solicitudes.registrar(USUARIO, SOLICITUD, AHORA) is ResultadoDeRegistro.NUEVA
    assert (
        solicitudes.registrar(USUARIO, SOLICITUD, AHORA)
        is ResultadoDeRegistro.YA_DE_ESTA_IMPORTACION
    )
    de_otra = replace(SOLICITUD, origen_id=OTRO_ID)
    assert solicitudes.registrar(USUARIO, de_otra, AHORA) is ResultadoDeRegistro.YA_IMPORTADA_ANTES
    assert solicitudes.registrar(OTRO_USUARIO, de_otra, AHORA) is ResultadoDeRegistro.NUEVA


# --- Huellas --------------------------------------------------------------------------------


@pytest.fixture(params=["memoria", "dynamodb"])
def huellas(request: pytest.FixtureRequest) -> RepositorioDeHuellas:
    if request.param == "memoria":
        return HuellasEnMemoria()
    return RepositorioDeHuellasDynamoDB(request.getfixturevalue("cliente_dynamodb"), TABLA)


def huella(id_: str = "tx-1", importe: int = -1250, version: int = 1, dia: int = 28) -> Huella:
    return Huella(id_, date(2026, 11, dia), importe, version)


def test_huellas_vivas_por_fecha_e_importe(huellas: RepositorioDeHuellas) -> None:
    huellas.registrar(USUARIO, huella("tx-1"), AHORA)
    huellas.registrar(USUARIO, huella("tx-2"), AHORA)
    huellas.registrar(USUARIO, huella("tx-3", importe=-12500), AHORA)  # empieza igual
    huellas.registrar(USUARIO, huella("tx-4", importe=1250), AHORA)  # ingreso
    huellas.registrar(USUARIO, huella("tx-5", dia=29), AHORA)
    huellas.registrar(OTRO_USUARIO, huella("tx-6"), AHORA)
    huellas.marcar_eliminada(USUARIO, huella("tx-2"), AHORA, CADUCA)

    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == ["tx-1"]
    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -999) == []


def test_las_huellas_respetan_la_version(huellas: RepositorioDeHuellas) -> None:
    huellas.marcar_eliminada(USUARIO, huella(version=2), AHORA, CADUCA)
    huellas.registrar(USUARIO, huella(version=2), AHORA)  # misma versión: gana la lápida
    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == []

    huellas.registrar(USUARIO, huella(version=3), AHORA)
    huellas.marcar_eliminada(USUARIO, huella(version=1), AHORA, CADUCA)  # atrasada
    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == ["tx-1"]


# --- Solo en DynamoDB -----------------------------------------------------------------------


def test_forma_de_los_items(cliente_dynamodb: DynamoDBClient) -> None:
    importaciones = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, TABLA)
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)
    RepositorioDeSolicitudesDynamoDB(cliente_dynamodb, TABLA).registrar(USUARIO, SOLICITUD, AHORA)
    hue = RepositorioDeHuellasDynamoDB(cliente_dynamodb, TABLA)
    hue.registrar(USUARIO, huella(), AHORA)
    hue.marcar_eliminada(USUARIO, huella("tx-9"), AHORA, CADUCA)

    por_sk = {item["SK"]: item for item in _items(cliente_dynamodb)}

    assert por_sk[f"IMPORT#{ID}"] == {
        "PK": f"USER#{USUARIO}",
        "SK": f"IMPORT#{ID}",
        "tipoEntidad": "Importacion",
        "schemaVersion": 1,
        "id": ID,
        "estado": "ESPERANDO_ARCHIVO",
        "creadaEn": "2026-12-07T10:00:00Z",
        "actualizadaEn": "2026-12-07T10:00:00Z",
    }
    cupo = por_sk["IMPORTCUPO#2026-12-07"]
    # Como el cupo de la API: caduca dos días después del inicio del día UTC.
    assert (cupo["importaciones"], cupo["expiraEn"]) == (
        1,
        int(datetime(2026, 12, 9, tzinfo=UTC).timestamp()),
    )
    solicitud = por_sk[f"SOLICITUDTX#{SOLICITUD.id}"]
    assert solicitud["tipoEntidad"] == "SolicitudTransaccion"
    assert solicitud["idImportacion"] == ID
    assert solicitud["correlationId"] == ID
    assert solicitud["solicitud"] == {
        "id": SOLICITUD.id,
        "fecha": "2026-11-28",
        "tipo": "GASTO",
        "importeCentimos": 2340,
        "moneda": "EUR",
        "categoria": "OTROS_GASTOS",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": [],
        "origen": "IMPORTACION",
        "origenId": ID,
        "nota": "SÚPER",
    }
    viva = por_sk["IMPHUELLA#2026-11-28#-1250#tx-1"]
    assert (viva["tipoEntidad"], viva["versionTx"], viva.get("eliminada")) == (
        "HuellaTransaccion",
        1,
        None,
    )
    lapida = por_sk["IMPHUELLA#2026-11-28#-1250#tx-9"]
    assert (lapida["eliminada"], lapida["expiraEn"]) == (True, int(CADUCA.timestamp()))


def test_los_adaptadores_solo_tocan_sus_prefijos(cliente_dynamodb: DynamoDBClient) -> None:
    """Los roles pueden escribir en todo `USER#*`: lo limita el código (como en el ADR 0012)."""
    importaciones = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, TABLA)
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)
    importaciones.empezar_proceso(USUARIO, ID, "etag-1", AHORA)
    importaciones.terminar(USUARIO, ID, Estado.COMPLETADA, INFORME, AHORA)
    RepositorioDeSolicitudesDynamoDB(cliente_dynamodb, TABLA).registrar(USUARIO, SOLICITUD, AHORA)
    RepositorioDeHuellasDynamoDB(cliente_dynamodb, TABLA).registrar(USUARIO, huella(), AHORA)

    prefijos = ("IMPORT#", "IMPORTCUPO#", "SOLICITUDTX#", "IMPHUELLA#")
    assert all(str(item["SK"]).startswith(prefijos) for item in _items(cliente_dynamodb))
