"""Tests de los contratos de eventos (`contratos/eventos/`, docs/eventos.md, ADR 0015).

Comprueban que los esquemas aceptan y rechazan lo que deben, que su nombre y su `$id`
coinciden, y que sus listas son las del contrato de la API. Los tests de productor (los
traductores) y de consumidores llegan con su código y usan el mismo fixture.
"""

import re
from collections.abc import Callable
from typing import Any

import pytest
from jsonschema import Draft202012Validator

# La firma del fixture errores_de_evento (tests/conftest.py). No se importa del conftest: pytest
# lo carga por su cuenta, y con --import-mode=importlib importarlo otra vez lo duplicaría.
Errores = Callable[[str, Any], list[str]]

EVENTOS_DE_TRANSACCION = (
    "TransaccionRegistrada.v1",
    "TransaccionModificada.v1",
    "TransaccionEliminada.v1",
)
# Mejora 05 (ADR 0036): sus contratos se prueban en test_portabilidad_eventos.py.
EVENTOS_DE_PORTABILIDAD = ("ExportacionSolicitada.v1", "ImportacionConfirmada.v1")
RESUMEN = "ResumenMensualRecalculado.v1"
SOLICITADA = "TransaccionSolicitada.v1"
COMUN = "comun.v1"
ID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
ID_PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"


def gasto(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "fecha": "2026-12-03",
        "version": 1,
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["viaje-lisboa"],
        "origen": "PLANTILLA",
        "origenId": ID_PLANTILLA,
    }
    return base | cambios


def ingreso(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "fecha": "2026-12-01",
        "version": 1,
        "tipo": "INGRESO",
        "importeCentimos": 180000,
        "moneda": "EUR",
        "categoria": "NOMINA",
        "metodoPago": "TRANSFERENCIA",
        "etiquetas": [],
        "origen": "MANUAL",
    }
    return base | cambios


def sin(datos: dict[str, Any], *campos: str) -> dict[str, Any]:
    return {clave: valor for clave, valor in datos.items() if clave not in campos}


def envoltura(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "version": 1,
        "idEvento": "c4ca4238a0b923820dcc509a6f75849b",
        "ocurridoEn": "2026-12-03T10:00:00Z",
        "correlationId": "JZ3K6hgYIAMEJ8g=",
        "usuarioId": "a1b2c3d4-0000-7000-8000-000000000001",
    }
    return base | cambios


