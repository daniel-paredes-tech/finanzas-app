"""Handlers de `finanzas-procesador-importacion` (S3) y `finanzas-proyector-huellas-importacion`
(EventBridge), ADR 0020, con moto."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import quote_plus

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

from contextos.importacion.dominio.importacion import Estado, Importacion
from contextos.importacion.entrada import huellas, procesador
from contextos.importacion.entrada.eventos_de_transaccion import EventoNoValido
from contextos.importacion.infraestructura.repositorio_huellas_dynamodb import (
    RepositorioDeHuellasDynamoDB,
)
from contextos.importacion.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from tests.integracion.importacion.conftest import BUCKET
from tests.integracion.importacion.test_api import ContextoFalso

TABLA = "finanzas-datos-test"
USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
CLAVE = f"{USUARIO}/{ID}.csv"
CSV = "fecha;concepto;importe\n28/11/2026;CAFÉ AÑO;-1,50\n30/11/2026;NÓMINA;1.850,00\n"


def evento_s3(clave: str = CLAVE, etag: str | None = "sin-etag") -> dict[str, Any]:
    """Como lo manda S3: el etag del objeto, sin comillas. None: un evento sin etag."""
    objeto: dict[str, Any] = {"key": quote_plus(clave), "size": 10}
    if etag is not None:
        objeto["eTag"] = etag
    return {
        "Records": [
            {
                "eventSource": "aws:s3",
                "eventName": "ObjectCreated:Post",
                "s3": {
                    "bucket": {"name": BUCKET},
                    "object": objeto,
                },
            }
        ]
    }


@pytest.fixture
def procesar(
    tabla_datos: Table, cliente_s3: S3Client, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Any]:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("BUCKET_IMPORTACIONES", BUCKET)
    procesador._caso_de_uso.cache_clear()
    monkeypatch.setattr("time.sleep", lambda _: None)
    yield lambda e: procesador.handler(
        e, ContextoFalso(function_name="finanzas-procesador-importacion")
    )
    procesador._caso_de_uso.cache_clear()


def preparar(cliente_dynamodb: DynamoDBClient, cliente_s3: S3Client, datos: bytes) -> str:
    """Crea la importación y sube el archivo. Devuelve su etag."""
    importaciones = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, TABLA)
    importaciones.crear_con_cupo(USUARIO, Importacion.nueva(ID, datetime.now(UTC)), date.today(), 3)
    return subir(cliente_s3, datos)


def subir(cliente_s3: S3Client, datos: bytes) -> str:
    return cliente_s3.put_object(Bucket=BUCKET, Key=CLAVE, Body=datos)["ETag"].strip('"')


def solicitudes(cliente_dynamodb: DynamoDBClient) -> list[dict[str, Any]]:
    return [
        i
        for i in cliente_dynamodb.scan(TableName=TABLA)["Items"]
        if i["SK"]["S"].startswith("SOLICITUDTX#")
    ]


def importacion(cliente_dynamodb: DynamoDBClient) -> Importacion:
    resultado = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, TABLA).obtener(USUARIO, ID)
    assert resultado is not None
    return resultado


def test_procesa_un_csv_de_excel_en_windows_1252(
    procesar: Any, cliente_dynamodb: DynamoDBClient, cliente_s3: S3Client
) -> None:
    etag = preparar(cliente_dynamodb, cliente_s3, CSV.encode("cp1252"))

    procesar(evento_s3(etag=etag))

    hecha = importacion(cliente_dynamodb)
    assert hecha.estado is Estado.COMPLETADA
    assert (hecha.informe.filas_totales, hecha.informe.nuevas) == (2, 2)
    solicitudes = [
        i
        for i in cliente_dynamodb.scan(TableName=TABLA)["Items"]
        if i["SK"]["S"].startswith("SOLICITUDTX#")
    ]
    notas = sorted(i["solicitud"]["M"]["nota"]["S"] for i in solicitudes)
    assert notas == ["CAFÉ AÑO", "NÓMINA"]
    assert cliente_s3.list_objects_v2(Bucket=BUCKET).get("KeyCount") == 0  # CSV borrado


def test_un_evento_repetido_no_vuelve_a_procesar(
    procesar: Any, cliente_dynamodb: DynamoDBClient, cliente_s3: S3Client
) -> None:
    etag = preparar(cliente_dynamodb, cliente_s3, CSV.encode("utf-8"))
    procesar(evento_s3(etag=etag))
    antes = importacion(cliente_dynamodb)

    procesar(evento_s3(etag=etag))

    assert importacion(cliente_dynamodb) == antes


# --- Una sola versión del archivo por importación (revisión S-B1) -----------------------------

OTRO_CSV = (CSV + "01/12/2026;OTRA COSA;-1,00\n").encode("utf-8")


def test_otro_archivo_mientras_se_procesa_no_arranca_otro_proceso(
    procesar: Any, cliente_dynamodb: DynamoDBClient, cliente_s3: S3Client
) -> None:
    primero = preparar(cliente_dynamodb, cliente_s3, CSV.encode("utf-8"))
    # Un proceso en curso con el primer archivo (otra Lambda, a mitad).
    repositorio = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, TABLA)
    assert repositorio.empezar_proceso(USUARIO, ID, primero, datetime.now(UTC))
    segundo = subir(cliente_s3, OTRO_CSV)
    assert segundo != primero

    procesar(evento_s3(etag=segundo))

    assert importacion(cliente_dynamodb).estado is Estado.PROCESANDO
    assert solicitudes(cliente_dynamodb) == []
    assert cliente_s3.list_objects_v2(Bucket=BUCKET).get("KeyCount") == 1


def test_el_evento_de_un_archivo_que_ya_se_ha_sustituido_lo_rechaza(
    procesar: Any, cliente_dynamodb: DynamoDBClient, cliente_s3: S3Client
) -> None:
    """S3 responde 412 a GetObject con un If-Match que ya no es el del objeto."""
    primero = preparar(cliente_dynamodb, cliente_s3, CSV.encode("utf-8"))
    subir(cliente_s3, OTRO_CSV)

    procesar(evento_s3(etag=primero))

    rechazada = importacion(cliente_dynamodb)
    assert rechazada.estado is Estado.RECHAZADA
    assert "cambió" in (rechazada.informe.motivo_rechazo or "")
    assert solicitudes(cliente_dynamodb) == []
    assert cliente_s3.list_objects_v2(Bucket=BUCKET).get("KeyCount") == 0


def test_una_subida_con_la_importacion_terminada_se_borra(
    procesar: Any, cliente_dynamodb: DynamoDBClient, cliente_s3: S3Client
) -> None:
    procesar(evento_s3(etag=preparar(cliente_dynamodb, cliente_s3, CSV.encode("utf-8"))))
    antes = importacion(cliente_dynamodb)

    procesar(evento_s3(etag=subir(cliente_s3, OTRO_CSV)))

    assert importacion(cliente_dynamodb) == antes
    assert cliente_s3.list_objects_v2(Bucket=BUCKET).get("KeyCount") == 0
    assert len(solicitudes(cliente_dynamodb)) == 2


def test_un_evento_sin_etag_se_ignora(
    procesar: Any, cliente_dynamodb: DynamoDBClient, cliente_s3: S3Client
) -> None:
    preparar(cliente_dynamodb, cliente_s3, CSV.encode("utf-8"))

    procesar(evento_s3(etag=None))

    assert importacion(cliente_dynamodb).estado is Estado.ESPERANDO_ARCHIVO


def test_una_clave_con_otra_forma_se_ignora(procesar: Any, cliente_s3: S3Client) -> None:
    cliente_s3.put_object(Bucket=BUCKET, Key="otra/cosa.txt", Body=b"x")

    procesar(evento_s3("otra/cosa.txt"))

    assert cliente_s3.list_objects_v2(Bucket=BUCKET).get("KeyCount") == 1  # ni lo toca


def test_los_logs_no_llevan_conceptos_ni_importes(
    procesar: Any,
    cliente_dynamodb: DynamoDBClient,
    cliente_s3: S3Client,
    capsys: pytest.CaptureFixture[str],
) -> None:
    etag = preparar(
        cliente_dynamodb, cliente_s3, b"fecha;concepto;importe\n28/11/2026;SECRETO;-98.765,00\n"
    )

    procesar(evento_s3(etag=etag))

    salida = capsys.readouterr().out
    assert "SECRETO" not in salida and "98765" not in salida and "98.765" not in salida


# --- Huellas --------------------------------------------------------------------------------


def transaccion(origen: str = "MANUAL", **cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f",
        "fecha": "2026-11-28",
        "version": 1,
        "tipo": "GASTO",
        "importeCentimos": 150,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": [],
        "origen": origen,
    }
    if origen != "MANUAL":
        base["origenId"] = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
    return base | cambios


def evento_tx(tipo: str, **detail: Any) -> dict[str, Any]:
    return {
        "id": "eb-1",
        "source": "finanzas.transacciones",
        "detail-type": tipo,
        "detail": {
            "version": 1,
            "idEvento": "e-1",
            "ocurridoEn": "2026-12-07T10:00:00Z",
            "correlationId": "c-1",
            "usuarioId": USUARIO,
        }
        | detail,
    }


@pytest.fixture
def proyectar(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    huellas._caso_de_uso.cache_clear()
    yield lambda e: huellas.handler(
        e, ContextoFalso(function_name="finanzas-proyector-huellas-importacion")
    )
    huellas._caso_de_uso.cache_clear()


def parecidas(cliente_dynamodb: DynamoDBClient, importe: int) -> list[str]:
    return RepositorioDeHuellasDynamoDB(cliente_dynamodb, TABLA).parecidas(
        USUARIO, date(2026, 11, 28), importe
    )


def test_altas_ediciones_y_bajas_mantienen_las_huellas(
    proyectar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    proyectar(evento_tx("TransaccionRegistrada", transaccion=transaccion()))
    assert parecidas(cliente_dynamodb, -150) == ["6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"]

    proyectar(
        evento_tx(
            "TransaccionModificada",
            antes=transaccion(),
            despues=transaccion(version=2, importeCentimos=990),
        )
    )
    assert parecidas(cliente_dynamodb, -150) == []
    assert parecidas(cliente_dynamodb, -990) == ["6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"]

    proyectar(
        evento_tx("TransaccionEliminada", transaccion=transaccion(version=2, importeCentimos=990))
    )
    assert parecidas(cliente_dynamodb, -990) == []


def test_un_ingreso_tiene_la_huella_en_positivo(
    proyectar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    ingreso = transaccion(tipo="INGRESO", categoria="NOMINA", metodoPago="TRANSFERENCIA")
    del ingreso["naturalezaGasto"]

    proyectar(evento_tx("TransaccionRegistrada", transaccion=ingreso))

    assert parecidas(cliente_dynamodb, 150) == ["6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"]


def test_las_importadas_no_dejan_huella(proyectar: Any, cliente_dynamodb: DynamoDBClient) -> None:
    proyectar(
        evento_tx("TransaccionRegistrada", transaccion=transaccion("IMPORTACION", id="IMP-x"))
    )

    assert cliente_dynamodb.scan(TableName=TABLA)["Count"] == 0


@pytest.mark.parametrize("origen", ["PLANTILLA", "RECURRENTE", "TICKET"])
def test_los_demas_origenes_si_dejan_huella(
    proyectar: Any, cliente_dynamodb: DynamoDBClient, origen: str
) -> None:
    proyectar(evento_tx("TransaccionRegistrada", transaccion=transaccion(origen)))

    assert parecidas(cliente_dynamodb, -150) == ["6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"]


@pytest.mark.parametrize(
    ("caso", "malo"),
    [
        (
            "source ajeno",
            evento_tx("TransaccionRegistrada", transaccion=transaccion()) | {"source": "otro"},
        ),
        ("sin transaccion", evento_tx("TransaccionRegistrada")),
        (
            "versión del evento",
            evento_tx("TransaccionRegistrada", transaccion=transaccion(), version=2),
        ),
        (
            "importe raro",
            evento_tx("TransaccionRegistrada", transaccion=transaccion(importeCentimos="9")),
        ),
        ("modificada sin despues", evento_tx("TransaccionModificada", antes=transaccion())),
        (
            "modificada que cambia de fecha",
            evento_tx(
                "TransaccionModificada",
                antes=transaccion(),
                despues=transaccion(fecha="2026-11-29", version=2),
            ),
        ),
    ],
)
def test_un_evento_que_no_cumple_el_contrato_sale_como_excepcion(
    proyectar: Any, caso: str, malo: dict[str, Any]
) -> None:
    with pytest.raises(EventoNoValido):
        proyectar(malo)
