"""La cadena completa de portabilidad con moto (mejora 05, plan 12.2; ADR 0036).

Exportar: pedir (API) -> `ExportacionSolicitada` -> las cuatro Lambdas de contexto escriben su parte
-> notificación de S3 -> montaje del ZIP -> LISTA y descarga.
Importar: URL de subida (API) -> subida -> validación -> BORRADOR -> confirmar (API) ->
`ImportacionConfirmada` -> partes y resultados -> transacciones pedidas (`PORTSOLTX#` ->
`TransaccionSolicitada` -> cola de solicitudes) -> COMPLETADA.

Lo que AWS hace entre piezas (el stream y el publicador, las notificaciones de S3, la cola) lo hace
el test a mano con el traductor real y los mismos mensajes. Todo con datos ficticios.
"""

from __future__ import annotations

import io
import itertools
import json
import zipfile
from typing import Any

import pytest

from compartido.eventos import TipoDeCambio
from tests.integracion.eventos_http import USUARIO
from tests.integracion.portabilidad.ayudas import (
    OTRO_USUARIO,
    PARTES,
    Entorno,
    clave_de_parte,
    clave_de_resultado,
    clave_de_subida,
    clave_del_zip,
    zip_con,
)
from tests.unit.portabilidad.bateria import archivo_completo

CON_IMPORTACION = ("plantillas", "presupuestos", "recurrentes")
_numeros = itertools.count(1)


def siguiente() -> int:
    return next(_numeros)


def id_n(n: int) -> str:
    return f"{n:08x}-0000-4000-8000-000000000000"


def clave() -> str:
    return f"{siguiente():08x}-2222-4333-8444-555555555555"


# --- Los pasos de la cadena -------------------------------------------------------------------


def sembrar_cuenta(e: Entorno, usuario: str) -> dict[str, Any]:
    """Lo que la persona ya tiene: seis transacciones de cada origen y un poco de todo lo demás."""
    datos = archivo_completo()
    e.sembrar_transacciones(usuario, datos["transacciones"])
    for plantilla in datos["plantillas"]:
        e.sembrar_plantilla(usuario, plantilla)
    for presupuesto in datos["presupuestos"]:
        e.sembrar_presupuesto(usuario, presupuesto)
    for recurrente in datos["recurrentes"]:
        e.sembrar_recurrente(usuario, recurrente)
    return datos


def exportar(e: Entorno, usuario: str, id_: str | None = None) -> bytes:
    """Pide la exportación, deja que cada contexto escriba su parte y descarga el ZIP."""
    id_ = id_ or id_n(5000 + siguiente())
    pedida = e.api(
        "POST",
        "/v1/portabilidad/exportaciones",
        usuario=usuario,
        cuerpo={"id": id_},
        cabeceras={"Idempotency-Key": clave()},
    )
    assert pedida.status == 202, pedida.cuerpo
    solicitada = e.publicar(TipoDeCambio.INSERT, e.item(usuario, f"EXPORT#{id_}"), None)
    assert solicitada is not None
    for contexto in PARTES:
        e.bus_de_contexto(contexto, solicitada)
        e.notificar(clave_de_parte(usuario, id_, contexto))
    lista = e.api("GET", f"/v1/portabilidad/exportaciones/{id_}", usuario=usuario)
    assert lista.cuerpo["estado"] == "LISTA", lista.cuerpo
    assert lista.cuerpo["urlDescarga"] is not None
    return e.objeto(clave_del_zip(usuario, id_))


