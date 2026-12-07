"""Tests del middleware del cupo diario (ADR 0019) sobre una app mínima de Powertools.

Sin contexto ni AWS: el contador es un falso en memoria y el reloj es fijo. Comprueba lo que
comparten las tres APIs: el 429 `problem+json` con `Retry-After`, que la ruta no se ejecuta
al agotarse el cupo y que sin identidad no se gasta nada.
"""

from datetime import UTC, datetime
from typing import Any, cast

import pytest
from aws_lambda_powertools.event_handler import APIGatewayHttpResolver, Response
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.cupo import LimitesDeCupo
from compartido.identidad import NoAutenticado
from plataforma.cupo.entrada.cupo_http import Cupo, instalar_cupo, limites_desde_entorno
from tests.integracion.eventos_http import USUARIO, Respuesta, evento
from tests.unit.compartido.test_cupo import ContadorEnMemoria

OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
AHORA = datetime(2026, 12, 7, 18, 0, tzinfo=UTC)
# El middleware no usa el contexto de Lambda.
SIN_CONTEXTO = cast(LambdaContext, None)


class AppDePrueba:
    def __init__(self, limites: LimitesDeCupo) -> None:
        self.contador = ContadorEnMemoria()
        self.ejecuciones: list[str] = []
        self.app = APIGatewayHttpResolver()
        instalar_cupo(self.app, Cupo(self.contador, limites, lambda: AHORA))

        @self.app.get("/v1/cosas")
        def leer() -> dict[str, Any]:
            self.ejecuciones.append("GET")
            return {"ok": True}

        @self.app.post("/v1/cosas")
        def escribir() -> dict[str, Any]:
            self.ejecuciones.append("POST")
            return {"ok": True}

        def no_autenticado(_: NoAutenticado) -> Response[Any]:
            return Response(status_code=401, content_type="application/json", body="{}")

        self.app.exception_handler(NoAutenticado)(no_autenticado)

    def llamar(self, metodo: str, **opciones: Any) -> Respuesta:
        return Respuesta.de(self.app.resolve(evento(metodo, "/v1/cosas", **opciones), SIN_CONTEXTO))


@pytest.fixture
def prueba() -> AppDePrueba:
    return AppDePrueba(LimitesDeCupo(escrituras=2, lecturas=3))


def test_dentro_del_cupo_la_ruta_se_ejecuta(prueba: AppDePrueba) -> None:
    respuesta = prueba.llamar("POST", cuerpo={})

    assert respuesta.status == 200
    assert prueba.ejecuciones == ["POST"]


def test_al_agotarse_responde_429_problem_json_con_retry_after_y_no_ejecuta_la_ruta(
    prueba: AppDePrueba,
) -> None:
    prueba.llamar("POST", cuerpo={})
    prueba.llamar("POST", cuerpo={})

    respuesta = prueba.llamar("POST", cuerpo={})

    assert respuesta.status == 429
    assert respuesta.cabeceras["content-type"] == "application/problem+json"
    assert respuesta.cabeceras["retry-after"] == str(6 * 3600)
    assert respuesta.cuerpo == {
        "type": "urn:finanzas:problema:cupo-agotado",
        "title": "Se ha agotado el cupo diario",
        "status": 429,
        "detail": "Cupo diario de escrituras agotado.",
    }
    assert prueba.ejecuciones == ["POST", "POST"]


def test_agotar_las_escrituras_no_bloquea_las_lecturas(prueba: AppDePrueba) -> None:
    for _ in range(3):
        prueba.llamar("POST", cuerpo={})

    assert prueba.llamar("GET").status == 200


def test_el_cupo_de_una_persona_no_afecta_a_otra(prueba: AppDePrueba) -> None:
    for _ in range(3):
        prueba.llamar("POST", cuerpo={})

    assert prueba.llamar("POST", cuerpo={}, usuario=OTRO_USUARIO).status == 200


def test_el_usuario_sale_del_token(prueba: AppDePrueba) -> None:
    prueba.llamar("GET")

    claves = {clave for clave, *_ in prueba.contador.llamadas}
    assert claves == {f"cupo#{USUARIO}#2026-12-07"}


def test_sin_identidad_no_se_gasta_cupo_y_responde_el_manejador_de_la_api(
    prueba: AppDePrueba,
) -> None:
    respuesta = prueba.llamar("GET", usuario=None)

    assert respuesta.status == 401
    assert prueba.contador.llamadas == []
    assert prueba.ejecuciones == []


def test_una_ruta_que_no_existe_sigue_dando_404(prueba: AppDePrueba) -> None:
    """Powertools pasa también por los middlewares globales cuando no encuentra la ruta, así
    que gasta una lectura. Es inocuo: API Gateway solo envía a la Lambda sus rutas declaradas."""
    crudo = prueba.app.resolve(evento("GET", "/v1/no-existe"), SIN_CONTEXTO)

    assert crudo["statusCode"] == 404


# --- Límites desde el entorno -------------------------------------------------------------


def test_sin_variables_los_limites_son_los_del_adr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CUPO_ESCRITURAS_DIA", raising=False)
    monkeypatch.delenv("CUPO_LECTURAS_DIA", raising=False)

    assert limites_desde_entorno() == LimitesDeCupo(escrituras=300, lecturas=3000)


def test_las_variables_cambian_los_limites(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CUPO_ESCRITURAS_DIA", "5")
    monkeypatch.setenv("CUPO_LECTURAS_DIA", "50")

    assert limites_desde_entorno() == LimitesDeCupo(escrituras=5, lecturas=50)


@pytest.mark.parametrize("valor", ["0", "-3", "diez", "2.5", ""])
def test_un_valor_invalido_falla_al_arrancar(monkeypatch: pytest.MonkeyPatch, valor: str) -> None:
    """Mejor un fallo en el arranque en frío que una API sin límite o con uno absurdo."""
    monkeypatch.setenv("CUPO_ESCRITURAS_DIA", valor)

    with pytest.raises(ValueError):
        limites_desde_entorno()
