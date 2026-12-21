"""Contratos de la mejora 05 (plan 12.3; ADR 0036): los dos eventos nuevos, `TransaccionSolicitada`
ampliado, el archivo de portabilidad (`contratos/portabilidad/archivo.v1.json`), las partes que
escribe cada contexto y los esquemas nuevos de `openapi.yaml`.

Lo que ya existe en `contratos/` se prueba entero desde hoy (pasa). Lo que depende del código nuevo
(el validador a mano, el montaje, las partes de cada contexto, las listas copiadas) falla hasta que
exista.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from tests.unit.portabilidad.bateria import (
    CASOS,
    Caso,
    archivo,
    archivo_completo,
    transaccion,
    uuid_n,
)
from tests.unit.portabilidad.fabricas import modulo

Errores = Callable[[str, Any], list[str]]
RAIZ = Path(__file__).resolve().parents[3]
RUTA_ARCHIVO = RAIZ / "contratos" / "portabilidad" / "archivo.v1.json"
ID_ARCHIVO = "urn:finanzas:portabilidad:archivo:v1"
ID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
ID_PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
PARTES = ["transacciones", "plantillas", "presupuestos", "recurrentes"]


# --- Esquema del archivo ----------------------------------------------------------------------


@pytest.fixture(scope="session")
def esquema_del_archivo() -> dict[str, Any]:
    cargado: dict[str, Any] = json.loads(RUTA_ARCHIVO.read_text(encoding="utf-8"))
    return cargado


@pytest.fixture(scope="session")
def errores_de_archivo(
    esquemas_de_eventos: dict[str, dict[str, Any]], esquema_del_archivo: dict[str, Any]
) -> Errores:
    """(`$defs` o "" para la raíz, instancia) -> errores. Resuelve `comun.v1` de los eventos."""
    recursos = [
        (e["$id"], Resource.from_contents(e, default_specification=DRAFT202012))
        for e in esquemas_de_eventos.values()
    ]
    recursos.append(
        (ID_ARCHIVO, Resource.from_contents(esquema_del_archivo, default_specification=DRAFT202012))
    )
    registro: Registry[Any] = Registry().with_resources(recursos)

    def errores(definicion: str, instancia: Any) -> list[str]:
        raiz = f"{ID_ARCHIVO}#/$defs/{definicion}" if definicion else ID_ARCHIVO
        validador = Draft202012Validator(
            {"$ref": raiz},
            registry=registro,
            format_checker=Draft202012Validator.FORMAT_CHECKER,
        )
        return [e.message for e in validador.iter_errors(instancia)]

    return errores


def test_el_esquema_del_archivo_es_un_2020_12_valido(esquema_del_archivo: dict[str, Any]) -> None:
    Draft202012Validator.check_schema(esquema_del_archivo)
    assert esquema_del_archivo["$id"] == ID_ARCHIVO
    assert RUTA_ARCHIVO.name == "archivo.v1.json"


@pytest.mark.parametrize("caso", [c for c in CASOS if not c.solo_validador], ids=lambda c: c.nombre)
def test_el_esquema_da_el_mismo_veredicto_que_el_validador(
    errores_de_archivo: Errores, caso: Caso
) -> None:
    """La misma batería que `unit/portabilidad/test_validador_archivo.py`."""
    assert (errores_de_archivo("", caso.datos) == []) is caso.valido, caso.nombre


def test_el_esquema_no_puede_expresar_los_casos_marcados_y_el_validador_si() -> None:
    """Los `solo_validador` existen y son pocos: cada regla del validador sin equivalente en el
    esquema está justificada en el contrato (ids únicos, prefijos, caracteres, meses)."""
    marcados = [c for c in CASOS if c.solo_validador]
    assert 10 <= len(marcados) <= 30
    assert all(not c.valido for c in marcados)


# --- Las partes que escribe cada contexto -----------------------------------------------------


@pytest.mark.parametrize(
    ("definicion", "parte"),
    [
        ("ParteTransacciones", {"formatVersion": 1, "transacciones": [transaccion()]}),
        ("PartePlantillas", {"formatVersion": 1, "plantillas": []}),
        ("PartePresupuestos", {"formatVersion": 1, "presupuestos": []}),
        ("ParteRecurrentes", {"formatVersion": 1, "recurrentes": []}),
    ],
)
def test_las_partes_vacias_o_minimas_son_validas(
    errores_de_archivo: Errores, definicion: str, parte: dict[str, Any]
) -> None:
    assert errores_de_archivo(definicion, parte) == []


@pytest.mark.parametrize(
    "parte",
    [
        {"formatVersion": 2, "plantillas": []},
        {"formatVersion": 1},
        {"formatVersion": 1, "plantillas": [], "extra": 1},
        {"formatVersion": 1, "transacciones": []},  # la de otro contexto
    ],
)
def test_una_parte_que_no_cumple_su_contrato_se_rechaza(
    errores_de_archivo: Errores, parte: dict[str, Any]
) -> None:
    assert errores_de_archivo("PartePlantillas", parte)


def test_cada_contexto_escribe_una_parte_valida_contra_su_definicion(
    errores_de_archivo: Errores,
) -> None:
    """Lo que escribe cada caso de uso de exportar, con los fakes de sus tests unitarios."""
    from contextos.plantillas.dominio.plantilla import Plantilla
    from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
    from contextos.presupuestos.dominio.presupuesto import Presupuesto
    from contextos.recurrentes.dominio.recurrente import Recurrente
    from contextos.transacciones.dominio.transaccion import Transaccion
    from tests.unit.plantillas.aplicacion import fabricas as fab_plantillas
    from tests.unit.plantillas.repositorio_en_memoria import RepositorioEnMemoria as Plantillas
    from tests.unit.portabilidad.almacen_de_contexto import AlmacenDeParteEnMemoria
    from tests.unit.portabilidad.falsos import RelojFalso
    from tests.unit.presupuestos import dobles as dob_presupuestos
    from tests.unit.recurrentes import fabricas as fab_recurrentes
    from tests.unit.recurrentes.dobles import RecurrentesEnMemoria
    from tests.unit.transacciones.aplicacion import fabricas as fab_transacciones

    ahora = fab_plantillas.INICIO
    plantillas = Plantillas()
    plantillas.crear("u", Plantilla.crear(uuid_n(1001), fab_plantillas.datos(), ahora))
    presupuestos = dob_presupuestos.RepositorioEnMemoria()
    presupuestos.crear("u", Presupuesto.crear(CategoriaGasto.OCIO, 20000, ahora))
    recurrentes = RecurrentesEnMemoria()
    recurrentes.crear("u", Recurrente.crear(uuid_n(2001), fab_recurrentes.datos(), ahora))
    tx = Transaccion.registrar(uuid_n(1), fab_transacciones.datos(nota="Cena"), ahora)

    class Marcas(dob_presupuestos.MarcasEnMemoria):
        def ultimo_aviso_desde(self, *_: Any) -> None:
            return None

    class Lector:
        def pagina(self, usuario_id: str, *, limite: int, despues_de: Any) -> tuple[Any, Any]:
            return [tx], None

    reloj = RelojFalso(ahora)
    almacenes = {c: AlmacenDeParteEnMemoria() for c in PARTES}
    ejecuciones = [
        (
            "plantillas",
            "contextos.plantillas.aplicacion.exportar_plantillas",
            "ExportarPlantillas",
            (plantillas, almacenes["plantillas"]),
        ),
        (
            "presupuestos",
            "contextos.presupuestos.aplicacion.exportar_presupuestos",
            "ExportarPresupuestos",
            (presupuestos, Marcas(), almacenes["presupuestos"], reloj),
        ),
        (
            "recurrentes",
            "contextos.recurrentes.aplicacion.exportar_recurrentes",
            "ExportarRecurrentes",
            (recurrentes, almacenes["recurrentes"]),
        ),
        (
            "transacciones",
            "contextos.transacciones.aplicacion.exportar_transacciones",
            "ExportarTransacciones",
            (Lector(), almacenes["transacciones"], lambda _: None),
        ),
    ]
    for contexto, ruta, clase, argumentos in ejecuciones:
        getattr(modulo(ruta), clase)(*argumentos).ejecutar("u", ID)
        parte = almacenes[contexto].parte_exportada("u", ID)
        definicion = f"Parte{contexto.capitalize()}"
        assert errores_de_archivo(definicion, parte) == [], contexto


@pytest.mark.parametrize(
    "resultado",
    [
        {"formatVersion": 1, "nuevas": 2, "yaExistian": 1, "noImportadas": 0, "motivos": []},
        {
            "formatVersion": 1,
            "nuevas": 0,
            "yaExistian": 0,
            "noImportadas": 5,
            "motivos": ["limite-alcanzado", "datos-no-validos"],
        },
        {
            "formatVersion": 1,
            "nuevas": 0,
            "yaExistian": 0,
            "noImportadas": 0,
            "motivos": ["parte-no-encontrada"],
        },
    ],
)
def test_resultado_de_parte_valido(errores_de_archivo: Errores, resultado: dict[str, Any]) -> None:
    assert errores_de_archivo("ResultadoDeParte", resultado) == []


@pytest.mark.parametrize(
    "resultado",
    [
        {"formatVersion": 1, "nuevas": -1, "yaExistian": 0, "noImportadas": 0, "motivos": []},
        {"formatVersion": 1, "nuevas": 0, "yaExistian": 0, "noImportadas": 0, "motivos": ["raro"]},
        {"formatVersion": 1, "nuevas": 0, "yaExistian": 0, "noImportadas": 0, "motivos": ["a"] * 2},
        {"formatVersion": 1, "nuevas": 0, "yaExistian": 0, "noImportadas": 0},
        {
            "formatVersion": 1,
            "nuevas": 0,
            "yaExistian": 0,
            "noImportadas": 0,
            "motivos": [],
            "x": 1,
        },
    ],
)
def test_resultado_de_parte_no_valido(errores_de_archivo: Errores, resultado: Any) -> None:
    assert errores_de_archivo("ResultadoDeParte", resultado)


# --- El montaje contra el esquema -------------------------------------------------------------


def test_el_datos_json_que_monta_el_dominio_valida_contra_el_esquema(
    errores_de_archivo: Errores,
) -> None:
    import io
    import zipfile
    from datetime import UTC, datetime

    entrada = archivo_completo()
    partes = {c: {"formatVersion": 1, c: entrada[c]} for c in PARTES}

    contenido = modulo("contextos.portabilidad.dominio.montaje").montar_zip(
        partes, datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    )

    with zipfile.ZipFile(io.BytesIO(contenido)) as zf:
        datos = json.loads(zf.read("datos.json"))
    assert errores_de_archivo("", datos) == []
    # ida y vuelta: el montaje no pierde nada
    assert datos["transacciones"] and len(datos["transacciones"]) == len(entrada["transacciones"])


def test_el_archivo_no_lleva_el_sub_ni_el_usuario_en_ningun_byte() -> None:
    import io
    import zipfile
    from datetime import UTC, datetime

    entrada = archivo_completo()
    partes = {c: {"formatVersion": 1, c: entrada[c]} for c in PARTES}

    contenido = modulo("contextos.portabilidad.dominio.montaje").montar_zip(
        partes, datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    )

    with zipfile.ZipFile(io.BytesIO(contenido)) as zf:
        for nombre in zf.namelist():
            assert USUARIO.encode() not in zf.read(nombre)
    assert USUARIO.encode() not in contenido


def test_las_categorias_del_csv_de_portabilidad_son_las_de_importacion() -> None:
    """Las etiquetas de las categorías se copian al dominio de portabilidad (como importacion
    las copió de transacciones); este test las mantiene iguales."""
    from contextos.importacion.dominio import categorias as importacion

    propias = modulo("contextos.portabilidad.dominio.categorias")

    assert dict(propias.CATEGORIAS_GASTO) == dict(importacion.CATEGORIAS_GASTO)
    assert dict(propias.CATEGORIAS_INGRESO) == dict(importacion.CATEGORIAS_INGRESO)


# --- Los eventos nuevos -----------------------------------------------------------------------


def envoltura(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "version": 1,
        "idEvento": "c4ca4238a0b923820dcc509a6f75849b",
        "ocurridoEn": "2026-12-20T10:00:00Z",
        "correlationId": "JZ3K6hgYIAMEJ8g=",
        "usuarioId": USUARIO,
    }
    return base | cambios


def evento(
    nombre: str, detail: dict[str, Any], source: str = "finanzas.portabilidad"
) -> dict[str, Any]:
    return {
        "version": "0",
        "id": "53dc4d37-cffa-4f76-80c9-8b7d4a4d2eaa",
        "detail-type": nombre,
        "source": source,
        "account": "000000000000",
        "time": "2026-12-20T10:00:01Z",
        "region": "eu-south-2",
        "resources": [],
        "detail": detail,
    }


def exportacion_solicitada(**cambios: Any) -> dict[str, Any]:
    cuerpo = {"id": ID, "formatVersion": 1, "partes": PARTES} | cambios
    return evento("ExportacionSolicitada", envoltura(exportacion=cuerpo))


def importacion_confirmada(**cambios: Any) -> dict[str, Any]:
    cuerpo = {"id": ID, "formatVersion": 1, "partes": PARTES} | cambios
    return evento("ImportacionConfirmada", envoltura(importacion=cuerpo))


@pytest.mark.parametrize(
    ("nombre", "construir", "clave"),
    [
        ("ExportacionSolicitada.v1", exportacion_solicitada, "exportacion"),
        ("ImportacionConfirmada.v1", importacion_confirmada, "importacion"),
    ],
)
def test_los_eventos_nuevos_validan_y_estan_cerrados(
    errores_de_evento: Errores, nombre: str, construir: Callable[..., Any], clave: str
) -> None:
    assert errores_de_evento(nombre, construir()) == []
    assert errores_de_evento(nombre, construir(partes=["plantillas"])) == []
    assert errores_de_evento(nombre, construir(formatVersion=2)) == []  # la v1 admite versiones
    for malo in (
        construir(id="no-es-uuid"),
        construir(partes=[]),
        construir(partes=["tickets"]),
        construir(partes=["plantillas", "plantillas"]),
        construir(formatVersion=0),
        construir(importes=[1]),  # un campo de más en el cuerpo: ningún dato financiero viaja
    ):
        assert errores_de_evento(nombre, malo), malo
    con_extra = construir()
    con_extra["detail"]["nota"] = "dato financiero"
    assert errores_de_evento(nombre, con_extra)  # unevaluatedProperties
    otro_source = construir()
    otro_source["source"] = "finanzas.transacciones"
    assert errores_de_evento(nombre, otro_source)
    sin_clave = construir()
    del sin_clave["detail"][clave]
    assert errores_de_evento(nombre, sin_clave)


def test_los_dos_eventos_nuevos_no_admiten_otra_version() -> None:
    for nombre in ("ExportacionSolicitada.v1", "ImportacionConfirmada.v1"):
        ruta = RAIZ / "contratos" / "eventos" / f"{nombre}.json"
        esquema = json.loads(ruta.read_text(encoding="utf-8"))
        assert esquema["properties"]["detail"]["properties"]["version"] == {"const": 1}
        assert esquema["properties"]["detail"]["unevaluatedProperties"] is False


# --- TransaccionSolicitada ampliado -----------------------------------------------------------


def solicitud(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "fecha": "2026-11-28",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "OTROS_GASTOS",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": [],
        "origen": "MANUAL",
        "nota": "Cena",
    }
    return base | cambios


def solicitada(sol: dict[str, Any], source: str = "finanzas.portabilidad") -> dict[str, Any]:
    return evento("TransaccionSolicitada", envoltura(solicitud=sol), source)


def test_portabilidad_puede_pedir_una_manual_sin_origen_id(errores_de_evento: Errores) -> None:
    assert errores_de_evento("TransaccionSolicitada.v1", solicitada(solicitud())) == []


@pytest.mark.parametrize(
    "sol",
    [
        solicitud(origen="PLANTILLA", origenId=ID_PLANTILLA),
        solicitud(origen="TICKET", origenId=ID),
        solicitud(origen="RECURRENTE", id=f"REC-{ID_PLANTILLA}-2026-12", origenId=ID_PLANTILLA),
        solicitud(origen="IMPORTACION", id="IMP-" + "0f" * 32, origenId=ID_PLANTILLA),
    ],
)
def test_portabilidad_pide_cualquier_origen_con_su_origen_id(
    errores_de_evento: Errores, sol: dict[str, Any]
) -> None:
    assert errores_de_evento("TransaccionSolicitada.v1", solicitada(sol)) == []


@pytest.mark.parametrize(
    "sol",
    [
        solicitud(origenId=ID_PLANTILLA),  # MANUAL no lleva origenId
        solicitud(origen="PLANTILLA"),  # los demás sí lo llevan
        solicitud(origen="OTRO"),
    ],
)
def test_portabilidad_con_un_origen_mal_formado_no_valida(
    errores_de_evento: Errores, sol: dict[str, Any]
) -> None:
    assert errores_de_evento("TransaccionSolicitada.v1", solicitada(sol))


@pytest.mark.parametrize("source", ["finanzas.importacion", "finanzas.recurrentes"])
def test_importacion_y_recurrentes_siguen_sin_poder_pedir_una_manual(
    errores_de_evento: Errores, source: str
) -> None:
    assert errores_de_evento("TransaccionSolicitada.v1", solicitada(solicitud(), source=source))


def test_los_ejemplos_de_siempre_siguen_validando(errores_de_evento: Errores) -> None:
    de_importacion = solicitud(origen="IMPORTACION", id="IMP-" + "0f" * 32, origenId=ID_PLANTILLA)
    de_recurrentes = solicitud(
        origen="RECURRENTE", id=f"REC-{ID_PLANTILLA}-2026-12", origenId=ID_PLANTILLA
    )

    nombre = "TransaccionSolicitada.v1"
    assert errores_de_evento(nombre, solicitada(de_importacion, "finanzas.importacion")) == []
    assert errores_de_evento(nombre, solicitada(de_recurrentes, "finanzas.recurrentes")) == []


# --- openapi.yaml: los esquemas nuevos --------------------------------------------------------

EXPORTACION_LISTA: dict[str, Any] = {
    "id": ID,
    "estado": "LISTA",
    "creadaEn": "2026-12-20T10:00:00Z",
    "listaEn": "2026-12-20T10:00:05Z",
    "recuento": {"transacciones": 312, "plantillas": 6, "presupuestos": 4, "recurrentes": 5},
    "tamanoBytes": 20480,
    "urlDescarga": "https://bucket.s3.eu-south-2.amazonaws.com/x?firma=1",
    "urlCaducaEn": "2026-12-20T10:15:05Z",
    "motivoFallo": None,
}


def test_exportacion_preparando_y_lista_validan(errores_de_esquema: Errores) -> None:
    preparando = {
        **EXPORTACION_LISTA,
        "estado": "PREPARANDO",
        "listaEn": None,
        "recuento": None,
        "tamanoBytes": None,
        "urlDescarga": None,
        "urlCaducaEn": None,
    }

    assert errores_de_esquema("Exportacion", EXPORTACION_LISTA) == []
    assert errores_de_esquema("Exportacion", preparando) == []
    for malo in (
        {**EXPORTACION_LISTA, "estado": "RARA"},
        {**EXPORTACION_LISTA, "urlDescarga": "http://sin-tls"},
        {**EXPORTACION_LISTA, "sub": "x"},
        {k: v for k, v in EXPORTACION_LISTA.items() if k != "recuento"},
    ):
        assert errores_de_esquema("Exportacion", malo), malo


def test_url_de_subida_de_portabilidad(errores_de_esquema: Errores) -> None:
    buena = {
        "id": ID,
        "url": "https://bucket.s3.eu-south-2.amazonaws.com/",
        "campos": {"key": f"{USUARIO}/importaciones/{ID}/archivo.subida.zip", "policy": "x"},
        "caducaEn": "2026-12-20T10:05:00Z",
        "tamanoMaximoBytes": 5242880,
    }

    assert errores_de_esquema("UrlDeSubidaDePortabilidad", buena) == []
    assert errores_de_esquema("UrlDeSubidaDePortabilidad", buena | {"tamanoMaximoBytes": 1})


def test_importacion_de_portabilidad_borrador_y_completada(errores_de_esquema: Errores) -> None:
    resumen = {
        "formatVersion": 1,
        "exportadoEn": "2026-12-20T09:00:00Z",
        "recuento": {"transacciones": 3, "plantillas": 1, "presupuestos": 0, "recurrentes": 0},
        "descartes": {
            "transacciones": {"noValidos": 1, "motivos": ["datos-no-validos"]},
            "plantillas": {"noValidos": 0, "motivos": []},
            "presupuestos": {"noValidos": 0, "motivos": []},
            "recurrentes": {"noValidos": 0, "motivos": []},
        },
        "primeraFecha": "2026-10-01",
        "ultimaFecha": None,
    }
    borrador: dict[str, Any] = {
        "id": ID,
        "estado": "BORRADOR",
        "creadaEn": "2026-12-20T10:00:00Z",
        "resumen": resumen,
        "motivoRechazo": None,
        "confirmableHasta": "2026-12-20T22:00:00Z",
        "resultados": None,
    }
    parte = {"nuevas": 1, "yaExistian": 0, "noImportadas": 1, "motivos": ["repetido"]}
    completada: dict[str, Any] = borrador | {
        "estado": "COMPLETADA",
        "confirmableHasta": None,
        "resultados": {
            "transacciones": {
                "pedidas": 3,
                "yaPedidas": 0,
                "noImportadas": 1,
                "motivos": ["datos-no-validos"],
            },
            "plantillas": parte,
            "presupuestos": parte,
            "recurrentes": None,
        },
    }

    assert errores_de_esquema("ImportacionDePortabilidad", borrador) == []
    assert errores_de_esquema("ImportacionDePortabilidad", completada) == []
    assert errores_de_esquema("ImportacionDePortabilidad", borrador | {"estado": "RARA"})
    sin_resultados = {k: v for k, v in completada.items() if k != "resultados"}
    assert errores_de_esquema("ImportacionDePortabilidad", sin_resultados)
    resultados: dict[str, Any] = completada["resultados"]
    sin_motivos = completada | {
        "resultados": resultados
        | {"plantillas": {k: v for k, v in parte.items() if k != "motivos"}}
    }
    assert errores_de_esquema("ImportacionDePortabilidad", sin_motivos)
    raro = completada | {
        "resultados": resultados | {"plantillas": parte | {"motivos": ["SECRETO"]}}
    }
    assert errores_de_esquema("ImportacionDePortabilidad", raro)


def test_los_motivos_de_la_api_son_los_del_dominio(openapi: dict[str, Any]) -> None:
    from contextos.portabilidad.dominio.motivos import MOTIVOS

    enum = openapi["components"]["schemas"]["MotivoDePortabilidad"]["enum"]
    assert set(enum) == MOTIVOS


def test_la_peticion_solo_lleva_el_id(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("PeticionDePortabilidad", {"id": ID}) == []
    assert errores_de_esquema("PeticionDePortabilidad", {"id": ID, "usuario": "x"})
    assert errores_de_esquema("PeticionDePortabilidad", {"id": "no-uuid"})


def test_el_archivo_minimo_y_el_completo_son_los_de_la_bateria() -> None:
    """Guarda de la propia batería: sin esto, un cambio en ella pasaría desapercibido."""
    assert archivo()["formatVersion"] == 1
    assert len(archivo_completo()["transacciones"]) == 6