def importar(e: Entorno, usuario: str, contenido: bytes, id_: str | None = None) -> Any:
    """Sube el archivo, lo valida, lo confirma y reparte el trabajo. Devuelve la importación y
    los eventos `TransaccionSolicitada` que habría publicado el stream (para entregarlos)."""
    id_ = id_ or id_n(7000 + siguiente())
    ruta = f"/v1/portabilidad/importaciones/{id_}"
    subida = e.api(
        "POST",
        "/v1/portabilidad/importaciones/url-subida",
        usuario=usuario,
        cuerpo={"id": id_},
        cabeceras={"Idempotency-Key": clave()},
    )
    assert subida.status == 201, subida.cuerpo
    assert subida.cuerpo["campos"]["key"] == clave_de_subida(usuario, id_)
    etag = e.subir(usuario, id_, contenido)
    e.notificar(clave_de_subida(usuario, id_), etag)
    borrador = e.api("GET", ruta, usuario=usuario).cuerpo
    assert borrador["estado"] == "BORRADOR", borrador
    antes = e.item(usuario, f"IMPORTCOMPLETA#{id_}")
    confirmada = e.api(
        "POST", f"{ruta}/confirmar", usuario=usuario, cabeceras={"Idempotency-Key": clave()}
    )
    assert confirmada.status == 202, confirmada.cuerpo
    despues = e.item(usuario, f"IMPORTCOMPLETA#{id_}")
    evento = e.publicar(TipoDeCambio.MODIFY, despues, antes)
    assert evento is not None
    previas = {i["SK"] for i in e.items(usuario, "PORTSOLTX#")}
    e.bus_de_portabilidad(evento)
    for contexto in CON_IMPORTACION:
        e.bus_de_contexto(contexto, evento)
        e.notificar(clave_de_resultado(usuario, id_, contexto))
    nuevas = [i for i in e.items(usuario, "PORTSOLTX#") if i["SK"] not in previas]
    pedidas = [e.publicar(TipoDeCambio.INSERT, i, None) for i in nuevas]
    return e.api("GET", ruta, usuario=usuario).cuerpo, [p for p in pedidas if p is not None]


def entregar(e: Entorno, pedidas: list[dict[str, Any]]) -> None:
    """La cola de solicitudes de transacciones (lotes de hasta 10, como SQS)."""
    for inicio in range(0, len(pedidas), 10):
        assert e.solicitar(*pedidas[inicio : inicio + 10]) == {"batchItemFailures": []}


def importar_y_entregar(e: Entorno, usuario: str, contenido: bytes) -> Any:
    importacion, pedidas = importar(e, usuario, contenido)
    entregar(e, pedidas)
    return importacion


# --- Lo que se compara ------------------------------------------------------------------------


def contenido_del_zip(zip_bytes: bytes) -> tuple[list[str], dict[str, Any], bytes]:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        return zf.namelist(), json.loads(zf.read("datos.json")), zf.read("transacciones.csv")


def sin_instante(datos: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in datos.items() if k != "exportadoEn"}


def resumen_mensual(datos: dict[str, Any]) -> dict[str, int]:
    """Lo que enseñaría el resumen de cada mes: gastos e ingresos en céntimos."""
    totales: dict[str, int] = {}
    for t in datos["transacciones"]:
        etiqueta = f"{t['fecha'][:7]}:{t['tipo']}"
        totales[etiqueta] = totales.get(etiqueta, 0) + t["importeCentimos"]
    return totales


