"""Los adaptadores DynamoDB de portabilidad con moto (mejora 05, plan 4 y 12.2; ADR 0036).

Pasan por el adaptador real los mismos contratos de comportamiento que los puertos falsos de
`tests/unit/portabilidad/falsos.py`: cupo atómico con el alta (`PORTCUPO#`), id repetido, el
"primero gana" de los resultados, transiciones condicionales al estado y el outbox `PORTSOLTX#`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from contextos.portabilidad.aplicacion.repositorio_solicitudes import ResultadoDeRegistro
from contextos.portabilidad.dominio.descartes import Descartes
from contextos.portabilidad.dominio.errores import (
    CupoAgotado,
    ExportacionYaExiste,
    ImportacionYaExiste,
)
from contextos.portabilidad.dominio.exportacion import Estado as EstadoExportacion
from contextos.portabilidad.dominio.exportacion import Exportacion
from contextos.portabilidad.dominio.importacion_completa import Estado as EstadoImportacion
from contextos.portabilidad.dominio.importacion_completa import ImportacionCompleta
from contextos.portabilidad.dominio.recuento import Recuento
from contextos.portabilidad.dominio.resultados import ResultadoDeParte, ResultadoDeTransacciones
from contextos.portabilidad.dominio.resumen import Resumen
from contextos.portabilidad.infraestructura.esquemas import ItemDePortabilidadCorrupto
from contextos.portabilidad.infraestructura.repositorio_exportaciones_dynamodb import (
    RepositorioDeExportacionesDynamoDB,
)
from contextos.portabilidad.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from contextos.portabilidad.infraestructura.repositorio_solicitudes_dynamodb import (
    RepositorioDeSolicitudesDynamoDB,
)

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
IDS = [
    ID,
    "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d",
    "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f",
    "6e7f8091-2b3c-4d4e-8f50-6b7c8d9e0f1a",
]
AHORA = datetime(2026, 12, 20, 10, 0, 0, tzinfo=UTC)
HOY = date(2026, 12, 20)
LIMITE = 3
RESUMEN = Resumen(
    format_version=1,
    exportado_en=datetime(2026, 12, 20, 9, 0, 0, tzinfo=UTC),
    recuento=Recuento(3, 1, 0, 2),
    primera_fecha=date(2026, 10, 1),
    ultima_fecha=date(2026, 12, 19),
    descartes={
        "transacciones": Descartes(2, ("datos-no-validos", "repetido")),
        "plantillas": Descartes(),
        "presupuestos": Descartes(),
        "recurrentes": Descartes(1, ("mes-posterior",)),
    },
)
SIN_DESCARTES = {
    c: Descartes() for c in ("transacciones", "plantillas", "presupuestos", "recurrentes")
}
SOL = {
    "id": "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f",
    "fecha": "2026-11-28",
    "tipo": "GASTO",
    "importeCentimos": 1250,
    "moneda": "EUR",
    "categoria": "OTROS_GASTOS",
    "metodoPago": "TARJETA",
    "naturalezaGasto": "VARIABLE",
    "etiquetas": ["viaje"],
    "origen": "MANUAL",
    "nota": "Cena",
}


def item_de(tabla: Table, usuario: str, sk: str) -> dict[str, Any] | None:
    respuesta: Any = tabla.get_item(Key={"PK": f"USER#{usuario}", "SK": sk})
    item: dict[str, Any] | None = respuesta.get("Item")
    return item


def contar_items(tabla: Table, prefijo: str) -> int:
    pagina: Any = tabla.scan()
    return sum(1 for i in pagina["Items"] if str(i["SK"]).startswith(prefijo))


@pytest.fixture
def exportaciones(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> Any:
    return RepositorioDeExportacionesDynamoDB(cliente_dynamodb, tabla_datos.name)


@pytest.fixture
def importaciones(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> Any:
    return RepositorioDeImportacionesDynamoDB(cliente_dynamodb, tabla_datos.name)


@pytest.fixture
def solicitudes(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> Any:
    return RepositorioDeSolicitudesDynamoDB(cliente_dynamodb, tabla_datos.name)


# --- Exportaciones ----------------------------------------------------------------------------


def test_crear_una_exportacion_guarda_el_item_y_cuenta_en_el_cupo(
    exportaciones: Any, tabla_datos: Table
) -> None:
    exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(ID, AHORA), HOY, LIMITE)

    item = item_de(tabla_datos, USUARIO, f"EXPORT#{ID}")
    assert item is not None
    assert item["tipoEntidad"] == "Exportacion" and item["estado"] == "PREPARANDO"
    assert item["id"] == ID and item["formatVersion"] == 1 and item["schemaVersion"] == 1
    assert sorted(item["partesEsperadas"]) == [
        "plantillas",
        "presupuestos",
        "recurrentes",
        "transacciones",
    ]
    assert item["creadoEn"] == "2026-12-20T10:00:00Z"
    assert int(item["expiraEn"]) == int((AHORA + timedelta(days=2)).timestamp())
    cupo = item_de(tabla_datos, USUARIO, "PORTCUPO#2026-12-20")
    assert cupo is not None and cupo["exportaciones"] == 1
    assert "tipoEntidad" not in cupo  # ADR 0035: el cupo no es una entidad del outbox
    assert int(cupo["expiraEn"]) > int(AHORA.timestamp())


def test_obtener_devuelve_lo_guardado_y_none_si_no_existe_o_es_de_otra_persona(
    exportaciones: Any,
) -> None:
    exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(ID, AHORA), HOY, LIMITE)

    leida = exportaciones.obtener(USUARIO, ID)

    assert leida == Exportacion.nueva(ID, AHORA)
    assert exportaciones.obtener(OTRO, ID) is None
    assert exportaciones.obtener(USUARIO, IDS[1]) is None


def test_un_id_repetido_es_un_conflicto_y_no_gasta_cupo(
    exportaciones: Any, tabla_datos: Table
) -> None:
    exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(ID, AHORA), HOY, LIMITE)

    with pytest.raises(ExportacionYaExiste):
        exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(ID, AHORA), HOY, LIMITE)

    cupo = item_de(tabla_datos, USUARIO, "PORTCUPO#2026-12-20")
    assert cupo is not None and cupo["exportaciones"] == 1


def test_la_cuarta_exportacion_del_dia_agota_el_cupo_y_no_se_crea(
    exportaciones: Any, tabla_datos: Table
) -> None:
    for id_ in IDS[:3]:
        exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(id_, AHORA), HOY, LIMITE)

    with pytest.raises(CupoAgotado):
        exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(IDS[3], AHORA), HOY, LIMITE)

    assert item_de(tabla_datos, USUARIO, f"EXPORT#{IDS[3]}") is None
    assert contar_items(tabla_datos, "EXPORT#") == 3


def test_el_cupo_es_del_dia_de_cada_persona_y_el_de_importaciones_es_aparte(
    exportaciones: Any, importaciones: Any
) -> None:
    for id_ in IDS[:3]:
        exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(id_, AHORA), HOY, LIMITE)

    # otro día, otra persona y el contador de importaciones del mismo día: todo libre
    exportaciones.crear_con_cupo(
        USUARIO, Exportacion.nueva(IDS[3], AHORA), HOY + timedelta(days=1), LIMITE
    )
    exportaciones.crear_con_cupo(OTRO, Exportacion.nueva(IDS[0], AHORA), HOY, LIMITE)
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(IDS[0], AHORA), HOY, LIMITE)


def test_el_limite_del_cupo_es_el_que_se_le_pasa(exportaciones: Any) -> None:
    exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(IDS[0], AHORA), HOY, 1)

    with pytest.raises(CupoAgotado):
        exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(IDS[1], AHORA), HOY, 1)


def test_marcar_lista_guarda_recuento_y_tamano_y_solo_vale_una_vez(exportaciones: Any) -> None:
    exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(ID, AHORA), HOY, LIMITE)
    lista_en = AHORA + timedelta(seconds=9)

    primera = exportaciones.marcar_lista(USUARIO, ID, lista_en, Recuento(6, 2, 2, 2), 1234)
    segunda = exportaciones.marcar_lista(USUARIO, ID, lista_en, Recuento(0, 0, 0, 0), 1)

    assert (primera, segunda) == (True, False)
    leida = exportaciones.obtener(USUARIO, ID)
    assert leida.estado is EstadoExportacion.LISTA
    assert leida.lista_en == lista_en
    assert leida.recuento == Recuento(6, 2, 2, 2) and leida.tamano_bytes == 1234


def test_marcar_fallida_guarda_el_motivo_y_no_pisa_una_lista(exportaciones: Any) -> None:
    exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(ID, AHORA), HOY, LIMITE)
    exportaciones.crear_con_cupo(USUARIO, Exportacion.nueva(IDS[1], AHORA), HOY, LIMITE)
    exportaciones.marcar_lista(USUARIO, IDS[1], AHORA, Recuento(0, 0, 0, 0), 10)

    assert exportaciones.marcar_fallida(USUARIO, ID, "parte-no-valida-plantillas") is True
    assert exportaciones.marcar_fallida(USUARIO, IDS[1], "parte-no-valida-recurrentes") is False

    fallida = exportaciones.obtener(USUARIO, ID)
    assert fallida.estado is EstadoExportacion.FALLIDA
    assert fallida.motivo_fallo == "parte-no-valida-plantillas"
    assert exportaciones.obtener(USUARIO, IDS[1]).estado is EstadoExportacion.LISTA


def test_marcar_lista_o_fallida_en_una_que_no_existe_no_crea_nada(
    exportaciones: Any, tabla_datos: Table
) -> None:
    assert exportaciones.marcar_lista(USUARIO, ID, AHORA, Recuento(0, 0, 0, 0), 1) is False
    assert exportaciones.marcar_fallida(USUARIO, ID, "x") is False

    assert contar_items(tabla_datos, "EXPORT#") == 0


def test_el_correlation_id_de_la_peticion_queda_en_el_item(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    repo = RepositorioDeExportacionesDynamoDB(
        cliente_dynamodb, tabla_datos.name, correlacion=lambda: "corr-9"
    )

    repo.crear_con_cupo(USUARIO, Exportacion.nueva(ID, AHORA), HOY, LIMITE)

    item = item_de(tabla_datos, USUARIO, f"EXPORT#{ID}")
    assert item is not None and item["correlationId"] == "corr-9"


def test_un_item_corrupto_lanza_un_error_sin_valores(
    exportaciones: Any, tabla_datos: Table
) -> None:
    tabla_datos.put_item(
        Item={
            "PK": f"USER#{USUARIO}",
            "SK": f"EXPORT#{ID}",
            "tipoEntidad": "Exportacion",
            "schemaVersion": 1,
            "id": ID,
            "estado": "SECRETO-731",
            "partesEsperadas": [],
            "creadoEn": "2026-12-20T10:00:00Z",
        }
    )

    with pytest.raises(ItemDePortabilidadCorrupto) as error:
        exportaciones.obtener(USUARIO, ID)

    assert "SECRETO" not in str(error.value) and USUARIO not in str(error.value)


# --- Importaciones ----------------------------------------------------------------------------


def borrador(importaciones: Any, id_: str = ID, ahora: datetime = AHORA) -> None:
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(id_, ahora), HOY, LIMITE)
    assert importaciones.empezar_validacion(USUARIO, id_, "etag-1", ahora)
    assert importaciones.dejar_borrador(USUARIO, id_, RESUMEN, ahora)


def test_crear_una_importacion_guarda_el_item_con_sus_resultados_vacios(
    importaciones: Any, tabla_datos: Table
) -> None:
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)

    item = item_de(tabla_datos, USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None
    assert item["tipoEntidad"] == "ImportacionCompleta" and item["estado"] == "ESPERANDO_ARCHIVO"
    assert item["resultados"] == {}
    assert int(item["expiraEn"]) == int((AHORA + timedelta(days=7)).timestamp())
    cupo = item_de(tabla_datos, USUARIO, "PORTCUPO#2026-12-20")
    assert cupo is not None and cupo["importaciones"] == 1
    assert importaciones.obtener(USUARIO, ID) == ImportacionCompleta.nueva(ID, AHORA)


def test_importacion_con_id_repetido_y_con_cupo_agotado(
    importaciones: Any, tabla_datos: Table
) -> None:
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)
    with pytest.raises(ImportacionYaExiste):
        importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)
    for id_ in IDS[1:3]:
        importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(id_, AHORA), HOY, LIMITE)

    with pytest.raises(CupoAgotado):
        importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(IDS[3], AHORA), HOY, LIMITE)

    assert item_de(tabla_datos, USUARIO, f"IMPORTCOMPLETA#{IDS[3]}") is None
    assert importaciones.obtener(OTRO, ID) is None


def test_empezar_la_validacion_reserva_esa_version_de_la_subida(importaciones: Any) -> None:
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)

    primera = importaciones.empezar_validacion(USUARIO, ID, "etag-1", AHORA)
    misma_notificacion = importaciones.empezar_validacion(USUARIO, ID, "etag-1", AHORA)
    otra_subida = importaciones.empezar_validacion(USUARIO, ID, "etag-2", AHORA)

    assert (primera, misma_notificacion, otra_subida) == (True, True, False)
    assert importaciones.obtener(USUARIO, ID).estado is EstadoImportacion.VALIDANDO


def test_empezar_la_validacion_de_una_que_no_existe_o_ya_terminada_no_hace_nada(
    importaciones: Any, tabla_datos: Table
) -> None:
    assert importaciones.empezar_validacion(USUARIO, ID, "etag-1", AHORA) is False
    assert contar_items(tabla_datos, "IMPORTCOMPLETA#") == 0
    borrador(importaciones, IDS[1])

    assert importaciones.empezar_validacion(USUARIO, IDS[1], "etag-1", AHORA) is False


def test_dejar_borrador_guarda_el_resumen_y_solo_sale_de_validando(importaciones: Any) -> None:
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)
    assert importaciones.dejar_borrador(USUARIO, ID, RESUMEN, AHORA) is False  # aún no valida
    importaciones.empezar_validacion(USUARIO, ID, "etag-1", AHORA)

    assert importaciones.dejar_borrador(USUARIO, ID, RESUMEN, AHORA) is True
    assert importaciones.dejar_borrador(USUARIO, ID, RESUMEN, AHORA) is False

    leida = importaciones.obtener(USUARIO, ID)
    assert leida.estado is EstadoImportacion.BORRADOR
    assert leida.resumen == RESUMEN and leida.validada_en == AHORA


def test_un_resumen_sin_fechas_se_guarda_y_se_lee(importaciones: Any) -> None:
    vacio = Resumen(1, AHORA, Recuento(0, 0, 0, 0), None, None, SIN_DESCARTES)
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)
    importaciones.empezar_validacion(USUARIO, ID, "etag-1", AHORA)

    importaciones.dejar_borrador(USUARIO, ID, vacio, AHORA)

    assert importaciones.obtener(USUARIO, ID).resumen == vacio


def test_rechazar_guarda_el_motivo_y_solo_sale_de_validando(importaciones: Any) -> None:
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)
    assert importaciones.rechazar(USUARIO, ID, "estructura-no-valida") is False
    importaciones.empezar_validacion(USUARIO, ID, "etag-1", AHORA)

    assert importaciones.rechazar(USUARIO, ID, "estructura-no-valida") is True

    leida = importaciones.obtener(USUARIO, ID)
    assert leida.estado is EstadoImportacion.RECHAZADA
    assert leida.motivo_rechazo == "estructura-no-valida"
    assert importaciones.dejar_borrador(USUARIO, ID, RESUMEN, AHORA) is False


def test_confirmar_un_borrador_en_plazo(importaciones: Any, tabla_datos: Table) -> None:
    borrador(importaciones)
    ahora = AHORA + timedelta(hours=11, minutes=59)

    assert importaciones.confirmar(USUARIO, ID, ahora) is True

    leida = importaciones.obtener(USUARIO, ID)
    assert leida.estado is EstadoImportacion.CONFIRMADA and leida.confirmada_en == ahora
    assert leida.resultados == {}
    item = item_de(tabla_datos, USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["resultados"] == {}


def test_confirmar_pasadas_las_12_horas_o_dos_veces_no_vale(importaciones: Any) -> None:
    borrador(importaciones, IDS[0])
    borrador(importaciones, IDS[1])
    assert importaciones.confirmar(USUARIO, IDS[0], AHORA + timedelta(hours=12, seconds=1)) is False
    assert importaciones.confirmar(USUARIO, IDS[1], AHORA + timedelta(hours=1)) is True

    assert importaciones.confirmar(USUARIO, IDS[1], AHORA + timedelta(hours=2)) is False
    assert importaciones.obtener(USUARIO, IDS[0]).estado is EstadoImportacion.BORRADOR


def test_confirmar_una_que_no_existe_no_crea_nada(importaciones: Any, tabla_datos: Table) -> None:
    assert importaciones.confirmar(USUARIO, ID, AHORA) is False

    assert contar_items(tabla_datos, "IMPORTCOMPLETA#") == 0


def test_confirmar_deja_el_correlation_id_para_el_evento(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    repo = RepositorioDeImportacionesDynamoDB(
        cliente_dynamodb, tabla_datos.name, correlacion=lambda: "corr-confirmar"
    )
    borrador(repo)

    repo.confirmar(USUARIO, ID, AHORA)

    item = item_de(tabla_datos, USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["correlationId"] == "corr-confirmar"


def test_el_primer_resultado_de_cada_parte_gana(importaciones: Any) -> None:
    borrador(importaciones)
    importaciones.confirmar(USUARIO, ID, AHORA)
    primero = ResultadoDeParte(2, 1, 1, ("datos-no-validos",))

    assert importaciones.guardar_resultado(USUARIO, ID, "plantillas", primero) is True
    repetido = ResultadoDeParte(nuevas=9, ya_existian=9, no_importadas=9)
    assert importaciones.guardar_resultado(USUARIO, ID, "plantillas", repetido) is False

    assert importaciones.obtener(USUARIO, ID).resultados == {"plantillas": primero}


def test_los_resultados_de_cada_parte_se_guardan_sin_pisarse(importaciones: Any) -> None:
    borrador(importaciones)
    importaciones.confirmar(USUARIO, ID, AHORA)
    pedidas = ResultadoDeTransacciones(pedidas=5, ya_pedidas=1)
    plantillas = ResultadoDeParte(nuevas=2, ya_existian=0, no_importadas=0)

    importaciones.guardar_resultado(USUARIO, ID, "transacciones", pedidas)
    importaciones.guardar_resultado(USUARIO, ID, "plantillas", plantillas)

    leida = importaciones.obtener(USUARIO, ID)
    assert leida.resultados == {"transacciones": pedidas, "plantillas": plantillas}
    assert leida.completa is False


def test_guardar_un_resultado_de_una_importacion_que_no_existe_no_crea_nada(
    importaciones: Any, tabla_datos: Table
) -> None:
    resultado = ResultadoDeParte(nuevas=1, ya_existian=0, no_importadas=0)

    assert importaciones.guardar_resultado(USUARIO, ID, "plantillas", resultado) is False

    assert contar_items(tabla_datos, "IMPORTCOMPLETA#") == 0


def test_completar_solo_sale_de_confirmada(importaciones: Any) -> None:
    borrador(importaciones)
    assert importaciones.completar(USUARIO, ID) is False  # sigue en BORRADOR
    importaciones.confirmar(USUARIO, ID, AHORA)

    assert importaciones.completar(USUARIO, ID) is True
    assert importaciones.completar(USUARIO, ID) is False

    assert importaciones.obtener(USUARIO, ID).estado is EstadoImportacion.COMPLETADA


def test_un_resultado_con_un_motivo_se_lee_igual_que_se_guardo(importaciones: Any) -> None:
    borrador(importaciones)
    importaciones.confirmar(USUARIO, ID, AHORA)
    con_motivo = ResultadoDeParte(3, 0, 2, ("limite-alcanzado", "datos-no-validos"))

    importaciones.guardar_resultado(USUARIO, ID, "recurrentes", con_motivo)

    assert importaciones.obtener(USUARIO, ID).resultados["recurrentes"] == con_motivo


# --- Solicitudes (outbox PORTSOLTX#) ----------------------------------------------------------


def test_registrar_una_solicitud_nueva_guarda_el_item_del_outbox(
    solicitudes: Any, tabla_datos: Table
) -> None:
    resultado = solicitudes.registrar(USUARIO, dict(SOL), ID, AHORA)

    assert resultado is ResultadoDeRegistro.NUEVA
    item = item_de(tabla_datos, USUARIO, f"PORTSOLTX#{SOL['id']}")
    assert item is not None
    assert item["tipoEntidad"] == "SolicitudTransaccionPortabilidad"
    assert item["idImportacion"] == ID and item["correlationId"] == ID
    assert item["solicitud"]["importeCentimos"] == 1250 and item["solicitud"]["nota"] == "Cena"
    assert int(item["expiraEn"]) == int((AHORA + timedelta(days=30)).timestamp())


def test_la_misma_solicitud_de_la_misma_importacion_es_un_reintento(
    solicitudes: Any, tabla_datos: Table
) -> None:
    solicitudes.registrar(USUARIO, dict(SOL), ID, AHORA)

    resultado = solicitudes.registrar(USUARIO, dict(SOL), ID, AHORA + timedelta(minutes=1))

    assert resultado is ResultadoDeRegistro.YA_DE_ESTA_IMPORTACION
    assert contar_items(tabla_datos, "PORTSOLTX#") == 1


def test_la_pedida_por_otra_importacion_no_se_pisa(solicitudes: Any, tabla_datos: Table) -> None:
    solicitudes.registrar(USUARIO, dict(SOL), ID, AHORA)

    resultado = solicitudes.registrar(USUARIO, SOL | {"importeCentimos": 1}, IDS[1], AHORA)

    assert resultado is ResultadoDeRegistro.YA_PEDIDA_ANTES
    item = item_de(tabla_datos, USUARIO, f"PORTSOLTX#{SOL['id']}")
    assert item is not None
    assert item["idImportacion"] == ID and item["solicitud"]["importeCentimos"] == 1250


def test_la_misma_solicitud_de_otra_persona_es_nueva(solicitudes: Any) -> None:
    solicitudes.registrar(USUARIO, dict(SOL), ID, AHORA)

    assert solicitudes.registrar(OTRO, dict(SOL), ID, AHORA) is ResultadoDeRegistro.NUEVA


def _importacion_v1(resumen: dict[str, Any] | None) -> dict[str, Any]:
    item: dict[str, Any] = {
        "PK": f"USER#{USUARIO}",
        "SK": f"IMPORTCOMPLETA#{ID}",
        "tipoEntidad": "ImportacionCompleta",
        "schemaVersion": 1,
        "id": ID,
        "estado": "BORRADOR" if resumen else "ESPERANDO_ARCHIVO",
        "creadoEn": "2026-12-20T10:00:00Z",
        "resultados": {},
    }
    if resumen is not None:
        item["resumen"] = resumen
        item["validadaEn"] = "2026-12-20T10:01:00Z"
    return item


def test_una_importacion_v1_con_resumen_se_lee_sin_descartes(
    importaciones: Any, tabla_datos: Table
) -> None:
    resumen = {
        "formatVersion": 1,
        "exportadoEn": "2026-12-20T09:00:00Z",
        "recuento": {"transacciones": 3, "plantillas": 0, "presupuestos": 0, "recurrentes": 0},
        "primeraFecha": "2026-10-01",
        "ultimaFecha": "2026-12-19",
    }
    tabla_datos.put_item(Item=_importacion_v1(resumen))

    leida = importaciones.obtener(USUARIO, ID)

    assert leida.resumen.recuento == Recuento(3, 0, 0, 0)
    assert dict(leida.resumen.descartes) == SIN_DESCARTES


def test_una_importacion_v1_sin_resumen_se_lee(importaciones: Any, tabla_datos: Table) -> None:
    tabla_datos.put_item(Item=_importacion_v1(None))

    assert importaciones.obtener(USUARIO, ID).resumen is None


def test_el_item_se_escribe_en_v2_con_los_descartes(importaciones: Any, tabla_datos: Table) -> None:
    importaciones.crear_con_cupo(USUARIO, ImportacionCompleta.nueva(ID, AHORA), HOY, LIMITE)
    importaciones.empezar_validacion(USUARIO, ID, "etag-1", AHORA)
    importaciones.dejar_borrador(USUARIO, ID, RESUMEN, AHORA)

    item = item_de(tabla_datos, USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["schemaVersion"] == 2
    assert item["resumen"]["descartes"]["transacciones"] == {
        "noValidos": 2,
        "motivos": ["datos-no-validos", "repetido"],
    }
