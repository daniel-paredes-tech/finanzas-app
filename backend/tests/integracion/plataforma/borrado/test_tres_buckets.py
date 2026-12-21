"""El borrado de una persona con tres buckets (ADR 0027, enmienda de la mejora 05).

`desde_entorno()` construye los adaptadores reales con las variables que fija
`scripts/borrar-usuario.sh`; ahora incluye `BUCKET_PORTABILIDAD`, donde viven los ZIP exportados,
las subidas y las partes de una importación (`<sub>/...`). Moto para DynamoDB, S3, SNS y SQS; la
cuenta de Cognito, en memoria (como en `test_cli.py`).
"""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

from plataforma.borrado.aplicacion.borrar_usuario import BorrarUsuario
from plataforma.borrado.aplicacion.hacer_inventario import HacerInventario
from plataforma.borrado.entrada import dependencias
from tests.integracion.conftest import REGION
from tests.unit.plataforma.borrado.dobles import OTRO_USUARIO, USUARIO, CuentaEnMemoria, Registro

TICKETS = "finanzas-tickets-test"
IMPORTACIONES = "finanzas-importaciones-test"
PORTABILIDAD = "finanzas-portabilidad-test"
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
SUYAS_EN_PORTABILIDAD = [
    f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip",
    f"{USUARIO}/exportaciones/{ID}/plantillas.parte.json",
    f"{USUARIO}/importaciones/{ID}/archivo.subida.zip",
    f"{USUARIO}/importaciones/{ID}/plantillas.import.json",
]
AJENAS_EN_PORTABILIDAD = [
    f"{OTRO_USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip",
    f"{USUARIO}-falso/exportaciones/{ID}/mis-datos-finanzas.zip",  # empieza igual, no es su carpeta
]


def claves(s3: S3Client, bucket: str) -> list[str]:
    respuesta = s3.list_objects_v2(Bucket=bucket)
    return sorted(str(o["Key"]) for o in respuesta.get("Contents", []))


class Montaje:
    def __init__(self, s3: S3Client) -> None:
        self.s3 = s3
        self.esperas: list[float] = []
        self.al_esperar: Callable[[], object] | None = None

    def dormir(self, segundos: float) -> None:
        self.esperas.append(segundos)
        if self.al_esperar is not None:
            self.al_esperar()
            self.al_esperar = None  # solo la primera espera: imita un único reintento tardío

    def adaptadores(self) -> tuple[HacerInventario, BorrarUsuario]:
        return dependencias.desde_entorno()


@pytest.fixture
def montaje(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Montaje:
    s3 = boto3.client("s3", region_name=REGION)
    for bucket in (TICKETS, IMPORTACIONES, PORTABILIDAD):
        s3.create_bucket(
            Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "eu-south-2"}
        )
    s3.put_object(Bucket=TICKETS, Key=f"{USUARIO}/foto.jpg", Body=b"x")
    s3.put_object(Bucket=TICKETS, Key=f"{OTRO_USUARIO}/foto.jpg", Body=b"x")
    s3.put_object(Bucket=IMPORTACIONES, Key=f"{USUARIO}/extracto.csv", Body=b"x")
    for clave in (*SUYAS_EN_PORTABILIDAD, *AJENAS_EN_PORTABILIDAD):
        s3.put_object(Bucket=PORTABILIDAD, Key=clave, Body=b"x")
    tema = boto3.client("sns", region_name=REGION).create_topic(Name="avisos-test")["TopicArn"]

    for variable, valor in {
        "AWS_REGION": REGION,
        "TABLA_DATOS": tabla_datos.name,
        "BUCKET_TICKETS": TICKETS,
        "BUCKET_IMPORTACIONES": IMPORTACIONES,
        "BUCKET_PORTABILIDAD": PORTABILIDAD,
        "ARN_TEMA_AVISOS": tema,
        "USER_POOL_ID": "eu-south-2_PRUEBA",
    }.items():
        monkeypatch.setenv(variable, valor)
    resultado = Montaje(s3)
    # Cognito no está en moto sin `joserfc`, y ninguna prueba espera de verdad.
    cuenta = CuentaEnMemoria(Registro(), {USUARIO, OTRO_USUARIO})
    monkeypatch.setattr(dependencias, "CuentaCognito", lambda cliente, pool: cuenta)
    monkeypatch.setattr(dependencias, "time", SimpleNamespace(sleep=resultado.dormir))
    return resultado


