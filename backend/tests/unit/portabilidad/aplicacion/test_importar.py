"""Casos de uso de importar: pedir la subida, validar, confirmar, pedir las transacciones y
recoger los resultados (plan 3.2, 3.4 y 12.1).

Interfaz que fijan estos tests (módulos de `contextos.portabilidad.aplicacion`):
- `pedir_url_de_subida.PedirUrlDeSubida(importaciones, almacen, reloj)`; `.ejecutar(usuario_id,
  id_)` -> `(ImportacionCompleta, url)`. Cupo de 3 por día UTC (`CupoAgotado`).
- `validar_importacion.ValidarImportacion(importaciones, almacen, reloj)`;
  `.ejecutar(usuario_id, id_, etag)` -> None: reserva por ETag, lee la subida, valida y deja las 4
  partes `.import.json` (también vacías) y BORRADOR con resumen; o RECHAZADA con un motivo fijo.
  La subida se borra siempre.
- `confirmar_importacion.ConfirmarImportacion(importaciones, reloj)`; `.ejecutar(usuario_id, id_)`
  -> la importación (CONFIRMADA o COMPLETADA). Naturalmente idempotente. Lanza
  `ImportacionNoEncontrada` o `ImportacionNoConfirmable` (de `dominio.errores`).
- `pedir_transacciones_importadas.PedirTransaccionesImportadas(importaciones, solicitudes, almacen,
  reloj, pausa)`; `.ejecutar(usuario_id, id_)` -> `ResultadoDeTransacciones`. Una solicitud por
  transacción a 10 por segundo (`pausa(0.1)` entre una y la siguiente), y guarda el resultado
  una sola vez.
- `recoger_resultado.RecogerResultado(importaciones, almacen)`; `.ejecutar(usuario_id, id_,
  contexto)`; `completar_si_procede.CompletarSiProcede(importaciones, almacen)`;
  `.ejecutar(usuario_id, id_)`.
- Puerto `aplicacion.almacen_de_portabilidad`: `ArchivoCambiado` y `ArchivoDemasiadoGrande`.
"""

import io
import json
import zipfile
from datetime import timedelta
from typing import Any

import pytest

from tests.unit.portabilidad.bateria import archivo, archivo_completo, transaccion, uuid_n
from tests.unit.portabilidad.fabricas import (
    AHORA,
    ID,
    OTRO_ID,
    PARTES,
    USUARIO,
    aplicacion,
    dominio,
)
from tests.unit.portabilidad.falsos import (
    AlmacenEnMemoria,
    ImportacionesEnMemoria,
    RelojFalso,
    SolicitudesEnMemoria,
    con_resultado,
    etag_de,
)


def estado() -> Any:
    return dominio("importacion_completa").Estado


def zip_de(datos: Any) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("datos.json", json.dumps(datos))
    return memoria.getvalue()


# --- PedirUrlDeSubida -------------------------------------------------------------------------


def test_pedir_la_url_crea_la_importacion_esperando_el_archivo() -> None:
    importaciones = ImportacionesEnMemoria()
    caso = aplicacion("pedir_url_de_subida").PedirUrlDeSubida(
        importaciones, AlmacenEnMemoria(), RelojFalso(AHORA)
    )

    importacion, url = caso.ejecutar(USUARIO, ID)

    assert importacion.estado is estado().ESPERANDO_ARCHIVO
    assert url.campos["key"].endswith(f"/importaciones/{ID}/archivo.subida.zip")
    assert importaciones.obtener(USUARIO, ID) == importacion


def test_la_cuarta_importacion_del_dia_agota_el_cupo_y_un_id_repetido_es_un_conflicto() -> None:
    importaciones = ImportacionesEnMemoria()
    caso = aplicacion("pedir_url_de_subida").PedirUrlDeSubida(
        importaciones, AlmacenEnMemoria(), RelojFalso(AHORA)
    )
    ids = [ID, OTRO_ID, "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f"]
    for id_ in ids:
        caso.ejecutar(USUARIO, id_)

    with pytest.raises(dominio("errores").CupoAgotado):
        caso.ejecutar(USUARIO, "6e7f8091-2b3c-4d4e-8f50-6b7c8d9e0f1a")
    with pytest.raises(dominio("errores").ImportacionYaExiste):
        caso.ejecutar(USUARIO, ID)


# --- ValidarImportacion -----------------------------------------------------------------------


