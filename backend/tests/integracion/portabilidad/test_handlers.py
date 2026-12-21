"""Los handlers de la mejora 05 con moto (plan 3.5 y 12.2; ADR 0036).

- `contextos/portabilidad/entrada/archivos.py`: notificaciones de S3 (montar, validar, recoger).
- `contextos/portabilidad/entrada/eventos.py`: `ImportacionConfirmada` (pedir las transacciones).
- `contextos/<ctx>/entrada/portabilidad.py`: `ExportacionSolicitada` e `ImportacionConfirmada` en
  cada contexto dueño de datos.
Los eventos y las notificaciones los hace el test a mano, con el mismo contenido que los de AWS.
"""

from __future__ import annotations

import importlib
import json
from operator import itemgetter
from typing import Any

import pytest

from compartido import partes_portables
from contextos.plantillas.dominio.plantilla import MAX_PLANTILLAS_POR_USUARIO
from contextos.portabilidad.aplicacion.pedir_transacciones_importadas import (
    ParteDeTransaccionesNoEncontrada,
)
from contextos.portabilidad.aplicacion.recoger_resultado import ResultadoNoValido
from contextos.portabilidad.dominio.resultados import ResultadoDeTransacciones
from contextos.recurrentes.dominio.recurrente import MAX_RECURRENTES_POR_USUARIO
from tests.integracion.eventos_http import USUARIO
from tests.integracion.portabilidad.ayudas import (
    FUENTE,
    ID,
    ID_2,
    OTRO_USUARIO,
    PARTES,
    Entorno,
    clave_de_parte,
    clave_de_parte_importada,
    clave_de_resultado,
    clave_de_subida,
    clave_del_zip,
    zip_con,
)
from tests.unit.portabilidad.bateria import (
    archivo,
    archivo_completo,
    plantilla,
    presupuesto,
    recurrente,
    transaccion,
    uuid_n,
)
from tests.unit.portabilidad.falsos import parte_exportada


def pedido(
    nombre: str,
    usuario: str = USUARIO,
    id_: str = ID,
    *,
    partes: tuple[str, ...] = PARTES,
    version: object = 1,
    source: str = FUENTE,
) -> dict[str, Any]:
    clave = "exportacion" if nombre == "ExportacionSolicitada" else "importacion"
    return {
        "id": "53dc4d37-cffa-4f76-80c9-8b7d4a4d2eaa",
        "detail-type": nombre,
        "source": source,
        "detail": {
            "version": version,
            "idEvento": "e-1",
            "ocurridoEn": "2026-12-20T10:00:01Z",
            "correlationId": id_,
            "usuarioId": usuario,
            clave: {"id": id_, "formatVersion": 1, "partes": list(partes)},
        },
    }


def exportacion_pedida(**opciones: Any) -> dict[str, Any]:
    return pedido("ExportacionSolicitada", **opciones)


def importacion_confirmada(**opciones: Any) -> dict[str, Any]:
    return pedido("ImportacionConfirmada", **opciones)


def poner(e: Entorno, clave: str, contenido: bytes) -> None:
    e.s3.put_object(Bucket="finanzas-portabilidad-test", Key=clave, Body=contenido)


def estado_de(e: Entorno, sk: str, usuario: str = USUARIO) -> str:
    item = e.item(usuario, sk)
    assert item is not None
    return str(item["estado"])


# --- archivos.py: las partes de una exportación -----------------------------------------------


def poner_las_partes(e: Entorno, contextos: tuple[str, ...] = PARTES) -> dict[str, Any]:
    datos = archivo_completo()
    for contexto in contextos:
        poner(e, clave_de_parte(USUARIO, ID, contexto), parte_exportada(contexto, datos[contexto]))
    return datos


def test_la_llegada_de_la_ultima_parte_monta_el_zip_y_deja_la_exportacion_lista(
    entorno: Entorno,
) -> None:
    entorno.sembrar_exportacion()
    datos = archivo_completo()

    for contexto in PARTES[:3]:
        poner(
            entorno,
            clave_de_parte(USUARIO, ID, contexto),
            parte_exportada(contexto, datos[contexto]),
        )
        entorno.notificar(clave_de_parte(USUARIO, ID, contexto))
        assert estado_de(entorno, f"EXPORT#{ID}") == "PREPARANDO"
    assert clave_del_zip(USUARIO, ID) not in entorno.claves()

    poner(
        entorno,
        clave_de_parte(USUARIO, ID, "recurrentes"),
        parte_exportada("recurrentes", datos["recurrentes"]),
    )
    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))

    item = entorno.item(USUARIO, f"EXPORT#{ID}")
    assert item is not None and item["estado"] == "LISTA"
    assert item["recuento"] == {
        "transacciones": 6,
        "plantillas": 2,
        "presupuestos": 2,
        "recurrentes": 2,
    }
    assert int(item["tamanoBytes"]) == len(entorno.objeto(clave_del_zip(USUARIO, ID)))
    assert entorno.claves(f"{USUARIO}/exportaciones/{ID}/") == [clave_del_zip(USUARIO, ID)]


