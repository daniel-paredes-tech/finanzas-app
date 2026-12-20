"""El 429 `cupo-agotado` emite la métrica `CupoAgotado` (auditoría H-17; CLAUDE.md 3.6).

Hasta ahora el cupo diario (ADR 0019) rechazaba sin dejar rastro en las métricas: no había forma de
ver cuánta gente lo agota. La métrica lleva la dimensión `tipo` (`lectura` o `escritura`) y nunca
el `sub` de la persona ni ningún dato suyo (CLAUDE.md 4, "Datos de otras personas").

Sin AWS: el contador es un falso en memoria. Las métricas (EMF) salen por stdout al cerrarse la
invocación; el envoltorio de este test hace de handler de Lambda, como en producción.
"""

import json
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from aws_lambda_powertools import Metrics
from aws_lambda_powertools.event_handler import APIGatewayHttpResolver, Response
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.cupo import LimitesDeCupo
from compartido.identidad import NoAutenticado
from plataforma.cupo.entrada.cupo_http import Cupo, instalar_cupo
from tests.integracion.eventos_http import USUARIO, evento
from tests.unit.compartido.test_cupo import ContadorEnMemoria

AHORA = datetime(2026, 12, 7, 18, 0, tzinfo=UTC)
SIN_CONTEXTO = cast(LambdaContext, None)
METRICA = "CupoAgotado"


class ApiDePrueba:
    def __init__(self, limites: LimitesDeCupo) -> None:
        self.app = APIGatewayHttpResolver()
        instalar_cupo(self.app, Cupo(ContadorEnMemoria(), limites, lambda: AHORA))

        @self.app.get("/v1/cosas")
        def leer() -> dict[str, Any]:
            return {"ok": True}

        @self.app.post("/v1/cosas")
        def escribir() -> dict[str, Any]:
            return {"ok": True}

        # El handler de Lambda: la métrica se vuelca al terminar la invocación.
        self._metricas = Metrics(namespace="finanzas-test")

        @self._metricas.log_metrics
        def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
            return self.app.resolve(event, context)

        self.handler = handler

    def llamar(self, metodo: str, **opciones: Any) -> int:
        cuerpo: dict[str, Any] | None = {} if metodo == "POST" else None
        respuesta = self.handler(
            evento(metodo, "/v1/cosas", cuerpo=cuerpo, **opciones), SIN_CONTEXTO
        )
        return int(respuesta["statusCode"])


def emf_de(salida: str) -> list[dict[str, Any]]:
    """Los documentos EMF (con `_aws`) que hay en la salida estándar."""
    documentos = []
    for linea in salida.splitlines():
        if linea.startswith("{") and '"_aws"' in linea:
            documentos.append(json.loads(linea))
    return documentos


def _valor(documento: dict[str, Any], nombre: str) -> int:
    bruto = documento[nombre]
    return int(bruto[0] if isinstance(bruto, list) else bruto)


def cupo_agotado(salida: str) -> list[dict[str, Any]]:
    """Los documentos EMF que declaran la métrica `CupoAgotado`."""
    return [
        documento
        for documento in emf_de(salida)
        if any(
            metrica["Name"] == METRICA
            for grupo in documento["_aws"]["CloudWatchMetrics"]
            for metrica in grupo["Metrics"]
        )
    ]


def dimensiones(documento: dict[str, Any]) -> set[str]:
    return {
        nombre
        for grupo in documento["_aws"]["CloudWatchMetrics"]
        for conjunto in grupo["Dimensions"]
        for nombre in conjunto
    }


@pytest.fixture
def api() -> ApiDePrueba:
    return ApiDePrueba(LimitesDeCupo(escrituras=2, lecturas=3))


def test_al_agotarse_las_escrituras_emite_cupo_agotado_con_tipo_escritura(
    api: ApiDePrueba, capsys: pytest.CaptureFixture[str]
) -> None:
    api.llamar("POST")
    api.llamar("POST")
    capsys.readouterr()  # lo anterior (dentro del cupo) no importa

    assert api.llamar("POST") == 429

    emitidas = cupo_agotado(capsys.readouterr().out)
    assert len(emitidas) == 1, "debería haber una métrica CupoAgotado en la salida"
    assert _valor(emitidas[0], METRICA) == 1
    assert "tipo" in dimensiones(emitidas[0])
    assert emitidas[0]["tipo"] == "escritura"


def test_al_agotarse_las_lecturas_emite_cupo_agotado_con_tipo_lectura(
    api: ApiDePrueba, capsys: pytest.CaptureFixture[str]
) -> None:
    for _ in range(3):
        api.llamar("GET")
    capsys.readouterr()

    assert api.llamar("GET") == 429

    emitidas = cupo_agotado(capsys.readouterr().out)
    assert len(emitidas) == 1, "debería haber una métrica CupoAgotado en la salida"
    assert emitidas[0]["tipo"] == "lectura"


def test_dentro_del_cupo_no_se_emite_la_metrica(
    api: ApiDePrueba, capsys: pytest.CaptureFixture[str]
) -> None:
    assert api.llamar("POST") == 200
    assert api.llamar("GET") == 200

    assert cupo_agotado(capsys.readouterr().out) == []


def test_cada_rechazo_suma_uno(api: ApiDePrueba, capsys: pytest.CaptureFixture[str]) -> None:
    api.llamar("POST")
    api.llamar("POST")
    capsys.readouterr()

    for _ in range(3):
        assert api.llamar("POST") == 429

    total = sum(_valor(d, METRICA) for d in cupo_agotado(capsys.readouterr().out))
    assert total == 3


def test_agotar_las_escrituras_no_emite_nada_al_leer(
    api: ApiDePrueba, capsys: pytest.CaptureFixture[str]
) -> None:
    for _ in range(3):
        api.llamar("POST")
    capsys.readouterr()

    assert api.llamar("GET") == 200

    assert cupo_agotado(capsys.readouterr().out) == []


def test_la_metrica_no_lleva_el_sub_ni_ningun_dato_de_la_persona(
    api: ApiDePrueba, capsys: pytest.CaptureFixture[str]
) -> None:
    for _ in range(3):
        api.llamar("POST")

    salida = capsys.readouterr().out

    assert cupo_agotado(salida), "debería haber una métrica CupoAgotado en la salida"
    assert USUARIO not in salida
    for documento in cupo_agotado(salida):
        assert dimensiones(documento) <= {"tipo", "service"}


def test_sin_identidad_no_se_gasta_cupo_ni_se_emite_la_metrica(
    api: ApiDePrueba, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_autenticado(_: NoAutenticado) -> Response[Any]:
        return Response(status_code=401, content_type="application/json", body="{}")

    api.app.exception_handler(NoAutenticado)(no_autenticado)

    assert api.llamar("GET", usuario=None) == 401

    assert cupo_agotado(capsys.readouterr().out) == []