def con_subida(datos: Any = None, contenido: bytes | None = None) -> tuple[Any, Any, bytes]:
    importaciones = ImportacionesEnMemoria()
    aplicacion("pedir_url_de_subida").PedirUrlDeSubida(
        importaciones, AlmacenEnMemoria(), RelojFalso(AHORA)
    ).ejecutar(USUARIO, ID)
    almacen = AlmacenEnMemoria()
    subida = contenido if contenido is not None else zip_de(datos or archivo_completo())
    almacen.subidas[(USUARIO, ID)] = subida
    return importaciones, almacen, subida


def validar(importaciones: Any, almacen: Any, etag: str, ahora: Any = AHORA) -> None:
    caso = aplicacion("validar_importacion").ValidarImportacion(
        importaciones, almacen, RelojFalso(ahora)
    )
    caso.ejecutar(USUARIO, ID, etag)


def test_un_archivo_valido_queda_en_borrador_con_su_resumen_y_las_cuatro_partes() -> None:
    importaciones, almacen, subida = con_subida()
    ahora = AHORA + timedelta(minutes=1)

    validar(importaciones, almacen, etag_de(subida), ahora)

    final = importaciones.obtener(USUARIO, ID)
    assert final.estado is estado().BORRADOR
    assert final.validada_en == ahora
    recuento = final.resumen.recuento
    assert (
        recuento.transacciones,
        recuento.plantillas,
        recuento.presupuestos,
        recuento.recurrentes,
    ) == (6, 2, 2, 2)
    assert str(final.resumen.primera_fecha) == "2026-12-01"
    assert str(final.resumen.ultima_fecha) == "2026-12-03"
    assert {c for (_, _, c) in almacen.partes_importadas} == set(PARTES)
    plantillas = json.loads(almacen.partes_importadas[(USUARIO, ID, "plantillas")])
    assert plantillas == {"formatVersion": 1, "plantillas": archivo_completo()["plantillas"]}


def test_un_archivo_sin_datos_deja_las_cuatro_partes_vacias_y_fechas_nulas() -> None:
    importaciones, almacen, subida = con_subida(archivo())

    validar(importaciones, almacen, etag_de(subida))

    final = importaciones.obtener(USUARIO, ID)
    assert final.estado is estado().BORRADOR
    assert final.resumen.primera_fecha is None and final.resumen.ultima_fecha is None
    for contexto in PARTES:
        parte = json.loads(almacen.partes_importadas[(USUARIO, ID, contexto)])
        assert parte == {"formatVersion": 1, contexto: []}


def test_la_subida_se_borra_en_los_dos_casos() -> None:
    for datos in (archivo(), archivo(extra=1)):
        importaciones, almacen, subida = con_subida(datos)

        validar(importaciones, almacen, etag_de(subida))

        assert (USUARIO, ID) not in almacen.subidas
        assert "subida" in almacen.borrados


@pytest.mark.parametrize(
    ("caso", "contenido"),
    [
        ("no es un zip", b"no soy un zip"),
        ("campo de más", zip_de(archivo(extra=1))),
        ("versión más nueva", zip_de(archivo(formatVersion=2))),
        ("zip vacío, sin datos.json", b"PK\x05\x06" + b"\x00" * 18),
    ],
)
def test_un_archivo_no_valido_queda_rechazado_con_motivo_y_sin_partes(
    caso: str, contenido: bytes
) -> None:
    importaciones, almacen, subida = con_subida(contenido=contenido)

    validar(importaciones, almacen, etag_de(subida))

    final = importaciones.obtener(USUARIO, ID)
    assert final.estado is estado().RECHAZADA, caso
    assert final.motivo_rechazo
    assert almacen.partes_importadas == {}


def test_el_motivo_del_rechazo_no_lleva_contenido_del_archivo() -> None:
    malo = archivo(sub="SECRETO-NOTA-731")
    importaciones, almacen, subida = con_subida(malo)

    validar(importaciones, almacen, etag_de(subida))

    assert "SECRETO" not in importaciones.obtener(USUARIO, ID).motivo_rechazo


def test_un_elemento_no_valido_se_descarta_y_queda_en_borrador_sin_sus_datos() -> None:
    malo = archivo(
        transacciones=[transaccion(1, nota="SECRETO-NOTA-731", importeCentimos=0), transaccion(2)]
    )
    importaciones, almacen, subida = con_subida(malo)

    validar(importaciones, almacen, etag_de(subida))

    importacion = importaciones.obtener(USUARIO, ID)
    assert importacion.estado.value == "BORRADOR"
    assert importacion.resumen.recuento.transacciones == 1
    assert importacion.resumen.descartes["transacciones"].motivos == ("datos-no-validos",)
    assert "SECRETO" not in repr(importacion)