def test_una_notificacion_repetida_tras_terminar_no_cambia_nada(entorno: Entorno) -> None:
    entorno.sembrar_exportacion()
    poner_las_partes(entorno)
    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))
    zip_antes = entorno.objeto(clave_del_zip(USUARIO, ID))

    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))  # S3 entrega al menos una vez

    assert estado_de(entorno, f"EXPORT#{ID}") == "LISTA"
    assert entorno.objeto(clave_del_zip(USUARIO, ID)) == zip_antes


def test_la_clave_llega_codificada_como_una_url(entorno: Entorno) -> None:
    entorno.sembrar_exportacion()
    poner_las_partes(entorno)

    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"), codificada=True)

    assert estado_de(entorno, f"EXPORT#{ID}") == "LISTA"


def test_sin_una_exportacion_en_la_tabla_la_notificacion_se_ignora(entorno: Entorno) -> None:
    poner_las_partes(entorno)

    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))

    assert clave_del_zip(USUARIO, ID) not in entorno.claves()


def test_la_exportacion_de_otra_persona_no_se_toca(entorno: Entorno) -> None:
    entorno.sembrar_exportacion(OTRO_USUARIO)
    poner_las_partes(entorno)  # las partes son de USUARIO, que no tiene exportación

    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))

    assert estado_de(entorno, f"EXPORT#{ID}", OTRO_USUARIO) == "PREPARANDO"


@pytest.mark.parametrize(
    "clave",
    [
        "basura.txt",
        "",
        f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip",  # el ZIP que escribe la montadora
        f"{USUARIO}/exportaciones/no-es-un-uuid/plantillas.parte.json",
        f"no-es-un-sub/exportaciones/{ID}/plantillas.parte.json",
        f"{USUARIO}/exportaciones/{ID}/tickets.parte.json",
        f"{USUARIO}/exportaciones/{ID}/../{ID}/plantillas.parte.json",
        f"{USUARIO}/importaciones/{ID}/plantillas.parte.json",
        f"{USUARIO}/importaciones/{ID}/plantillas.import.json",
        f"{USUARIO}/exportaciones/{ID}/plantillas.parte.json.bak",
    ],
)
def test_una_clave_con_otra_forma_se_ignora(entorno: Entorno, clave: str) -> None:
    entorno.sembrar_exportacion()
    poner_las_partes(entorno)

    entorno.notificar(clave)

    assert estado_de(entorno, f"EXPORT#{ID}") == "PREPARANDO"


def test_una_parte_con_elementos_no_validos_se_exporta_tal_cual(entorno: Entorno) -> None:
    """D10: la exportación siempre sale completa; lo inválido lo descarta la importación."""
    entorno.sembrar_exportacion()
    poner_las_partes(entorno, PARTES[:3])
    rara = parte_exportada("recurrentes", [recurrente(1, nombre="RARO-1", id="no-es-uuid")])
    poner(entorno, clave_de_parte(USUARIO, ID, "recurrentes"), rara)

    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))

    assert estado_de(entorno, f"EXPORT#{ID}") == "LISTA"


def test_una_parte_que_no_cumple_su_contrato_deja_la_exportacion_fallida_sin_contenido(
    entorno: Entorno,
) -> None:
    entorno.sembrar_exportacion()
    poner_las_partes(entorno, PARTES[:3])
    # D10: solo la estructura de la parte cuenta (una clave de más), no sus elementos.
    mala = json.dumps({"formatVersion": 1, "recurrentes": [], "SECRETO-731": 1}).encode()
    poner(entorno, clave_de_parte(USUARIO, ID, "recurrentes"), mala)

    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))

    item = entorno.item(USUARIO, f"EXPORT#{ID}")
    assert item is not None and item["estado"] == "FALLIDA"
    assert item["motivoFallo"] == "parte-no-valida-recurrentes"
    assert "SECRETO" not in json.dumps(item, default=str)
    assert clave_del_zip(USUARIO, ID) not in entorno.claves()


# --- archivos.py: la subida de una importación ------------------------------------------------


