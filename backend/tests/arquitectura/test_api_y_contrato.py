"""Fitness functions de las APIs frente al contrato (ADR 0035): FF-09b y FF-20.

- FF-09b: paridad entre `contratos/api/openapi.yaml` y los `@app.<verbo>("<ruta>")` de los
  `entrada/api.py`; cada `POST` llama a `clave_de_idempotencia` y cada `PUT` y `DELETE` a
  `version_esperada` (CLAUDE.md 3.4 y 3.5). `test_openapi.py` solo mira el contrato: el handler
  podría olvidar la cabecera y nada fallaría hasta una E2E.
- FF-20: todo `entrada/api.py` instala el cupo diario con `instalar_cupo` (ADR 0019).
"""

import ast

from tests.arquitectura.analisis import (
    CONTRATOS,
    api_de_los_contextos,
    leer_yaml,
    llamadas_a,
    problemas_de_excepciones,
    relativo,
    verbos_de_decoradores_app,
)

Operacion = tuple[str, str]  # (VERBO, ruta del contrato)
Manejador = tuple[str, str, set[str]]  # (VERBO, ruta, funciones que llama)

# El `PUT` de presupuestos también crea (If-None-Match: *): lee la versión con `version_del_put`,
# que delega en `version_esperada` (ADR 0022).
EXCEPCIONES_DE_VERSION: dict[str, str] = {
    "PUT /v1/presupuestos/{categoria}": "crea con If-None-Match y cambia con If-Match (ADR 0022)",
}


def operaciones_del_contrato(openapi: dict[str, object]) -> set[Operacion]:
    paths = openapi["paths"]
    assert isinstance(paths, dict)
    return {
        (metodo.upper(), ruta)
        for ruta, item in paths.items()
        for metodo in item
        if metodo in {"get", "post", "put", "delete", "patch"}
    }


def manejadores_de(codigo: str) -> list[Manejador]:
    return [
        # Solo el cuerpo: el propio decorador `app.put(...)` no cuenta como llamada.
        (verbo.upper(), ruta, set().union(*(llamadas_a(s) for s in funcion.body)))
        for verbo, ruta, funcion in verbos_de_decoradores_app(codigo)
    ]


def problemas_de_paridad(
    contrato: set[Operacion],
    manejadores: list[Manejador],
    excepciones_de_version: dict[str, str] | None = None,
) -> list[str]:
    excepciones = excepciones_de_version or {}
    problemas: list[str] = []
    rutas_con_handler = {(verbo, ruta) for verbo, ruta, _ in manejadores}
    for verbo, ruta in sorted(contrato - rutas_con_handler):
        problemas.append(f"{verbo} {ruta}: está en el contrato y ningún handler la atiende")
    for verbo, ruta in sorted(rutas_con_handler - contrato):
        problemas.append(f"{verbo} {ruta}: hay un handler y no está en el contrato")
    for verbo, ruta, llamadas in manejadores:
        clave = f"{verbo} {ruta}"
        if verbo == "POST" and "clave_de_idempotencia" not in llamadas:
            problemas.append(f"{clave}: el POST no llama a clave_de_idempotencia (Idempotency-Key)")
        if verbo in {"PUT", "DELETE"}:
            admitidas = {"version_esperada"}
            if clave in excepciones:
                admitidas.add("version_del_put")
            if not admitidas & llamadas:
                problemas.append(f"{clave}: no llama a version_esperada (If-Match, 412 y 428)")
    return problemas


def test_el_contrato_y_los_handlers_coinciden() -> None:
    """FF-09b (CLAUDE.md 3.4 y 3.5): cada operación del contrato tiene su handler y al revés; los
    POST exigen la clave de idempotencia y los PUT y DELETE el If-Match."""
    contrato = operaciones_del_contrato(leer_yaml(CONTRATOS / "api" / "openapi.yaml"))
    manejadores: list[Manejador] = []
    for api in api_de_los_contextos():
        manejadores += manejadores_de(api.read_text(encoding="utf-8"))

    assert len(contrato) >= 29
    problemas = problemas_de_paridad(contrato, manejadores, EXCEPCIONES_DE_VERSION)
    assert not problemas, "\n".join(problemas)


def test_las_excepciones_de_version_citan_su_fuente() -> None:
    sin_archivo = problemas_de_excepciones(EXCEPCIONES_DE_VERSION, existe=lambda _: True)

    assert sin_archivo == []