def test_una_subida_demasiado_grande_se_rechaza() -> None:
    importaciones, almacen, subida = con_subida()
    almacen.subida_demasiado_grande = True

    validar(importaciones, almacen, etag_de(subida))

    assert importaciones.obtener(USUARIO, ID).estado is estado().RECHAZADA
    assert "subida" in almacen.borrados


def test_un_etag_distinto_con_otra_validacion_en_curso_no_entra() -> None:
    importaciones, almacen, subida = con_subida()
    importaciones.etags[(USUARIO, ID)] = "otro"
    importaciones.items[(USUARIO, ID)] = importaciones.obtener(USUARIO, ID).validando()

    validar(importaciones, almacen, etag_de(subida))

    assert importaciones.obtener(USUARIO, ID).estado is estado().VALIDANDO
    assert almacen.lecturas == []  # ni siquiera leyó el archivo
    assert almacen.partes_importadas == {}


def test_una_notificacion_repetida_tras_terminar_no_hace_nada() -> None:
    importaciones, almacen, subida = con_subida()
    validar(importaciones, almacen, etag_de(subida))
    escrituras = importaciones.escrituras
    almacen.lecturas.clear()
    almacen.subidas[(USUARIO, ID)] = subida  # S3 entrega el evento otra vez

    validar(importaciones, almacen, etag_de(subida))

    assert importaciones.escrituras == escrituras
    assert almacen.lecturas == []


def test_una_importacion_que_no_existe_se_ignora() -> None:
    almacen = AlmacenEnMemoria()
    almacen.subidas[(USUARIO, ID)] = zip_de(archivo())

    validar(ImportacionesEnMemoria(), almacen, etag_de(almacen.subidas[(USUARIO, ID)]))

    assert almacen.partes_importadas == {}


# --- ConfirmarImportacion ---------------------------------------------------------------------


def en_borrador() -> Any:
    importaciones, almacen, subida = con_subida()
    validar(importaciones, almacen, etag_de(subida))
    return importaciones


def con_todos_los_resultados(importaciones: Any) -> None:
    for contexto in PARTES:
        if contexto == "transacciones":
            valores = {"pedidas": 1, "ya_pedidas": 0}
        else:
            valores = {"nuevas": 1, "ya_existian": 0, "no_importadas": 0}
        importaciones.items[(USUARIO, ID)] = con_resultado(
            importaciones.obtener(USUARIO, ID), contexto, **valores
        )


def confirmar(importaciones: Any, ahora: Any = AHORA) -> Any:
    caso = aplicacion("confirmar_importacion").ConfirmarImportacion(
        importaciones, RelojFalso(ahora)
    )
    return caso.ejecutar(USUARIO, ID)


def test_confirmar_un_borrador_lo_pasa_a_confirmada() -> None:
    importaciones = en_borrador()
    ahora = AHORA + timedelta(minutes=5)

    resultado = confirmar(importaciones, ahora)

    assert resultado.estado is estado().CONFIRMADA
    assert importaciones.obtener(USUARIO, ID).estado is estado().CONFIRMADA
    assert importaciones.obtener(USUARIO, ID).confirmada_en == ahora


def test_confirmar_dos_veces_es_naturalmente_idempotente_y_no_escribe_otra_vez() -> None:
    importaciones = en_borrador()
    confirmar(importaciones)
    escrituras = importaciones.escrituras

    segunda = confirmar(importaciones)

    assert segunda.estado is estado().CONFIRMADA
    assert importaciones.escrituras == escrituras


def test_confirmar_una_completada_devuelve_su_estado_sin_escribir() -> None:
    importaciones = en_borrador()
    confirmar(importaciones)
    con_todos_los_resultados(importaciones)
    importaciones.items[(USUARIO, ID)] = importaciones.obtener(USUARIO, ID).completar()
    escrituras = importaciones.escrituras

    resultado = confirmar(importaciones)

    assert resultado.estado is estado().COMPLETADA
    assert importaciones.escrituras == escrituras


def test_confirmar_pasadas_las_12_horas_es_un_conflicto() -> None:
    importaciones = en_borrador()

    with pytest.raises(dominio("errores").ImportacionNoConfirmable):
        confirmar(importaciones, AHORA + timedelta(hours=12, minutes=1))

    assert importaciones.obtener(USUARIO, ID).estado is estado().BORRADOR