def test_una_subida_valida_deja_la_importacion_en_borrador_con_sus_cuatro_partes(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    etag = entorno.subir(USUARIO, ID, zip_con(archivo_completo()))

    entorno.notificar(clave_de_subida(USUARIO, ID), etag)

    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["estado"] == "BORRADOR"
    assert item["resumen"]["recuento"] == {
        "transacciones": 6,
        "plantillas": 2,
        "presupuestos": 2,
        "recurrentes": 2,
    }
    assert item["resumen"]["primeraFecha"] == "2026-12-01"
    assert item["resumen"]["ultimaFecha"] == "2026-12-03"
    assert entorno.claves(f"{USUARIO}/importaciones/{ID}/") == [
        clave_de_parte_importada(USUARIO, ID, c) for c in sorted(PARTES)
    ]
    for contexto in PARTES:
        parte = json.loads(entorno.objeto(clave_de_parte_importada(USUARIO, ID, contexto)))
        esperadas = 6 if contexto == "transacciones" else 2
        assert parte["formatVersion"] == 1 and len(parte[contexto]) == esperadas


def test_un_archivo_valido_pero_vacio_deja_cuatro_partes_vacias(entorno: Entorno) -> None:
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    etag = entorno.subir(USUARIO, ID, zip_con(archivo()))

    entorno.notificar(clave_de_subida(USUARIO, ID), etag)

    assert estado_de(entorno, f"IMPORTCOMPLETA#{ID}") == "BORRADOR"
    for contexto in PARTES:
        parte = json.loads(entorno.objeto(clave_de_parte_importada(USUARIO, ID, contexto)))
        assert parte[contexto] == []


@pytest.mark.parametrize(
    "contenido",
    [
        b"SECRETO-731 esto no es un zip",
        zip_con({"formatVersion": 2, "nota": "SECRETO-731"}),
        zip_con(archivo(transacciones=[transaccion(i, nota="SECRETO-731") for i in range(5001)])),
        zip_con(archivo(sub="SECRETO-731")),
    ],
    ids=["no es zip", "versión más nueva", "5.001 movimientos", "campo de identidad"],
)
def test_un_archivo_no_valido_se_rechaza_sin_datos_del_archivo_y_se_borra_la_subida(
    entorno: Entorno, contenido: bytes
) -> None:
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    etag = entorno.subir(USUARIO, ID, contenido)

    entorno.notificar(clave_de_subida(USUARIO, ID), etag)

    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["estado"] == "RECHAZADA"
    assert item["motivoRechazo"] and "SECRETO" not in json.dumps(item, default=str)
    assert entorno.claves(f"{USUARIO}/importaciones/{ID}/") == []


def test_un_elemento_no_valido_se_descarta_sin_sus_datos_y_el_resto_queda_en_borrador(
    entorno: Entorno,
) -> None:
    contenido = zip_con(
        archivo(
            transacciones=[transaccion(1, nota="SECRETO-731", importeCentimos=0), transaccion(2)]
        )
    )
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    etag = entorno.subir(USUARIO, ID, contenido)

    entorno.notificar(clave_de_subida(USUARIO, ID), etag)

    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["estado"] == "BORRADOR"
    assert item["resumen"]["recuento"]["transacciones"] == 1
    assert item["resumen"]["descartes"]["transacciones"] == {
        "noValidos": 1,
        "motivos": ["datos-no-validos"],
    }
    assert "SECRETO" not in json.dumps(item, default=str)
    parte = json.loads(entorno.objeto(clave_de_parte_importada(USUARIO, ID, "transacciones")))
    assert "SECRETO" not in json.dumps(parte) and len(parte["transacciones"]) == 1


def test_una_notificacion_repetida_de_la_misma_subida_no_cambia_el_borrador(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    etag = entorno.subir(USUARIO, ID, zip_con(archivo_completo()))
    entorno.notificar(clave_de_subida(USUARIO, ID), etag)
    antes = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")

    entorno.notificar(clave_de_subida(USUARIO, ID), etag)

    assert entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}") == antes
    assert len(entorno.claves(f"{USUARIO}/importaciones/{ID}/")) == 4


def test_si_la_subida_cambia_antes_de_leerse_se_rechaza_con_su_motivo(entorno: Entorno) -> None:
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    etag_viejo = entorno.subir(USUARIO, ID, zip_con(archivo()))
    entorno.subir(USUARIO, ID, zip_con(archivo_completo()))  # otra versión con otro ETag

    entorno.notificar(clave_de_subida(USUARIO, ID), etag_viejo)

    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["estado"] == "RECHAZADA"
    assert "cambió" in item["motivoRechazo"]


def test_una_notificacion_sin_etag_se_ignora(entorno: Entorno) -> None:
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    entorno.subir(USUARIO, ID, zip_con(archivo_completo()))

    entorno.notificar(clave_de_subida(USUARIO, ID), None)

    assert estado_de(entorno, f"IMPORTCOMPLETA#{ID}") == "ESPERANDO_ARCHIVO"
    assert clave_de_subida(USUARIO, ID) in entorno.claves()


def test_una_subida_sin_importacion_en_la_tabla_no_crea_nada(entorno: Entorno) -> None:
    etag = entorno.subir(USUARIO, ID, zip_con(archivo_completo()))

    entorno.notificar(clave_de_subida(USUARIO, ID), etag)

    assert entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}") is None
    assert entorno.claves(f"{USUARIO}/importaciones/{ID}/") == [clave_de_subida(USUARIO, ID)]


def test_una_importacion_sin_validar_pasados_30_minutos_se_ve_rechazada(entorno: Entorno) -> None:
    """El plazo se aplica al leer: no hace falta que ningún proceso la toque."""
    entorno.sembrar_importacion("ESPERANDO_ARCHIVO")
    antes = "2026-01-01T00:00:00Z"
    entorno.tabla.update_item(
        Key={"PK": f"USER#{USUARIO}", "SK": f"IMPORTCOMPLETA#{ID}"},
        UpdateExpression="SET creadoEn = :c",
        ExpressionAttributeValues={":c": antes},
    )

    respuesta = entorno.api("GET", f"/v1/portabilidad/importaciones/{ID}")

    assert respuesta.cuerpo["estado"] == "RECHAZADA"


# --- archivos.py: los resultados de las partes ------------------------------------------------


def resultado(nuevas: int = 1, ya: int = 0, no: int = 0, motivos: tuple[str, ...] = ()) -> bytes:
    return partes_portables.resultado(nuevas, ya, no, motivos)


