"""El trazador no deja en X-Ray las claves de S3, que empiezan por el `sub` (ADR 0042).

Con el SDK de X-Ray de verdad y S3 y DynamoDB simulados. En otro proceso, porque el SDK parchea
botocore para todo el intérprete y afectaría a los demás tests.
"""

import json
import subprocess
import sys

from tests.arquitectura.analisis import BACKEND

SUB = "11111111-2222-3333-4444-555555555555"
PROGRAMA = f"""
import json
import boto3
from aws_xray_sdk import global_sdk_config
from aws_xray_sdk.core import patch, xray_recorder
from moto import mock_aws
from plataforma.trazas.entrada.trazador import trazador

trazador("prueba")
global_sdk_config.set_sdk_enabled(True)  # fuera de Lambda, Powertools lo apaga
documentos = []


class Emisor:
    def send_entity(self, entidad):
        documentos.append(json.loads(entidad.serialize()))


xray_recorder.configure(service="prueba", sampling=False)
xray_recorder.emitter = Emisor()
patch(["botocore"])
clave = "{SUB}/archivo.csv"
with mock_aws():
    xray_recorder.begin_segment("prueba")
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="cubo-local")
    s3.put_object(Bucket="cubo-local", Key=clave, Body=b"1")
    s3.get_object(Bucket="cubo-local", Key=clave)
    s3.list_objects_v2(Bucket="cubo-local", Prefix="{SUB}/")
    s3.delete_object(Bucket="cubo-local", Key=clave)
    boto3.client("dynamodb", region_name="us-east-1").create_table(
        TableName="tabla-local",
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[{{"AttributeName": "PK", "KeyType": "HASH"}}],
        AttributeDefinitions=[{{"AttributeName": "PK", "AttributeType": "S"}}],
    )
    xray_recorder.end_segment()
print(json.dumps(documentos))
"""


def test_las_trazas_guardan_la_operacion_pero_no_la_clave_ni_el_prefijo() -> None:
    proceso = subprocess.run(
        [sys.executable, "-c", PROGRAMA],
        cwd=BACKEND,
        env={
            "AWS_ACCESS_KEY_ID": "prueba",
            "AWS_SECRET_ACCESS_KEY": "prueba",
            "AWS_CONFIG_FILE": "/dev/null",
            "AWS_SHARED_CREDENTIALS_FILE": "/dev/null",
            "AWS_EC2_METADATA_DISABLED": "true",
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proceso.returncode == 0, proceso.stderr[-2000:]
    trazas = proceso.stdout
    operaciones = {s["aws"]["operation"] for d in json.loads(trazas) for s in d["subsegments"]}
    # Si no se hubiera trazado nada, la ausencia del `sub` no probaría nada.
    assert {"PutObject", "GetObject", "ListObjectsV2", "DeleteObject"} <= operaciones
    assert "tabla-local" in trazas  # lo que no identifica a nadie se sigue guardando
    assert SUB not in trazas