@pytest.mark.parametrize("llegar", ["esperando", "validando", "rechazada"])
def test_confirmar_una_importacion_que_no_esta_en_borrador_es_un_conflicto(llegar: str) -> None:
    importaciones = ImportacionesEnMemoria()
    aplicacion("pedir_url_de_subida").PedirUrlDeSubida(
        importaciones, AlmacenEnMemoria(), RelojFalso(AHORA)
    ).ejecutar(USUARIO, ID)
    actual: Any = importaciones.obtener(USUARIO, ID)
    assert actual is not None
    if llegar == "validando":
        actual = actual.validando()
    if llegar == "rechazada":
        actual = actual.validando().rechazar("estructura-no-valida")
    importaciones.items[(USUARIO, ID)] = actual

    with pytest.raises(dominio("errores").ImportacionNoConfirmable):
        confirmar(importaciones)


def test_confirmar_una_que_no_existe() -> None:
    with pytest.raises(dominio("errores").ImportacionNoEncontrada):
        confirmar(ImportacionesEnMemoria())


def test_si_otra_peticion_confirma_justo_antes_no_es_un_error() -> None:
    """Dos dispositivos (o un reintento) confirman a la vez: gana uno y el otro ve CONFIRMADA."""
    importaciones = en_borrador()
    confirmada = importaciones.obtener(USUARIO, ID).confirmar(AHORA)
    leidas = iter([importaciones.obtener(USUARIO, ID), confirmada])
    original = importaciones.obtener

    def obtener(usuario_id: str, id_: str) -> Any:
        if (usuario_id, id_) == (USUARIO, ID):
            return next(leidas, confirmada)
        return original(usuario_id, id_)

    importaciones.obtener = obtener
    importaciones.perder_la_carrera = True  # la escritura condicional de esta petición pierde

    assert confirmar(importaciones).estado is estado().CONFIRMADA


# --- PedirTransaccionesImportadas -------------------------------------------------------------


def confirmada_con_transacciones(n: int) -> tuple[Any, AlmacenEnMemoria]:
    datos = archivo(transacciones=[transaccion(i, nota=f"nota {i}") for i in range(1, n + 1)])
    importaciones, almacen, subida = con_subida(datos)
    validar(importaciones, almacen, etag_de(subida))
    confirmar(importaciones)
    return importaciones, almacen


def pedir_transacciones(
    importaciones: Any,
    almacen: AlmacenEnMemoria,
    solicitudes: SolicitudesEnMemoria,
    pausas: list[float],
) -> Any:
    caso = aplicacion("pedir_transacciones_importadas").PedirTransaccionesImportadas(
        importaciones, solicitudes, almacen, RelojFalso(AHORA), pausas.append
    )
    return caso.ejecutar(USUARIO, ID)


def test_escribe_una_solicitud_por_transaccion_con_sus_datos_originales() -> None:
    importaciones, almacen = confirmada_con_transacciones(3)
    solicitudes = SolicitudesEnMemoria()

    resultado = pedir_transacciones(importaciones, almacen, solicitudes, [])

    assert (resultado.pedidas, resultado.ya_pedidas) == (3, 0)
    assert len(solicitudes.solicitudes) == 3
    solicitud = solicitudes.solicitudes[(USUARIO, uuid_n(2))]
    assert solicitud["nota"] == "nota 2"
    assert solicitud["origen"] == "MANUAL" and "origenId" not in solicitud
    assert solicitud["importeCentimos"] == 1250
    assert solicitudes.importaciones[(USUARIO, uuid_n(2))] == ID


def test_la_que_ya_se_pidio_en_otra_importacion_cuenta_ya_pedidas() -> None:
    importaciones, almacen = confirmada_con_transacciones(3)
    solicitudes = SolicitudesEnMemoria()
    solicitudes.solicitudes[(USUARIO, uuid_n(1))] = {"id": uuid_n(1)}
    solicitudes.importaciones[(USUARIO, uuid_n(1))] = OTRO_ID

    resultado = pedir_transacciones(importaciones, almacen, solicitudes, [])

    assert (resultado.pedidas, resultado.ya_pedidas) == (2, 1)


def test_un_reintento_de_la_misma_importacion_cuenta_como_pedida() -> None:
    importaciones, almacen = confirmada_con_transacciones(3)
    solicitudes = SolicitudesEnMemoria()
    pedir_transacciones(importaciones, almacen, solicitudes, [])

    resultado = pedir_transacciones(importaciones, almacen, solicitudes, [])

    assert (resultado.pedidas, resultado.ya_pedidas) == (3, 0)
    assert len(solicitudes.solicitudes) == 3  # sin duplicar


def test_el_ritmo_es_de_diez_por_segundo_sin_dormir_de_verdad() -> None:
    importaciones, almacen = confirmada_con_transacciones(25)
    pausas: list[float] = []

    pedir_transacciones(importaciones, almacen, SolicitudesEnMemoria(), pausas)

    assert 24 <= len(pausas) <= 25
    assert all(abs(pausa - 0.1) < 1e-9 for pausa in pausas)


