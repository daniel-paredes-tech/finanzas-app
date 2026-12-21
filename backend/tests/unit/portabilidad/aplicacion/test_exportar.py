"""Casos de uso de exportar: `PedirExportacion` y `MontarExportacion` (plan 3.1, 3.6 y 12.1).

Interfaz que fijan estos tests (módulos de `contextos.portabilidad.aplicacion`):
- `pedir_exportacion.PedirExportacion(exportaciones, reloj)`; `.ejecutar(usuario_id, id_)` ->
  la `Exportacion` creada (PREPARANDO). Cupo de 3 por día UTC: la 4.ª deja pasar el
  `CupoAgotado` del repositorio; un id repetido, `ExportacionYaExiste` (ambas de `dominio.errores`).
- `montar_exportacion.MontarExportacion(exportaciones, almacen, reloj)`;
  `.ejecutar(usuario_id, id_)` -> None. No hace nada si la exportación no existe o no está
  PREPARANDO, ni si faltan partes. Con todas: monta el ZIP, lo escribe, marca LISTA (con recuento
  y tamaño) y borra las partes. Si una parte no cumple su contrato: FALLIDA con un motivo que
  nombra el contexto. Dos montadoras a la vez no es un error: la que pierde termina sin más.
"""

import io
import json
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from tests.unit.portabilidad.bateria import archivo_completo, plantilla
from tests.unit.portabilidad.fabricas import (
    AHORA,
    ID,
    OTRO_ID,
    OTRO_USUARIO,
    PARTES,
    USUARIO,
    aplicacion,
    dominio,
)
from tests.unit.portabilidad.falsos import (
    AlmacenEnMemoria,
    ExportacionesEnMemoria,
    RelojFalso,
    parte_exportada,
)

# --- PedirExportacion -------------------------------------------------------------------------


def pedir(exportaciones: ExportacionesEnMemoria, ahora: datetime = AHORA, id_: str = ID) -> Any:
    caso = aplicacion("pedir_exportacion").PedirExportacion(exportaciones, RelojFalso(ahora))
    return caso.ejecutar(USUARIO, id_)


def test_pedir_crea_una_exportacion_preparando() -> None:
    exportaciones = ExportacionesEnMemoria()

    creada = pedir(exportaciones)

    assert creada.estado is dominio("exportacion").Estado.PREPARANDO
    assert creada.creada_en == AHORA
    assert exportaciones.obtener(USUARIO, ID) == creada


def test_tres_exportaciones_al_dia_valen_y_la_cuarta_agota_el_cupo() -> None:
    exportaciones = ExportacionesEnMemoria()
    ids = [ID, OTRO_ID, "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f"]
    for id_ in ids:
        pedir(exportaciones, id_=id_)

    with pytest.raises(dominio("errores").CupoAgotado):
        pedir(exportaciones, id_="6e7f8091-2b3c-4d4e-8f50-6b7c8d9e0f1a")


def test_el_cupo_es_del_dia_utc_y_se_renueva_a_medianoche() -> None:
    exportaciones = ExportacionesEnMemoria()
    tarde = datetime(2026, 12, 20, 23, 59, 59, tzinfo=UTC)
    for n in range(3):
        pedir(exportaciones, tarde, id_=f"{n:08x}-0000-4000-8000-000000000000")

    manana = tarde + timedelta(seconds=1)

    assert pedir(exportaciones, manana, id_=OTRO_ID).id == OTRO_ID


def test_el_cupo_es_de_cada_persona() -> None:
    exportaciones = ExportacionesEnMemoria()
    for n in range(3):
        pedir(exportaciones, id_=f"{n:08x}-0000-4000-8000-000000000000")
    caso = aplicacion("pedir_exportacion").PedirExportacion(exportaciones, RelojFalso(AHORA))

    assert caso.ejecutar(OTRO_USUARIO, OTRO_ID).id == OTRO_ID


def test_un_id_repetido_es_un_conflicto_y_no_gasta_cupo() -> None:
    exportaciones = ExportacionesEnMemoria()
    pedir(exportaciones)

    with pytest.raises(dominio("errores").ExportacionYaExiste):
        pedir(exportaciones)

    assert exportaciones.cupos[(USUARIO, AHORA.date())] == 1


# --- MontarExportacion ------------------------------------------------------------------------


def montadora(
    exportaciones: ExportacionesEnMemoria, almacen: AlmacenEnMemoria, ahora: datetime = AHORA
) -> Any:
    return aplicacion("montar_exportacion").MontarExportacion(
        exportaciones, almacen, RelojFalso(ahora)
    )


def poner_partes(almacen: AlmacenEnMemoria, contextos: tuple[str, ...] = PARTES) -> None:
    datos = archivo_completo()
    for contexto in contextos:
        almacen.partes_exportadas[(USUARIO, ID, contexto)] = parte_exportada(
            contexto, datos[contexto]
        )


def preparado(
    contextos: tuple[str, ...] = PARTES,
) -> tuple[ExportacionesEnMemoria, AlmacenEnMemoria]:
    exportaciones = ExportacionesEnMemoria()
    pedir(exportaciones)
    almacen = AlmacenEnMemoria()
    poner_partes(almacen, contextos)
    return exportaciones, almacen


def actual(exportaciones: ExportacionesEnMemoria) -> Any:
    """La exportación guardada; el test falla con claridad si no existe."""
    final = exportaciones.obtener(USUARIO, ID)
    assert final is not None
    return final