def test_el_comprobador_detecta_una_ruta_del_contrato_sin_handler() -> None:
    contrato = {("GET", "/v1/a"), ("GET", "/v1/b")}

    assert problemas_de_paridad(contrato, [("GET", "/v1/a", set())]) == [
        "GET /v1/b: está en el contrato y ningún handler la atiende"
    ]


def test_el_comprobador_detecta_un_handler_sin_ruta_en_el_contrato() -> None:
    manejadores: list[Manejador] = [("GET", "/v1/a", set()), ("GET", "/v1/c", set())]

    assert problemas_de_paridad({("GET", "/v1/a")}, manejadores) == [
        "GET /v1/c: hay un handler y no está en el contrato"
    ]


def test_el_comprobador_detecta_un_post_sin_clave_de_idempotencia() -> None:
    assert problemas_de_paridad({("POST", "/v1/a")}, [("POST", "/v1/a", {"ejecutar"})]) == [
        "POST /v1/a: el POST no llama a clave_de_idempotencia (Idempotency-Key)"
    ]
    con_clave: list[Manejador] = [("POST", "/v1/a", {"clave_de_idempotencia"})]
    assert problemas_de_paridad({("POST", "/v1/a")}, con_clave) == []


def test_el_comprobador_detecta_un_delete_y_un_put_sin_version_esperada() -> None:
    contrato = {("DELETE", "/v1/a/{id}"), ("PUT", "/v1/a/{id}")}
    manejadores: list[Manejador] = [
        ("DELETE", "/v1/a/{id}", set()),
        ("PUT", "/v1/a/{id}", {"version_esperada"}),
    ]

    assert problemas_de_paridad(contrato, manejadores) == [
        "DELETE /v1/a/{id}: no llama a version_esperada (If-Match, 412 y 428)"
    ]


def test_la_excepcion_de_presupuestos_admite_version_del_put_y_solo_esa() -> None:
    contrato = {("PUT", "/v1/p/{c}"), ("PUT", "/v1/q/{c}")}
    manejadores: list[Manejador] = [
        ("PUT", "/v1/p/{c}", {"version_del_put"}),
        ("PUT", "/v1/q/{c}", {"version_del_put"}),
    ]
    excepciones = {"PUT /v1/p/{c}": "ADR 0022"}

    assert problemas_de_paridad(contrato, manejadores, excepciones) == [
        "PUT /v1/q/{c}: no llama a version_esperada (If-Match, 412 y 428)"
    ]


def test_el_extractor_de_rutas_convierte_los_parametros_de_powertools() -> None:
    codigo = (
        "def crear_app():\n"
        "    @app.put('/v1/transacciones/<fecha>/<id_>')\n"
        "    def editar(fecha, id_):\n"
        "        return version_esperada(h)\n"
        "    @app.get('/v1/presupuestos/<categoria>')\n"
        "    def ver(categoria): ...\n"
        "    @otra.get('/v1/no')\n"
        "    def no(): ...\n"
    )

    assert manejadores_de(codigo) == [
        ("PUT", "/v1/transacciones/{fecha}/{id}", {"version_esperada"}),
        ("GET", "/v1/presupuestos/{categoria}", set()),
    ]


# --- FF-20 ---------------------------------------------------------------------------------


def instala_el_cupo(codigo: str) -> bool:
    return "instalar_cupo" in llamadas_a(ast.parse(codigo))


def test_toda_api_instala_el_cupo_diario() -> None:
    """FF-20 (ADR 0019): el cupo por persona está en todas las APIs."""
    apis = api_de_los_contextos()
    assert len(apis) >= 7
    sin_cupo = [
        relativo(api) for api in apis if not instala_el_cupo(api.read_text(encoding="utf-8"))
    ]

    assert sin_cupo == []


def test_el_comprobador_del_cupo_detecta_una_api_sin_instalar_cupo() -> None:
    sin = "def crear_app(d):\n    app = APIGatewayHttpResolver()\n    return app\n"
    con = "def crear_app(d):\n    app = X()\n    instalar_cupo(app, d.cupo)\n    return app\n"

    assert not instala_el_cupo(sin)
    assert instala_el_cupo(con)


def test_el_comprobador_del_cupo_no_se_deja_engañar_por_un_import_o_un_comentario() -> None:
    codigo = (
        "from plataforma.cupo.entrada.cupo_http import instalar_cupo\n"
        "# instalar_cupo(app, cupo)\n"
        "def crear_app(d):\n    return None\n"
    )

    assert not instala_el_cupo(codigo)