def test_guarda_el_resultado_una_sola_vez_aunque_el_evento_llegue_dos_veces() -> None:
    importaciones, almacen = confirmada_con_transacciones(3)
    solicitudes = SolicitudesEnMemoria()
    pedir_transacciones(importaciones, almacen, solicitudes, [])
    primero = importaciones.obtener(USUARIO, ID).resultados["transacciones"]

    pedir_transacciones(importaciones, almacen, solicitudes, [])

    assert importaciones.obtener(USUARIO, ID).resultados["transacciones"] == primero


def test_una_importacion_sin_transacciones_guarda_un_resultado_vacio() -> None:
    importaciones, almacen = confirmada_con_transacciones(0)

    resultado = pedir_transacciones(importaciones, almacen, SolicitudesEnMemoria(), [])

    assert (resultado.pedidas, resultado.ya_pedidas) == (0, 0)
    assert "transacciones" in importaciones.obtener(USUARIO, ID).resultados


# --- RecogerResultado y CompletarSiProcede ----------------------------------------------------


def resultado_json(**cambios: Any) -> bytes:
    base = {"formatVersion": 1, "nuevas": 2, "yaExistian": 1, "noImportadas": 0, "motivos": []}
    return json.dumps(base | cambios).encode("utf-8")


def recoger(importaciones: Any, almacen: AlmacenEnMemoria, contexto: str) -> None:
    aplicacion("recoger_resultado").RecogerResultado(importaciones, almacen).ejecutar(
        USUARIO, ID, contexto
    )


def completar(importaciones: Any, almacen: AlmacenEnMemoria) -> None:
    aplicacion("completar_si_procede").CompletarSiProcede(importaciones, almacen).ejecutar(
        USUARIO, ID
    )


def confirmada_con_partes() -> tuple[Any, AlmacenEnMemoria]:
    importaciones, almacen, subida = con_subida()
    validar(importaciones, almacen, etag_de(subida))
    confirmar(importaciones)
    return importaciones, almacen


def test_recoger_guarda_el_resultado_de_la_parte() -> None:
    importaciones, almacen = confirmada_con_partes()
    almacen.resultados[(USUARIO, ID, "plantillas")] = resultado_json(motivos=["limite-alcanzado"])

    recoger(importaciones, almacen, "plantillas")

    guardado = importaciones.obtener(USUARIO, ID).resultados["plantillas"]
    assert (guardado.nuevas, guardado.ya_existian, guardado.no_importadas) == (2, 1, 0)
    assert list(guardado.motivos) == ["limite-alcanzado"]


def test_un_resultado_repetido_no_cambia_el_primero() -> None:
    importaciones, almacen = confirmada_con_partes()
    almacen.resultados[(USUARIO, ID, "plantillas")] = resultado_json(nuevas=2)
    recoger(importaciones, almacen, "plantillas")
    almacen.resultados[(USUARIO, ID, "plantillas")] = resultado_json(nuevas=99)

    recoger(importaciones, almacen, "plantillas")

    assert importaciones.obtener(USUARIO, ID).resultados["plantillas"].nuevas == 2


def test_con_3_de_4_resultados_no_completa_ni_borra_nada() -> None:
    importaciones, almacen = confirmada_con_partes()
    for contexto in ("plantillas", "presupuestos", "recurrentes"):
        almacen.resultados[(USUARIO, ID, contexto)] = resultado_json()
        recoger(importaciones, almacen, contexto)

    completar(importaciones, almacen)

    assert importaciones.obtener(USUARIO, ID).estado is estado().CONFIRMADA
    assert len(almacen.partes_importadas) == 4


def test_con_los_4_resultados_completa_y_borra_las_partes_importadas() -> None:
    importaciones, almacen = confirmada_con_partes()
    for contexto in ("plantillas", "presupuestos", "recurrentes"):
        almacen.resultados[(USUARIO, ID, contexto)] = resultado_json()
        recoger(importaciones, almacen, contexto)
    importaciones.items[(USUARIO, ID)] = con_resultado(
        importaciones.obtener(USUARIO, ID), "transacciones", pedidas=6, ya_pedidas=0
    )

    completar(importaciones, almacen)

    assert importaciones.obtener(USUARIO, ID).estado is estado().COMPLETADA
    assert almacen.partes_importadas == {}


def test_completar_dos_veces_no_es_un_error() -> None:
    importaciones, almacen = confirmada_con_partes()
    con_todos_los_resultados(importaciones)
    completar(importaciones, almacen)

    completar(importaciones, almacen)

    assert importaciones.obtener(USUARIO, ID).estado is estado().COMPLETADA