def test_el_inventario_cuenta_los_archivos_de_los_tres_buckets(montaje: Montaje) -> None:
    inventario, _ = montaje.adaptadores()

    resultado = inventario.ejecutar(USUARIO)

    assert resultado.archivos == {"tickets": 1, "importaciones": 1, "portabilidad": 4}


def test_borrar_vacia_su_carpeta_en_portabilidad_y_deja_lo_de_los_demas(montaje: Montaje) -> None:
    _, borrar = montaje.adaptadores()

    informe = borrar.ejecutar(USUARIO)

    assert informe.archivos_borrados == {"tickets": 1, "importaciones": 1, "portabilidad": 4}
    assert claves(montaje.s3, PORTABILIDAD) == sorted(AJENAS_EN_PORTABILIDAD)
    assert claves(montaje.s3, TICKETS) == [f"{OTRO_USUARIO}/foto.jpg"]
    assert claves(montaje.s3, IMPORTACIONES) == []


def test_repetir_el_borrado_no_borra_nada_mas_y_no_falla(montaje: Montaje) -> None:
    _, borrar = montaje.adaptadores()
    borrar.ejecutar(USUARIO)

    informe = borrar.ejecutar(USUARIO)

    assert informe.archivos_borrados == {"tickets": 0, "importaciones": 0, "portabilidad": 0}
    assert claves(montaje.s3, PORTABILIDAD) == sorted(AJENAS_EN_PORTABILIDAD)


def test_un_archivo_que_aparece_en_portabilidad_durante_la_espera_tambien_se_borra(
    montaje: Montaje,
) -> None:
    """Una subida con el token aún vigente, o una montadora que termina tarde."""
    _, borrar = montaje.adaptadores()
    tarde = f"{USUARIO}/exportaciones/{ID}/transacciones.parte.json"
    montaje.al_esperar = lambda: montaje.s3.put_object(Bucket=PORTABILIDAD, Key=tarde, Body=b"x")

    informe = borrar.ejecutar(USUARIO)

    assert informe.verificaciones == 2
    assert informe.archivos_borrados["portabilidad"] == 5
    assert claves(montaje.s3, PORTABILIDAD) == sorted(AJENAS_EN_PORTABILIDAD)


def test_sin_el_bucket_de_portabilidad_en_el_entorno_no_se_construye_nada(
    montaje: Montaje, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin la variable, borrar dejaría los ZIP exportados: mejor no empezar."""
    monkeypatch.delenv("BUCKET_PORTABILIDAD")

    with pytest.raises(RuntimeError, match="BUCKET_PORTABILIDAD"):
        montaje.adaptadores()


def test_un_bucket_de_portabilidad_vacio_en_el_entorno_tambien_falla(
    montaje: Montaje, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUCKET_PORTABILIDAD", "")

    with pytest.raises(RuntimeError, match="BUCKET_PORTABILIDAD"):
        montaje.adaptadores()


def test_los_datos_de_la_tabla_tambien_se_borran_junto_a_los_archivos(
    montaje: Montaje, tabla_datos: Table
) -> None:
    for sk in ("PROFILE", f"EXPORT#{ID}", f"IMPORTCOMPLETA#{ID}", "PORTCUPO#2026-12-20"):
        tabla_datos.put_item(Item={"PK": f"USER#{USUARIO}", "SK": sk})
    tabla_datos.put_item(Item={"PK": f"USER#{OTRO_USUARIO}", "SK": f"EXPORT#{ID}"})
    _, borrar = montaje.adaptadores()

    informe = borrar.ejecutar(USUARIO)

    pendientes: Any = tabla_datos.scan()["Items"]
    assert [i["PK"] for i in pendientes] == [f"USER#{OTRO_USUARIO}"]
    assert informe.items_borrados == 4