def evento(nombre: str, detail: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    """Como lo entrega EventBridge: con los campos de su envoltura, que el esquema no fija."""
    base: dict[str, Any] = {
        "version": "0",
        "id": "53dc4d37-cffa-4f76-80c9-8b7d4a4d2eaa",
        "detail-type": nombre.split(".")[0],
        "source": "finanzas.transacciones",
        "account": "000000000000",
        "time": "2026-12-03T10:00:01Z",
        "region": "eu-south-2",
        "resources": [],
        "detail": detail,
    }
    return base | cambios


def registrada(transaccion: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    return evento("TransaccionRegistrada.v1", envoltura(transaccion=transaccion, **cambios))


# --- Los archivos ----------------------------------------------------------------------


def test_estan_todos_los_esquemas(esquemas_de_eventos: dict[str, dict[str, Any]]) -> None:
    assert set(esquemas_de_eventos) == {
        COMUN,
        RESUMEN,
        SOLICITADA,
        *EVENTOS_DE_TRANSACCION,
        *EVENTOS_DE_PORTABILIDAD,
    }


def test_cada_archivo_es_un_esquema_2020_12_valido(
    esquemas_de_eventos: dict[str, dict[str, Any]],
) -> None:
    for esquema in esquemas_de_eventos.values():
        assert esquema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        Draft202012Validator.check_schema(esquema)


def test_el_nombre_del_archivo_es_el_id(esquemas_de_eventos: dict[str, dict[str, Any]]) -> None:
    for nombre, esquema in esquemas_de_eventos.items():
        coincidencia = re.fullmatch(r"(\w+)\.v([1-9][0-9]*)", nombre)
        assert coincidencia, nombre
        evento_, version = coincidencia.groups()
        assert esquema["$id"] == f"urn:finanzas:eventos:{evento_}:v{version}"


@pytest.mark.parametrize("nombre", EVENTOS_DE_TRANSACCION)
def test_detail_type_y_version_son_los_del_nombre(
    esquemas_de_eventos: dict[str, dict[str, Any]], nombre: str
) -> None:
    evento_, version = nombre.split(".v")
    propiedades = esquemas_de_eventos[nombre]["properties"]

    assert propiedades["detail-type"] == {"const": evento_}
    assert propiedades["source"] == {"const": "finanzas.transacciones"}
    assert propiedades["detail"]["properties"]["version"] == {"const": int(version)}
    # Cerrado: un campo nuevo exige una versión nueva del evento (ningún dato sale sin querer).
    assert propiedades["detail"]["unevaluatedProperties"] is False


# --- Las listas son las de la API --------------------------------------------------------

DEFINICIONES_COPIADAS = (
    "Mes",
    "Centimos",
    "IdTransaccion",
    "Fecha",
    "Instante",
    "Tipo",
    "CategoriaGasto",
    "CategoriaIngreso",
    "MetodoPago",
    "NaturalezaGasto",
    "Origen",
    "IdOrigen",
    "ImporteCentimos",
    "Etiqueta",
)


def _sin_textos(definicion: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in definicion.items() if k not in ("description", "examples")}


@pytest.mark.parametrize("nombre", DEFINICIONES_COPIADAS)
def test_definicion_igual_que_en_la_api(
    esquemas_de_eventos: dict[str, dict[str, Any]], openapi: dict[str, Any], nombre: str
) -> None:
    en_eventos = esquemas_de_eventos[COMUN]["$defs"][nombre]
    en_api = openapi["components"]["schemas"][nombre]

    assert _sin_textos(en_eventos) == _sin_textos(en_api)


# --- Eventos válidos ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "transaccion",
    [
        pytest.param(gasto(), id="gasto-desde-plantilla"),
        pytest.param(ingreso(), id="ingreso-manual"),
        pytest.param(
            gasto(id="REC-abc123-2026-12", origen="RECURRENTE", origenId="abc123", etiquetas=[]),
            id="gasto-recurrente-con-id-determinista",
        ),
        pytest.param(gasto(etiquetas=[f"e{n}" for n in range(10)]), id="diez-etiquetas"),
        pytest.param(gasto(importeCentimos=100000000, version=7), id="importe-maximo"),
    ],
)
def test_registrada_valida(errores_de_evento: Errores, transaccion: dict[str, Any]) -> None:
    assert errores_de_evento("TransaccionRegistrada.v1", registrada(transaccion)) == []


def test_modificada_valida(errores_de_evento: Errores) -> None:
    detail = envoltura(antes=gasto(), despues=gasto(importeCentimos=1500, version=2))

    assert (
        errores_de_evento("TransaccionModificada.v1", evento("TransaccionModificada.v1", detail))
        == []
    )


def test_eliminada_valida(errores_de_evento: Errores) -> None:
    detail = envoltura(transaccion=ingreso(version=3))

    assert (
        errores_de_evento("TransaccionEliminada.v1", evento("TransaccionEliminada.v1", detail))
        == []
    )


def test_un_evento_valido_no_vale_con_otro_nombre(errores_de_evento: Errores) -> None:
    """Cada esquema fija su `detail-type`: un evento no pasa por otro con la misma forma."""
    assert errores_de_evento("TransaccionEliminada.v1", registrada(gasto())) != []


# --- Eventos no válidos ------------------------------------------------------------------


@pytest.mark.parametrize(
    "transaccion",
    [
        pytest.param(sin(gasto(), "naturalezaGasto"), id="gasto-sin-naturaleza"),
        pytest.param(ingreso(naturalezaGasto="FIJO"), id="ingreso-con-naturaleza"),
        pytest.param(gasto(categoria="NOMINA"), id="gasto-con-categoria-de-ingreso"),
        pytest.param(ingreso(categoria="VIVIENDA"), id="ingreso-con-categoria-de-gasto"),
        pytest.param(ingreso(origenId=ID_PLANTILLA), id="manual-con-origen-id"),
        pytest.param(sin(gasto(), "origenId"), id="plantilla-sin-origen-id"),
        pytest.param(gasto(nota="Cena con Ana"), id="con-nota-privacidad"),
        pytest.param(gasto(creadoEn="2026-12-03T10:00:00Z"), id="con-campo-tecnico"),
        pytest.param(gasto(importeCentimos=0), id="importe-cero"),
        pytest.param(gasto(importeCentimos=12.5), id="importe-con-decimales"),
        pytest.param(gasto(importeCentimos=100000001), id="importe-de-mas"),
        pytest.param(gasto(moneda="USD"), id="otra-moneda"),
        pytest.param(gasto(etiquetas=["Viaje Lisboa"]), id="etiqueta-sin-normalizar"),
        pytest.param(gasto(etiquetas=["a", "a"]), id="etiquetas-repetidas"),
        pytest.param(gasto(etiquetas=[f"e{n}" for n in range(11)]), id="once-etiquetas"),
        pytest.param(gasto(id="abc#def"), id="id-con-almohadilla"),
        pytest.param(gasto(fecha="2026-02-30"), id="fecha-imposible"),
        pytest.param(gasto(version=0), id="version-cero"),
        pytest.param(gasto(metodoPago="CHEQUE"), id="metodo-desconocido"),
        pytest.param(gasto(origen="OTRO"), id="origen-desconocido"),
        pytest.param(sin(gasto(), "etiquetas"), id="sin-etiquetas"),
    ],
)
def test_transaccion_no_valida(errores_de_evento: Errores, transaccion: dict[str, Any]) -> None:
    assert errores_de_evento("TransaccionRegistrada.v1", registrada(transaccion)) != []


@pytest.mark.parametrize(
    "cambios",
    [
        pytest.param({"version": 2}, id="otra-version"),
        pytest.param({"ocurridoEn": "2026-12-03T10:00:00+01:00"}, id="instante-sin-z"),
        pytest.param({"idEvento": ""}, id="id-evento-vacio"),
        pytest.param({"correlationId": "con espacio"}, id="correlation-id-con-espacio"),
        pytest.param({"usuarioId": "x" * 129}, id="usuario-demasiado-largo"),
        pytest.param({"importe": 1}, id="campo-de-mas-en-el-detail"),
    ],
)
def test_envoltura_no_valida(errores_de_evento: Errores, cambios: dict[str, Any]) -> None:
    assert errores_de_evento("TransaccionRegistrada.v1", registrada(gasto(), **cambios)) != []


@pytest.mark.parametrize(
    "campo", ["version", "idEvento", "ocurridoEn", "correlationId", "usuarioId", "transaccion"]
)
def test_falta_un_campo_del_detail(errores_de_evento: Errores, campo: str) -> None:
    evento_ = registrada(gasto())
    evento_["detail"] = sin(evento_["detail"], campo)

    assert errores_de_evento("TransaccionRegistrada.v1", evento_) != []


@pytest.mark.parametrize(
    "cambios",
    [
        pytest.param({"source": "finanzas.plantillas"}, id="otro-source"),
        pytest.param({"detail-type": "TransaccionEliminada"}, id="otro-detail-type"),
    ],
)
def test_origen_del_evento_no_valido(errores_de_evento: Errores, cambios: dict[str, Any]) -> None:
    evento_ = registrada(gasto()) | cambios

    assert errores_de_evento("TransaccionRegistrada.v1", evento_) != []


@pytest.mark.parametrize("falta", ["antes", "despues"])
def test_modificada_sin_antes_o_despues(errores_de_evento: Errores, falta: str) -> None:
    detail = sin(envoltura(antes=gasto(), despues=gasto(version=2)), falta)

    assert (
        errores_de_evento("TransaccionModificada.v1", evento("TransaccionModificada.v1", detail))
        != []
    )


def test_modificada_con_un_lado_no_valido(errores_de_evento: Errores) -> None:
    detail = envoltura(antes=gasto(), despues=gasto(nota="no debe viajar"))

    assert (
        errores_de_evento("TransaccionModificada.v1", evento("TransaccionModificada.v1", detail))
        != []
    )


# --- ResumenMensualRecalculado (ADR 0017) ------------------------------------------------


def resumen(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "mes": "2026-12",
        "version": 3,
        "ingresos": 200000,
        "gastos": 85000,
        "fijos": 83000,
        "variables": 2000,
        "porCategoria": {"NOMINA": 200000, "VIVIENDA": 80000, "OTROS_GASTOS": 5000},
        "porMetodoPago": {"TRANSFERENCIA": 80000, "TARJETA": 5000},
        "tasaAhorroPuntosBasicos": 5750,
        "numTransacciones": 4,
    }
    return base | cambios


def recalculado(datos: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    return evento(RESUMEN, envoltura(resumen=datos), source="finanzas.informes") | cambios


def test_resumen_fija_su_source_y_su_detail_type(
    esquemas_de_eventos: dict[str, dict[str, Any]],
) -> None:
    propiedades = esquemas_de_eventos[RESUMEN]["properties"]

    assert propiedades["source"] == {"const": "finanzas.informes"}
    assert propiedades["detail-type"] == {"const": "ResumenMensualRecalculado"}
    assert propiedades["detail"]["properties"]["version"] == {"const": 1}
    assert propiedades["detail"]["unevaluatedProperties"] is False


@pytest.mark.parametrize(
    "datos",
    [
        pytest.param(resumen(), id="completo"),
        pytest.param(
            resumen(
                ingresos=0,
                gastos=0,
                fijos=0,
                variables=0,
                porCategoria={},
                porMetodoPago={},
                tasaAhorroPuntosBasicos=None,
                numTransacciones=0,
            ),
            id="mes-en-ceros",
        ),
        pytest.param(resumen(tasaAhorroPuntosBasicos=-999999990000), id="tasa-muy-negativa"),
        pytest.param(resumen(ingresos=500000000), id="suma-por-encima-de-un-importe"),
        pytest.param(resumen(porCategoria={"MASCOTAS": 1}), id="categoria-nueva"),
    ],
)
def test_resumen_valido(errores_de_evento: Errores, datos: dict[str, Any]) -> None:
    assert errores_de_evento(RESUMEN, recalculado(datos)) == []


@pytest.mark.parametrize(
    "datos",
    [
        pytest.param(resumen(mes="2026-13"), id="mes-imposible"),
        pytest.param(resumen(version=0), id="version-cero"),
        pytest.param(resumen(ingresos=-1), id="suma-negativa"),
        pytest.param(resumen(gastos=12.5), id="suma-con-decimales"),
        pytest.param(resumen(tasaAhorroPuntosBasicos=0.5), id="tasa-con-decimales"),
        pytest.param(resumen(porCategoria={"ocio": 5}), id="categoria-en-minusculas"),
        pytest.param(resumen(porMetodoPago={"TARJETA": 0}), id="desglose-a-cero"),
        pytest.param(resumen(nota="no"), id="campo-de-mas"),
        pytest.param(
            {k: v for k, v in resumen().items() if k != "tasaAhorroPuntosBasicos"},
            id="sin-tasa",
        ),
    ],
)
def test_resumen_no_valido(errores_de_evento: Errores, datos: dict[str, Any]) -> None:
    assert errores_de_evento(RESUMEN, recalculado(datos)) != []


def test_resumen_con_otro_source_no_valido(errores_de_evento: Errores) -> None:
    assert errores_de_evento(RESUMEN, recalculado(resumen(), source="finanzas.transacciones")) != []


def test_los_codigos_de_los_desgloses_son_los_de_la_api(
    esquemas_de_eventos: dict[str, dict[str, Any]], openapi: dict[str, Any]
) -> None:
    en_eventos = esquemas_de_eventos[COMUN]["$defs"]["Codigo"]["pattern"]
    en_api = openapi["components"]["schemas"]["Desglose"]["propertyNames"]["pattern"]

    assert en_eventos == en_api