def por_id(elementos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(elementos, key=lambda e: str(e.get("id", e.get("categoria"))))


# --- Exportar ---------------------------------------------------------------------------------


def test_exportar_una_cuenta_deja_un_zip_con_todo_lo_de_la_persona(entorno: Entorno) -> None:
    datos = sembrar_cuenta(entorno, USUARIO)

    zip_bytes = exportar(entorno, USUARIO)

    nombres, exportado, csv = contenido_del_zip(zip_bytes)
    assert nombres == ["LEEME.txt", "datos.json", "transacciones.csv"]
    assert exportado["formatVersion"] == 1 and exportado["app"] == "finanzas-app"
    assert por_id(exportado["transacciones"]) == por_id(datos["transacciones"])
    assert {p["id"] for p in exportado["plantillas"]} == {p["id"] for p in datos["plantillas"]}
    assert {p["categoria"] for p in exportado["presupuestos"]} == {"OCIO", "ROPA"}
    assert {r["id"] for r in exportado["recurrentes"]} == {r["id"] for r in datos["recurrentes"]}
    assert csv.startswith(b"\xef\xbb\xbf") and csv.count(b"\n") == 7  # cabecera + 6


def test_la_exportacion_lista_informa_de_su_recuento_y_borra_las_partes(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    id_ = id_n(1)

    exportar(entorno, USUARIO, id_)

    cuerpo = entorno.api("GET", f"/v1/portabilidad/exportaciones/{id_}").cuerpo
    assert cuerpo["recuento"] == {
        "transacciones": 6,
        "plantillas": 2,
        "presupuestos": 2,
        "recurrentes": 2,
    }
    assert cuerpo["tamanoBytes"] == len(entorno.objeto(clave_del_zip(USUARIO, id_)))
    assert entorno.claves(f"{USUARIO}/exportaciones/{id_}/") == [clave_del_zip(USUARIO, id_)]


def test_exportar_una_cuenta_vacia_da_un_zip_valido_con_cuatro_listas_vacias(
    entorno: Entorno,
) -> None:
    _, exportado, _ = contenido_del_zip(exportar(entorno, USUARIO))

    assert [exportado[c] for c in PARTES] == [[], [], [], []]


def test_dos_exportaciones_seguidas_dan_los_mismos_datos(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)

    primera = contenido_del_zip(exportar(entorno, USUARIO))
    segunda = contenido_del_zip(exportar(entorno, USUARIO))

    assert sin_instante(primera[1]) == sin_instante(segunda[1]) and primera[2] == segunda[2]


# --- Importar: de una persona a otra ----------------------------------------------------------


def test_ida_y_vuelta_de_una_persona_a_otra_con_los_mismos_resumenes(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    _, datos_de_a, csv_de_a = contenido_del_zip(zip_de_a)

    importacion = importar_y_entregar(entorno, OTRO_USUARIO, zip_de_a)

    assert importacion["estado"] == "COMPLETADA"
    assert importacion["resumen"]["recuento"] == {
        "transacciones": 6,
        "plantillas": 2,
        "presupuestos": 2,
        "recurrentes": 2,
    }
    assert importacion["resultados"] == {
        "transacciones": {"pedidas": 6, "yaPedidas": 0, "noImportadas": 0, "motivos": []},
        "plantillas": {"nuevas": 2, "yaExistian": 0, "noImportadas": 0, "motivos": []},
        "presupuestos": {"nuevas": 2, "yaExistian": 0, "noImportadas": 0, "motivos": []},
        "recurrentes": {"nuevas": 2, "yaExistian": 0, "noImportadas": 0, "motivos": []},
    }
    _, datos_de_b, csv_de_b = contenido_del_zip(exportar(entorno, OTRO_USUARIO))
    assert sin_instante(datos_de_b) == sin_instante(datos_de_a)
    assert csv_de_b == csv_de_a
    assert resumen_mensual(datos_de_b) == resumen_mensual(datos_de_a)
    assert resumen_mensual(datos_de_a) == {"2026-12:GASTO": 5 * 1250, "2026-12:INGRESO": 180000}


def test_importar_en_otra_cuenta_no_toca_la_de_origen(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    antes = contenido_del_zip(zip_de_a)[1]

    importar_y_entregar(entorno, OTRO_USUARIO, zip_de_a)

    despues = contenido_del_zip(exportar(entorno, USUARIO))[1]
    assert sin_instante(despues) == sin_instante(antes)


def test_las_transacciones_importadas_conservan_id_origen_y_nota(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    importar_y_entregar(entorno, OTRO_USUARIO, zip_de_a)

    importadas = contenido_del_zip(exportar(entorno, OTRO_USUARIO))[1]["transacciones"]

    por_origen = {t["origen"]: t for t in importadas}
    assert set(por_origen) == {"MANUAL", "PLANTILLA", "RECURRENTE", "IMPORTACION", "TICKET"}
    assert por_origen["RECURRENTE"]["id"].startswith("REC-")
    assert por_origen["IMPORTACION"]["id"].startswith("IMP-")
    assert {t["nota"] for t in importadas if t["origen"] == "MANUAL"} == {"Cena con amigos"}


# --- Importar: repetir y reentregar -----------------------------------------------------------


def test_reimportar_el_mismo_archivo_no_duplica_nada(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    importar_y_entregar(entorno, OTRO_USUARIO, zip_de_a)
    primera = contenido_del_zip(exportar(entorno, OTRO_USUARIO))

    segunda_importacion, pedidas = importar(entorno, OTRO_USUARIO, zip_de_a)
    entregar(entorno, pedidas)

    assert pedidas == []  # ninguna solicitud nueva: las seis ya estaban pedidas
    assert segunda_importacion["estado"] == "COMPLETADA"
    assert segunda_importacion["resultados"] == {
        "transacciones": {"pedidas": 0, "yaPedidas": 6, "noImportadas": 0, "motivos": []},
        "plantillas": {"nuevas": 0, "yaExistian": 2, "noImportadas": 0, "motivos": []},
        "presupuestos": {"nuevas": 0, "yaExistian": 2, "noImportadas": 0, "motivos": []},
        "recurrentes": {"nuevas": 0, "yaExistian": 2, "noImportadas": 0, "motivos": []},
    }
    tercera = contenido_del_zip(exportar(entorno, OTRO_USUARIO))
    assert sin_instante(tercera[1]) == sin_instante(primera[1]) and tercera[2] == primera[2]


def test_entregar_otra_vez_los_mismos_eventos_de_transaccion_no_duplica(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    _, pedidas = importar(entorno, OTRO_USUARIO, zip_de_a)
    entregar(entorno, pedidas)
    antes = contenido_del_zip(exportar(entorno, OTRO_USUARIO))

    entregar(entorno, pedidas)  # EventBridge y SQS entregan al menos una vez

    despues = contenido_del_zip(exportar(entorno, OTRO_USUARIO))
    assert sin_instante(despues[1]) == sin_instante(antes[1])


def test_importar_el_archivo_en_la_misma_cuenta_no_duplica_nada(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    antes = contenido_del_zip(zip_de_a)[1]

    importacion = importar_y_entregar(entorno, USUARIO, zip_de_a)

    assert importacion["estado"] == "COMPLETADA"
    assert importacion["resultados"]["plantillas"]["yaExistian"] == 2
    assert importacion["resultados"]["presupuestos"]["yaExistian"] == 2
    assert importacion["resultados"]["recurrentes"]["yaExistian"] == 2
    despues = contenido_del_zip(exportar(entorno, USUARIO))[1]
    assert sin_instante(despues) == sin_instante(antes)


def test_una_transaccion_borrada_antes_de_reimportar_no_vuelve(entorno: Entorno) -> None:
    """Reimportar no resucita lo que la persona borró: la guarda `TXID#` sigue ahí."""
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    importar_y_entregar(entorno, OTRO_USUARIO, zip_de_a)
    del_ingreso = entorno.items(OTRO_USUARIO, "TX#2026-12-01#")
    assert len(del_ingreso) == 1  # el ingreso de la batería, la única del 01/12/2026
    entorno.tabla.delete_item(Key={"PK": del_ingreso[0]["PK"], "SK": del_ingreso[0]["SK"]})

    importar_y_entregar(entorno, OTRO_USUARIO, zip_de_a)

    quedan = contenido_del_zip(exportar(entorno, OTRO_USUARIO))[1]["transacciones"]
    assert len(quedan) == 5


# --- Importar: lo que no entra y las salvaguardas ---------------------------------------------


def test_un_archivo_no_valido_se_rechaza_y_la_cuenta_queda_como_estaba(entorno: Entorno) -> None:
    id_ = id_n(9001)
    entorno.api(
        "POST",
        "/v1/portabilidad/importaciones/url-subida",
        cuerpo={"id": id_},
        cabeceras={"Idempotency-Key": clave()},
    )
    etag = entorno.subir(USUARIO, id_, zip_con({"formatVersion": 2}))

    entorno.notificar(clave_de_subida(USUARIO, id_), etag)

    cuerpo = entorno.api("GET", f"/v1/portabilidad/importaciones/{id_}").cuerpo
    assert cuerpo["estado"] == "RECHAZADA" and cuerpo["motivoRechazo"]
    confirmar = entorno.api(
        "POST",
        f"/v1/portabilidad/importaciones/{id_}/confirmar",
        cabeceras={"Idempotency-Key": clave()},
    )
    assert confirmar.status == 409
    assert contenido_del_zip(exportar(entorno, USUARIO))[1]["transacciones"] == []


def test_confirmar_dos_veces_no_vuelve_a_publicar_el_evento(entorno: Entorno) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    id_ = id_n(9002)
    importar(entorno, OTRO_USUARIO, zip_de_a, id_)
    antes = entorno.item(OTRO_USUARIO, f"IMPORTCOMPLETA#{id_}")

    segunda = entorno.api(
        "POST",
        f"/v1/portabilidad/importaciones/{id_}/confirmar",
        usuario=OTRO_USUARIO,
        cabeceras={"Idempotency-Key": clave()},
    )

    despues = entorno.item(OTRO_USUARIO, f"IMPORTCOMPLETA#{id_}")
    assert segunda.status == 202
    assert entorno.publicar(TipoDeCambio.MODIFY, despues, antes) is None


@pytest.mark.parametrize("fallo", ["plantillas", "presupuestos", "recurrentes"])
def test_si_una_parte_no_responde_la_importacion_no_se_completa(
    entorno: Entorno, fallo: str
) -> None:
    """Sin el resultado de alguna de las cuatro partes la importación sigue CONFIRMADA."""
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    id_ = id_n(9100)
    entorno.api(
        "POST",
        "/v1/portabilidad/importaciones/url-subida",
        usuario=OTRO_USUARIO,
        cuerpo={"id": id_},
        cabeceras={"Idempotency-Key": clave()},
    )
    etag = entorno.subir(OTRO_USUARIO, id_, zip_de_a)
    entorno.notificar(clave_de_subida(OTRO_USUARIO, id_), etag)
    antes = entorno.item(OTRO_USUARIO, f"IMPORTCOMPLETA#{id_}")
    entorno.api(
        "POST",
        f"/v1/portabilidad/importaciones/{id_}/confirmar",
        usuario=OTRO_USUARIO,
        cabeceras={"Idempotency-Key": clave()},
    )
    evento = entorno.publicar(
        TipoDeCambio.MODIFY, entorno.item(OTRO_USUARIO, f"IMPORTCOMPLETA#{id_}"), antes
    )
    assert evento is not None

    entorno.bus_de_portabilidad(evento)
    for contexto in CON_IMPORTACION:
        if contexto != fallo:
            entorno.bus_de_contexto(contexto, evento)
            entorno.notificar(clave_de_resultado(OTRO_USUARIO, id_, contexto))

    ruta = f"/v1/portabilidad/importaciones/{id_}"
    cuerpo = entorno.api("GET", ruta, usuario=OTRO_USUARIO).cuerpo
    assert cuerpo["estado"] == "CONFIRMADA"
    assert cuerpo["resultados"][fallo] is None


def test_lo_que_se_registra_en_los_logs_no_lleva_datos_de_la_persona(
    entorno: Entorno, capsys: pytest.CaptureFixture[str]
) -> None:
    sembrar_cuenta(entorno, USUARIO)
    zip_de_a = exportar(entorno, USUARIO)
    importar_y_entregar(entorno, OTRO_USUARIO, zip_de_a)

    salida = capsys.readouterr().out

    assert USUARIO not in salida and OTRO_USUARIO not in salida
    assert "Cena con amigos" not in salida