def test_con_todas_las_partes_monta_el_zip_y_pasa_a_lista() -> None:
    exportaciones, almacen = preparado()
    ahora = AHORA + timedelta(seconds=7)

    montadora(exportaciones, almacen, ahora).ejecutar(USUARIO, ID)

    final = actual(exportaciones)
    assert final.estado is dominio("exportacion").Estado.LISTA
    assert final.lista_en == ahora
    contenido = almacen.zips[(USUARIO, ID)]
    assert final.tamano_bytes == len(contenido)
    recuento = final.recuento
    assert (
        recuento.transacciones,
        recuento.plantillas,
        recuento.presupuestos,
        recuento.recurrentes,
    ) == (6, 2, 2, 2)
    with zipfile.ZipFile(io.BytesIO(contenido)) as zf:
        assert zf.namelist() == ["LEEME.txt", "datos.json", "transacciones.csv"]
        assert json.loads(zf.read("datos.json"))["exportadoEn"] == "2026-12-20T10:00:00Z"


def test_el_zip_se_monta_con_la_fecha_de_creacion_de_la_exportacion_no_con_la_de_hoy() -> None:
    """Determinista: dos montadoras en momentos distintos escriben los mismos bytes."""
    primera, almacen_1 = preparado()
    segunda, almacen_2 = preparado()

    montadora(primera, almacen_1, AHORA + timedelta(seconds=1)).ejecutar(USUARIO, ID)
    montadora(segunda, almacen_2, AHORA + timedelta(seconds=9)).ejecutar(USUARIO, ID)

    assert almacen_1.zips[(USUARIO, ID)] == almacen_2.zips[(USUARIO, ID)]


def test_borra_las_partes_al_terminar() -> None:
    exportaciones, almacen = preparado()

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    assert almacen.partes_exportadas == {}


def test_si_falta_una_parte_no_hace_nada() -> None:
    exportaciones, almacen = preparado(PARTES[:3])

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    assert almacen.zips == {}
    assert actual(exportaciones).estado is dominio("exportacion").Estado.PREPARANDO
    assert len(almacen.partes_exportadas) == 3  # sin borrar nada
    assert not any(lectura.startswith("parte:") for lectura in almacen.lecturas)


def test_una_parte_desconocida_que_sobra_no_cuenta_ni_se_lee() -> None:
    exportaciones, almacen = preparado(PARTES[:3])
    almacen.partes_exportadas[(USUARIO, ID, "tickets")] = b"{}"

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    assert almacen.zips == {}


def test_si_ya_no_esta_preparando_no_hace_nada_ni_siquiera_leer() -> None:
    exportaciones, almacen = preparado()
    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)
    escrituras = exportaciones.escrituras
    almacen.lecturas.clear()
    poner_partes(almacen)  # una segunda notificación de S3 llega tarde

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    assert exportaciones.escrituras == escrituras
    assert almacen.lecturas == []


def test_una_exportacion_que_no_existe_se_ignora() -> None:
    exportaciones, almacen = ExportacionesEnMemoria(), AlmacenEnMemoria()
    poner_partes(almacen)

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    assert almacen.zips == {}


def test_dos_montadoras_a_la_vez_la_que_pierde_no_falla() -> None:
    exportaciones, almacen = preparado()
    exportaciones.perder_la_carrera = True  # la otra montadora ya marcó LISTA

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)  # no lanza

    assert actual(exportaciones).estado is dominio("exportacion").Estado.PREPARANDO


@pytest.mark.parametrize(
    ("contexto", "contenido"),
    [
        ("plantillas", json.dumps({"formatVersion": 1, "plantillas": {}}).encode()),
        ("transacciones", b"esto no es json"),
        ("presupuestos", json.dumps({"formatVersion": 2, "presupuestos": []}).encode()),
        ("recurrentes", parte_exportada("plantillas", [plantilla(1)])),  # la de otro contexto
    ],
)
def test_una_parte_que_no_cumple_su_contrato_deja_la_exportacion_fallida(
    contexto: str, contenido: bytes
) -> None:
    exportaciones, almacen = preparado()
    almacen.partes_exportadas[(USUARIO, ID, contexto)] = contenido

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    final = actual(exportaciones)
    assert final.estado is dominio("exportacion").Estado.FALLIDA
    assert contexto in final.motivo_fallo
    assert almacen.zips == {}


def test_el_motivo_del_fallo_no_lleva_contenido_de_la_persona() -> None:
    exportaciones, almacen = preparado()
    secreto = json.dumps({"formatVersion": 1, "plantillas": [], "SECRETO-731": 1}).encode()
    almacen.partes_exportadas[(USUARIO, ID, "plantillas")] = secreto

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    assert "SECRETO" not in actual(exportaciones).motivo_fallo


def test_las_partes_vacias_dan_un_zip_valido() -> None:
    exportaciones = ExportacionesEnMemoria()
    pedir(exportaciones)
    almacen = AlmacenEnMemoria()
    for contexto in PARTES:
        almacen.partes_exportadas[(USUARIO, ID, contexto)] = parte_exportada(contexto, [])

    montadora(exportaciones, almacen).ejecutar(USUARIO, ID)

    final = actual(exportaciones)
    assert final.estado is dominio("exportacion").Estado.LISTA
    assert final.recuento.transacciones == 0