def test_el_resultado_de_cada_parte_se_guarda_y_con_las_cuatro_la_importacion_se_completa(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    for contexto in PARTES:
        poner(entorno, clave_de_parte_importada(USUARIO, ID, contexto), b"{}")
    entorno.importaciones().guardar_resultado(
        USUARIO, ID, "transacciones", ResultadoDeTransacciones(pedidas=6, ya_pedidas=0)
    )

    for contexto in ("plantillas", "presupuestos"):
        poner(entorno, clave_de_resultado(USUARIO, ID, contexto), resultado())
        entorno.notificar(clave_de_resultado(USUARIO, ID, contexto))
        assert estado_de(entorno, f"IMPORTCOMPLETA#{ID}") == "CONFIRMADA"
    assert len(entorno.claves(f"{USUARIO}/importaciones/{ID}/")) == 6  # 4 partes + 2 resultados

    ultimo = resultado(2, 1, 1, ("datos-no-validos",))
    poner(entorno, clave_de_resultado(USUARIO, ID, "recurrentes"), ultimo)
    entorno.notificar(clave_de_resultado(USUARIO, ID, "recurrentes"))

    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["estado"] == "COMPLETADA"
    assert item["resultados"]["recurrentes"] == {
        "nuevas": 2,
        "yaExistian": 1,
        "noImportadas": 1,
        "motivos": ["datos-no-validos"],
    }
    assert not [c for c in entorno.claves() if c.endswith(".import.json")]


def test_un_resultado_repetido_o_distinto_no_pisa_al_primero(entorno: Entorno) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    poner(entorno, clave_de_resultado(USUARIO, ID, "plantillas"), resultado(3))
    entorno.notificar(clave_de_resultado(USUARIO, ID, "plantillas"))
    poner(entorno, clave_de_resultado(USUARIO, ID, "plantillas"), resultado(99))

    entorno.notificar(clave_de_resultado(USUARIO, ID, "plantillas"))

    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["resultados"]["plantillas"]["nuevas"] == 3


@pytest.mark.parametrize(
    "malo",
    [
        b"no es json",
        json.dumps({"nuevas": 1, "yaExistian": 0, "noImportadas": 0, "motivos": ["raro"]}).encode(),
        json.dumps({"nuevas": -1, "yaExistian": 0, "noImportadas": 0, "motivos": []}).encode(),
        json.dumps({"nuevas": True, "yaExistian": 0, "noImportadas": 0, "motivos": []}).encode(),
        json.dumps({"nuevas": 1}).encode(),
    ],
    ids=["no json", "motivo desconocido", "contador negativo", "booleano", "faltan campos"],
)
def test_un_resultado_que_no_cumple_el_contrato_sale_como_error_para_reintentar(
    entorno: Entorno, malo: bytes
) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    poner(entorno, clave_de_resultado(USUARIO, ID, "plantillas"), malo)

    with pytest.raises((ResultadoNoValido, ValueError)):
        entorno.notificar(clave_de_resultado(USUARIO, ID, "plantillas"))

    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None and item["resultados"] == {}


def test_el_resultado_de_una_importacion_que_no_existe_no_crea_nada(entorno: Entorno) -> None:
    poner(entorno, clave_de_resultado(USUARIO, ID, "plantillas"), resultado())

    entorno.notificar(clave_de_resultado(USUARIO, ID, "plantillas"))

    assert entorno.items(USUARIO, "IMPORTCOMPLETA#") == []


# --- eventos.py: pedir las transacciones de una importación confirmada ------------------------


def poner_transacciones_importadas(e: Entorno, transacciones: list[dict[str, Any]]) -> None:
    poner(
        e,
        clave_de_parte_importada(USUARIO, ID, "transacciones"),
        parte_exportada("transacciones", transacciones),
    )


def solicitudes_pedidas(e: Entorno, usuario: str = USUARIO) -> list[dict[str, Any]]:
    return e.items(usuario, "PORTSOLTX#")


def resultado_de_transacciones(e: Entorno, id_: str) -> Any:
    item = e.item(USUARIO, f"IMPORTCOMPLETA#{id_}")
    assert item is not None
    return item["resultados"]["transacciones"]


def test_importacion_confirmada_pide_cada_transaccion_y_guarda_el_resultado(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    poner_transacciones_importadas(entorno, [transaccion(1), transaccion(2, nota="Otra")])

    entorno.bus_de_portabilidad(importacion_confirmada())

    pedidas = solicitudes_pedidas(entorno)
    assert sorted(i["solicitud"]["id"] for i in pedidas) == sorted([uuid_n(1), uuid_n(2)])
    assert all(i["idImportacion"] == ID for i in pedidas)
    item = entorno.item(USUARIO, f"IMPORTCOMPLETA#{ID}")
    assert item is not None
    assert item["resultados"]["transacciones"] == {"pedidas": 2, "yaPedidas": 0}
    assert item["estado"] == "CONFIRMADA"  # faltan las otras tres partes


def test_el_mismo_evento_dos_veces_no_duplica_ni_cambia_el_resultado(entorno: Entorno) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    poner_transacciones_importadas(entorno, [transaccion(1), transaccion(2)])
    entorno.bus_de_portabilidad(importacion_confirmada())
    antes = solicitudes_pedidas(entorno)

    entorno.bus_de_portabilidad(importacion_confirmada())

    assert solicitudes_pedidas(entorno) == antes
    assert resultado_de_transacciones(entorno, ID) == {"pedidas": 2, "yaPedidas": 0}


def test_con_los_otros_tres_resultados_ya_presentes_el_evento_completa_la_importacion(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    poner_transacciones_importadas(entorno, [transaccion(1)])
    for contexto in PARTES[1:]:
        poner(entorno, clave_de_parte_importada(USUARIO, ID, contexto), b"{}")
        poner(entorno, clave_de_resultado(USUARIO, ID, contexto), resultado())
        entorno.notificar(clave_de_resultado(USUARIO, ID, contexto))
    assert estado_de(entorno, f"IMPORTCOMPLETA#{ID}") == "CONFIRMADA"

    entorno.bus_de_portabilidad(importacion_confirmada())

    assert estado_de(entorno, f"IMPORTCOMPLETA#{ID}") == "COMPLETADA"
    assert not [c for c in entorno.claves() if c.endswith(".import.json")]


def test_una_transaccion_ya_pedida_por_otra_importacion_cuenta_como_ya_pedida(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("CONFIRMADA", id_=ID)
    entorno.sembrar_importacion("CONFIRMADA", id_=ID_2)
    poner(
        entorno,
        clave_de_parte_importada(USUARIO, ID, "transacciones"),
        parte_exportada("transacciones", [transaccion(1), transaccion(2)]),
    )
    poner(
        entorno,
        clave_de_parte_importada(USUARIO, ID_2, "transacciones"),
        parte_exportada("transacciones", [transaccion(2), transaccion(3)]),
    )
    entorno.bus_de_portabilidad(importacion_confirmada(id_=ID))

    entorno.bus_de_portabilidad(importacion_confirmada(id_=ID_2))

    assert resultado_de_transacciones(entorno, ID_2) == {"pedidas": 1, "yaPedidas": 1}
    assert len(solicitudes_pedidas(entorno)) == 3


def test_una_parte_de_transacciones_vacia_deja_cero_pedidas(entorno: Entorno) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    poner_transacciones_importadas(entorno, [])

    entorno.bus_de_portabilidad(importacion_confirmada())

    assert resultado_de_transacciones(entorno, ID) == {"pedidas": 0, "yaPedidas": 0}


def test_si_la_parte_de_transacciones_no_esta_el_evento_falla_para_reintentarse(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("CONFIRMADA")

    with pytest.raises(ParteDeTransaccionesNoEncontrada):
        entorno.bus_de_portabilidad(importacion_confirmada())

    assert solicitudes_pedidas(entorno) == []


@pytest.mark.parametrize(
    "malo",
    [
        importacion_confirmada(source="finanzas.otra"),
        importacion_confirmada(version=2),
        importacion_confirmada(version="1"),
        importacion_confirmada(version=True),
        importacion_confirmada(id_="no-es-uuid"),
        importacion_confirmada(usuario="no-es-sub"),
        pedido("ExportacionSolicitada"),
        {"detail-type": "ImportacionConfirmada", "source": FUENTE},
        {},
    ],
    ids=[
        "otra fuente",
        "versión 2",
        "versión texto",
        "versión booleana",
        "id no uuid",
        "usuario no sub",
        "otro evento",
        "sin detail",
        "vacío",
    ],
)
def test_un_evento_que_no_cumple_el_contrato_se_descarta_sin_tocar_nada(
    entorno: Entorno, malo: dict[str, Any]
) -> None:
    entorno.sembrar_importacion("CONFIRMADA")
    poner_transacciones_importadas(entorno, [transaccion(1)])

    entorno.bus_de_portabilidad(malo)  # no lanza

    assert solicitudes_pedidas(entorno) == []


def test_una_importacion_confirmada_de_otra_persona_se_resuelve_con_su_propio_usuario(
    entorno: Entorno,
) -> None:
    entorno.sembrar_importacion("CONFIRMADA", usuario=OTRO_USUARIO)
    poner(
        entorno,
        clave_de_parte_importada(OTRO_USUARIO, ID, "transacciones"),
        parte_exportada("transacciones", [transaccion(1)]),
    )

    entorno.bus_de_portabilidad(importacion_confirmada(usuario=OTRO_USUARIO))

    assert len(solicitudes_pedidas(entorno, OTRO_USUARIO)) == 1
    assert solicitudes_pedidas(entorno, USUARIO) == []


# --- Los logs de portabilidad -----------------------------------------------------------------


def test_los_logs_de_los_handlers_no_llevan_el_sub_ni_el_contenido(
    entorno: Entorno, capsys: pytest.CaptureFixture[str]
) -> None:
    entorno.sembrar_exportacion()
    entorno.sembrar_importacion("CONFIRMADA", id_=ID_2)
    poner_las_partes(entorno)
    entorno.notificar(clave_de_parte(USUARIO, ID, "recurrentes"))
    poner(
        entorno,
        clave_de_parte_importada(USUARIO, ID_2, "transacciones"),
        parte_exportada("transacciones", [transaccion(1, nota="SECRETO-731")]),
    )
    entorno.bus_de_portabilidad(importacion_confirmada(id_=ID_2))
    entorno.notificar(f"{USUARIO}/exportaciones/{ID}/basura.parte.json")

    salida = capsys.readouterr().out

    assert USUARIO not in salida and "SECRETO" not in salida
    assert "exportaciones/" not in salida  # la clave de S3 lleva el sub


# --- Las Lambdas de cada contexto: exportar ---------------------------------------------------


def sembrar_para_exportar(e: Entorno, usuario: str = USUARIO) -> None:
    e.sembrar_transacciones(usuario, [transaccion(1), transaccion(2, nota="Otra")])
    for n in (1, 2):
        e.sembrar_plantilla(usuario, plantilla(n))
    e.sembrar_presupuesto(usuario, presupuesto("OCIO"))
    e.sembrar_presupuesto(usuario, presupuesto("ROPA", limiteMensualCentimos=5000))
    for n in (1, 2):
        e.sembrar_recurrente(usuario, recurrente(n))


def parte_escrita(e: Entorno, contexto: str, usuario: str = USUARIO, id_: str = ID) -> Any:
    return json.loads(e.objeto(clave_de_parte(usuario, id_, contexto)))


@pytest.mark.parametrize("contexto", PARTES)
def test_cada_contexto_escribe_su_parte_con_los_datos_de_la_persona(
    entorno: Entorno, contexto: str
) -> None:
    sembrar_para_exportar(entorno)

    entorno.bus_de_contexto(contexto, exportacion_pedida())

    parte = parte_escrita(entorno, contexto)
    assert parte["formatVersion"] == 1 and set(parte) == {"formatVersion", contexto}
    assert len(parte[contexto]) == 2
    assert entorno.claves(f"{USUARIO}/exportaciones/{ID}/") == [
        clave_de_parte(USUARIO, ID, contexto)
    ]


def test_la_parte_de_transacciones_es_la_forma_portable_de_cada_una(entorno: Entorno) -> None:
    sembrar_para_exportar(entorno)

    entorno.bus_de_contexto("transacciones", exportacion_pedida())

    por_id = itemgetter("id")
    escritas = sorted(parte_escrita(entorno, "transacciones")["transacciones"], key=por_id)
    assert escritas == sorted([transaccion(1), transaccion(2, nota="Otra")], key=por_id)


def test_la_parte_de_presupuestos_lleva_categoria_y_limite(entorno: Entorno) -> None:
    sembrar_para_exportar(entorno)

    entorno.bus_de_contexto("presupuestos", exportacion_pedida())

    escritos = parte_escrita(entorno, "presupuestos")["presupuestos"]
    por_categoria = {p["categoria"]: p["limiteMensualCentimos"] for p in escritos}
    assert por_categoria == {"OCIO": 20000, "ROPA": 5000}


@pytest.mark.parametrize("contexto", PARTES)
def test_sin_datos_cada_contexto_escribe_igualmente_su_parte_vacia(
    entorno: Entorno, contexto: str
) -> None:
    entorno.bus_de_contexto(contexto, exportacion_pedida())

    assert parte_escrita(entorno, contexto) == {"formatVersion": 1, contexto: []}


@pytest.mark.parametrize("contexto", PARTES)
def test_cada_contexto_solo_exporta_los_datos_de_la_persona_del_evento(
    entorno: Entorno, contexto: str
) -> None:
    sembrar_para_exportar(entorno, OTRO_USUARIO)

    entorno.bus_de_contexto(contexto, exportacion_pedida())

    assert parte_escrita(entorno, contexto)[contexto] == []


@pytest.mark.parametrize("contexto", PARTES)
def test_el_mismo_evento_dos_veces_reescribe_la_misma_parte(
    entorno: Entorno, contexto: str
) -> None:
    sembrar_para_exportar(entorno)
    entorno.bus_de_contexto(contexto, exportacion_pedida())
    primera = entorno.objeto(clave_de_parte(USUARIO, ID, contexto))

    entorno.bus_de_contexto(contexto, exportacion_pedida())

    assert entorno.objeto(clave_de_parte(USUARIO, ID, contexto)) == primera


MALOS_PARA_UN_CONTEXTO = {
    "otra fuente": exportacion_pedida(source="finanzas.transacciones"),
    "versión 2": exportacion_pedida(version=2),
    "versión texto": exportacion_pedida(version="1"),
    "id no uuid": exportacion_pedida(id_="no-es-uuid"),
    "usuario no sub": exportacion_pedida(usuario="no-es-sub"),
    "sin partes": exportacion_pedida(partes=()),
    "otro evento": {"detail-type": "TransaccionSolicitada", "source": FUENTE, "detail": {}},
    "vacío": {},
}


@pytest.mark.parametrize("contexto", PARTES)
@pytest.mark.parametrize("caso", sorted(MALOS_PARA_UN_CONTEXTO))
def test_un_evento_que_no_cumple_el_contrato_o_no_pide_esta_parte_no_escribe_nada(
    entorno: Entorno, contexto: str, caso: str
) -> None:
    sembrar_para_exportar(entorno)

    entorno.bus_de_contexto(contexto, MALOS_PARA_UN_CONTEXTO[caso])  # no lanza

    assert entorno.claves() == []


@pytest.mark.parametrize("contexto", PARTES)
def test_si_el_evento_no_incluye_esta_parte_el_contexto_no_escribe(
    entorno: Entorno, contexto: str
) -> None:
    sembrar_para_exportar(entorno)
    otras = tuple(p for p in PARTES if p != contexto)

    entorno.bus_de_contexto(contexto, exportacion_pedida(partes=otras))

    assert entorno.claves() == []


def test_transacciones_no_atiende_el_evento_de_importacion(entorno: Entorno) -> None:
    """Sus transacciones llegan por `TransaccionSolicitada`, no por `ImportacionConfirmada`."""
    poner(
        entorno,
        clave_de_parte_importada(USUARIO, ID, "transacciones"),
        parte_exportada("transacciones", [transaccion(1)]),
    )

    entorno.bus_de_contexto("transacciones", importacion_confirmada())

    assert entorno.claves(f"{USUARIO}/importaciones/{ID}/") == [
        clave_de_parte_importada(USUARIO, ID, "transacciones")
    ]


# --- Las Lambdas de cada contexto: importar ---------------------------------------------------

CON_IMPORTACION = ("plantillas", "presupuestos", "recurrentes")


def poner_parte_importada(e: Entorno, contexto: str, elementos: list[dict[str, Any]]) -> None:
    poner(
        e,
        clave_de_parte_importada(USUARIO, ID, contexto),
        parte_exportada(contexto, elementos),
    )


def resultado_escrito(e: Entorno, contexto: str, id_: str = ID) -> Any:
    return json.loads(e.objeto(clave_de_resultado(USUARIO, id_, contexto)))


def lo_que_tiene_ahora(e: Entorno, contexto: str) -> list[dict[str, Any]]:
    """Lo que la persona tiene en la cuenta, leído por la propia exportación del contexto."""
    id_ = "9f8e7d6c-5b4a-4c3d-8e2f-1a0b9c8d7e6f"
    e.bus_de_contexto(contexto, exportacion_pedida(id_=id_))
    elementos: list[dict[str, Any]] = parte_escrita(e, contexto, id_=id_)[contexto]
    return elementos


@pytest.mark.parametrize("contexto", CON_IMPORTACION)
def test_cada_contexto_importa_su_parte_y_deja_su_resultado(
    entorno: Entorno, contexto: str
) -> None:
    poner_parte_importada(entorno, contexto, archivo_completo()[contexto])

    entorno.bus_de_contexto(contexto, importacion_confirmada())

    assert resultado_escrito(entorno, contexto) == {
        "formatVersion": 1,
        "nuevas": 2,
        "yaExistian": 0,
        "noImportadas": 0,
        "motivos": [],
    }
    assert len(lo_que_tiene_ahora(entorno, contexto)) == 2


@pytest.mark.parametrize("contexto", CON_IMPORTACION)
def test_el_mismo_evento_dos_veces_no_duplica_y_el_primer_resultado_gana(
    entorno: Entorno, contexto: str
) -> None:
    poner_parte_importada(entorno, contexto, archivo_completo()[contexto])
    entorno.bus_de_contexto(contexto, importacion_confirmada())
    primero = resultado_escrito(entorno, contexto)

    entorno.bus_de_contexto(contexto, importacion_confirmada())

    assert resultado_escrito(entorno, contexto) == primero
    assert len(lo_que_tiene_ahora(entorno, contexto)) == 2


@pytest.mark.parametrize("contexto", CON_IMPORTACION)
def test_sin_parte_importada_deja_un_resultado_que_lo_dice(entorno: Entorno, contexto: str) -> None:
    entorno.bus_de_contexto(contexto, importacion_confirmada())

    assert resultado_escrito(entorno, contexto) == {
        "formatVersion": 1,
        "nuevas": 0,
        "yaExistian": 0,
        "noImportadas": 0,
        "motivos": ["parte-no-encontrada"],
    }


@pytest.mark.parametrize(
    ("contexto", "malo"),
    [
        ("plantillas", plantilla(9, nombre="")),
        ("presupuestos", presupuesto("NOMINA")),
        ("recurrentes", recurrente(9, diaDelMes=40)),
    ],
)
def test_un_elemento_que_el_dominio_no_acepta_no_se_importa_y_los_demas_si(
    entorno: Entorno, contexto: str, malo: dict[str, Any]
) -> None:
    bueno = archivo_completo()[contexto][0]
    poner_parte_importada(entorno, contexto, [bueno, malo])

    entorno.bus_de_contexto(contexto, importacion_confirmada())

    escrito = resultado_escrito(entorno, contexto)
    assert (escrito["nuevas"], escrito["noImportadas"]) == (1, 1)
    assert escrito["motivos"] == ["datos-no-validos"]
    assert len(lo_que_tiene_ahora(entorno, contexto)) == 1


@pytest.mark.parametrize(
    ("contexto", "sembrar", "elemento", "campo", "lo_que_habia"),
    [
        (
            "plantillas",
            lambda e, u: e.sembrar_plantilla(u, plantilla(1, nombre="Lo de la cuenta")),
            plantilla(1, nombre="Lo del archivo"),
            "nombre",
            "Lo de la cuenta",
        ),
        (
            "presupuestos",
            lambda e, u: e.sembrar_presupuesto(u, presupuesto("OCIO", limiteMensualCentimos=111)),
            presupuesto("OCIO", limiteMensualCentimos=99999),
            "limiteMensualCentimos",
            111,
        ),
        (
            "recurrentes",
            lambda e, u: e.sembrar_recurrente(u, recurrente(1, nombre="Lo de la cuenta")),
            recurrente(1, nombre="Lo del archivo"),
            "nombre",
            "Lo de la cuenta",
        ),
    ],
    ids=CON_IMPORTACION,
)
def test_gana_lo_que_ya_hay_en_la_cuenta(
    entorno: Entorno,
    contexto: str,
    sembrar: Any,
    elemento: dict[str, Any],
    campo: str,
    lo_que_habia: object,
) -> None:
    sembrar(entorno, USUARIO)
    poner_parte_importada(entorno, contexto, [elemento])

    entorno.bus_de_contexto(contexto, importacion_confirmada())

    escrito = resultado_escrito(entorno, contexto)
    assert (escrito["nuevas"], escrito["yaExistian"]) == (0, 1)
    tiene = lo_que_tiene_ahora(entorno, contexto)
    assert len(tiene) == 1 and tiene[0][campo] == lo_que_habia


@pytest.mark.parametrize(
    ("contexto", "maximo", "construir"),
    [
        ("plantillas", MAX_PLANTILLAS_POR_USUARIO, plantilla),
        ("recurrentes", MAX_RECURRENTES_POR_USUARIO, recurrente),
    ],
)
def test_lo_que_pasa_del_limite_por_persona_no_se_importa_y_lo_dice(
    entorno: Entorno, contexto: str, maximo: int, construir: Any
) -> None:
    poner_parte_importada(entorno, contexto, [construir(n) for n in range(maximo + 1)])

    entorno.bus_de_contexto(contexto, importacion_confirmada())

    escrito = resultado_escrito(entorno, contexto)
    assert (escrito["nuevas"], escrito["noImportadas"]) == (maximo, 1)
    assert escrito["motivos"] == ["limite-alcanzado"]


def test_los_presupuestos_se_identifican_por_categoria_y_no_por_orden(entorno: Entorno) -> None:
    poner_parte_importada(entorno, "presupuestos", [presupuesto("OCIO"), presupuesto("OCIO")])

    entorno.bus_de_contexto("presupuestos", importacion_confirmada())

    escrito = resultado_escrito(entorno, "presupuestos")
    assert (escrito["nuevas"], escrito["yaExistian"]) == (1, 1)


def test_importar_deja_a_la_otra_persona_sin_tocar(entorno: Entorno) -> None:
    poner_parte_importada(entorno, "plantillas", archivo_completo()["plantillas"])
    entorno.bus_de_contexto("plantillas", importacion_confirmada())
    id_otra = "8e7d6c5b-4a3f-4e2d-9c1b-0a9f8e7d6c5b"

    entorno.bus_de_contexto("plantillas", exportacion_pedida(usuario=OTRO_USUARIO, id_=id_otra))

    escrito = parte_escrita(entorno, "plantillas", OTRO_USUARIO, id_otra)
    assert escrito["plantillas"] == []


def test_los_logs_de_las_lambdas_de_contexto_no_llevan_sub_ni_datos(
    entorno: Entorno, capsys: pytest.CaptureFixture[str]
) -> None:
    sembrar_para_exportar(entorno)
    entorno.sembrar_transacciones(USUARIO, [transaccion(5, nota="SECRETO-731")])
    entorno.sembrar_plantilla(USUARIO, plantilla(7, nombre="SECRETO-731"))
    poner_parte_importada(entorno, "presupuestos", archivo_completo()["presupuestos"])
    for contexto in PARTES:
        entorno.bus_de_contexto(contexto, exportacion_pedida())
    entorno.bus_de_contexto("presupuestos", importacion_confirmada())

    salida = capsys.readouterr().out

    assert USUARIO not in salida and "SECRETO" not in salida


class LoggerQueAnota:
    def __init__(self) -> None:
        self.avisos: list[tuple[str, dict[str, Any]]] = []

    def warning(self, mensaje: str, *, extra: dict[str, Any]) -> None:
        self.avisos.append((mensaje, extra))


@pytest.mark.parametrize("contexto", ["plantillas", "presupuestos", "recurrentes"])
def test_el_aviso_del_403_es_un_warning_con_el_codigo_y_sin_datos(
    contexto: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    modulo = importlib.import_module(f"contextos.{contexto}.entrada.portabilidad")
    anotador = LoggerQueAnota()
    monkeypatch.setattr(modulo, "logger", anotador)

    modulo._avisar_acceso_denegado("AccessDenied")

    assert anotador.avisos == [
        (
            "Parte no accesible (403): se trata como no encontrada",
            {"codigo_error": "AccessDenied"},
        )
    ]
