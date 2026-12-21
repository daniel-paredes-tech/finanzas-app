"""Exportar e importar las plantillas en formato portable (mejora 05, plan 12.1; ADR 0036).

Interfaz que fijan estos tests (módulos de `contextos.plantillas.aplicacion`):
- `exportar_plantillas.ExportarPlantillas(repositorio, almacen)`; `.ejecutar(usuario_id,
  id_exportacion)` escribe `{"formatVersion": 1, "plantillas": [...]}` (también vacío) con
  `almacen.escribir_parte_exportada`. Sin `usos`, `version` ni fechas técnicas.
- `importar_plantillas.ImportarPlantillas(repositorio, almacen, reloj)`; `.ejecutar(usuario_id,
  id_importacion)` lee `almacen.leer_parte_importada`, crea con el mismo id (`version` 1,
  `creado_en` = ahora), gana lo existente, y escribe el resultado con `almacen.escribir_resultado`
  (`ResultadoDeParte` del contrato). Límite de 30 por persona. Repetirlo no cambia nada.
El almacén es `tests/unit/portabilidad/almacen_de_contexto.py`.
"""

from typing import Any

import pytest

from contextos.plantillas.dominio.plantilla import Plantilla
from tests.unit.plantillas.aplicacion.fabricas import INICIO, USUARIO, datos, id_numero
from tests.unit.plantillas.repositorio_en_memoria import RepositorioEnMemoria
from tests.unit.portabilidad.almacen_de_contexto import AlmacenDeParteEnMemoria
from tests.unit.portabilidad.bateria import plantilla as plantilla_json
from tests.unit.portabilidad.bateria import sin, uuid_n
from tests.unit.portabilidad.fabricas import AHORA, ID, modulo
from tests.unit.portabilidad.falsos import RelojFalso


def exportar(repositorio: RepositorioEnMemoria, almacen: AlmacenDeParteEnMemoria) -> None:
    caso = modulo("contextos.plantillas.aplicacion.exportar_plantillas").ExportarPlantillas
    caso(repositorio, almacen).ejecutar(USUARIO, ID)


def importar(repositorio: RepositorioEnMemoria, almacen: AlmacenDeParteEnMemoria) -> None:
    caso = modulo("contextos.plantillas.aplicacion.importar_plantillas").ImportarPlantillas
    caso(repositorio, almacen, RelojFalso(AHORA)).ejecutar(USUARIO, ID)


def con_plantillas(n: int) -> RepositorioEnMemoria:
    repositorio = RepositorioEnMemoria()
    for i in range(n):
        repositorio.crear(USUARIO, Plantilla.crear(id_numero(i + 1), datos(), INICIO))
    return repositorio


# --- Exportar ---------------------------------------------------------------------------------


def test_exporta_la_plantilla_en_formato_portable_sin_campos_tecnicos() -> None:
    repositorio = RepositorioEnMemoria()
    repositorio.crear(USUARIO, Plantilla.crear(uuid_n(1001), datos(), INICIO))
    almacen = AlmacenDeParteEnMemoria()

    exportar(repositorio, almacen)

    assert almacen.parte_exportada(USUARIO, ID) == {
        "formatVersion": 1,
        "plantillas": [
            {
                "id": uuid_n(1001),
                "nombre": "Café",
                "tipo": "GASTO",
                "categoria": "RESTAURANTES",
                "etiquetas": ["desayuno"],
                "orden": 0,
                "importeCentimos": 150,
                "metodoPago": "TARJETA",
                "naturalezaGasto": "VARIABLE",
            }
        ],
    }


def test_una_plantilla_sin_importe_ni_metodo_no_los_lleva() -> None:
    repositorio = RepositorioEnMemoria()
    sin_importe = datos(importe_centimos=None, metodo_pago=None)
    repositorio.crear(USUARIO, Plantilla.crear(uuid_n(1001), sin_importe, INICIO))
    almacen = AlmacenDeParteEnMemoria()

    exportar(repositorio, almacen)

    exportada = almacen.parte_exportada(USUARIO, ID)["plantillas"][0]
    assert "importeCentimos" not in exportada and "metodoPago" not in exportada


def test_sin_plantillas_escribe_la_parte_vacia() -> None:
    almacen = AlmacenDeParteEnMemoria()

    exportar(RepositorioEnMemoria(), almacen)

    assert almacen.parte_exportada(USUARIO, ID) == {"formatVersion": 1, "plantillas": []}


def test_solo_exporta_las_de_esa_persona() -> None:
    repositorio = con_plantillas(2)
    repositorio.crear("otra-persona", Plantilla.crear(uuid_n(1009), datos(), INICIO))
    almacen = AlmacenDeParteEnMemoria()

    exportar(repositorio, almacen)

    assert len(almacen.parte_exportada(USUARIO, ID)["plantillas"]) == 2


# --- Importar ---------------------------------------------------------------------------------


def resultado(almacen: AlmacenDeParteEnMemoria) -> dict[str, Any]:
    return almacen.resultado(USUARIO, ID)


def test_crea_las_plantillas_nuevas_con_su_id_version_1_y_la_fecha_de_la_importacion() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [plantilla_json(1)])

    importar(repositorio, almacen)

    creada = repositorio.obtener(USUARIO, uuid_n(1001))
    assert creada is not None
    assert (creada.version, creada.creado_en, creada.actualizado_en) == (1, AHORA, AHORA)
    assert creada.datos.nombre == "Café"
    assert creada.datos.importe is not None and creada.datos.importe.centimos == 150
    assert resultado(almacen) == {
        "formatVersion": 1,
        "nuevas": 1,
        "yaExistian": 0,
        "noImportadas": 0,
        "motivos": [],
    }


def test_una_plantilla_sin_importe_ni_metodo_se_importa() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    sin_opcionales = sin(plantilla_json(1), "importeCentimos", "metodoPago")
    almacen.poner_parte(USUARIO, ID, "plantillas", [sin_opcionales])

    importar(repositorio, almacen)

    creada = repositorio.obtener(USUARIO, uuid_n(1001))
    assert creada is not None and creada.datos.importe is None and creada.datos.metodo_pago is None


def test_si_ya_existe_una_con_ese_id_gana_la_de_la_cuenta() -> None:
    repositorio = RepositorioEnMemoria()
    existente = Plantilla.crear(uuid_n(1001), datos(nombre="La mía"), INICIO)
    repositorio.crear(USUARIO, existente)
    almacen = AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [plantilla_json(1, nombre="La del archivo")])

    importar(repositorio, almacen)

    assert repositorio.obtener(USUARIO, uuid_n(1001)) == existente
    assert (resultado(almacen)["nuevas"], resultado(almacen)["yaExistian"]) == (0, 1)


def test_un_dato_que_el_dominio_no_acepta_cuenta_como_no_importado_sin_valores() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    mala = plantilla_json(1, nombre="a\u202eb")  # bidi: lo prohíbe el dominio
    almacen.poner_parte(USUARIO, ID, "plantillas", [mala, plantilla_json(2)])

    importar(repositorio, almacen)

    assert repositorio.obtener(USUARIO, uuid_n(1001)) is None
    assert repositorio.obtener(USUARIO, uuid_n(1002)) is not None
    assert resultado(almacen)["noImportadas"] == 1
    assert resultado(almacen)["motivos"] == ["datos-no-validos"]


def test_el_limite_de_30_corta_las_que_sobran() -> None:
    """Con 25 en la cuenta y 10 en el archivo: se crean 5 y 5 quedan fuera."""
    repositorio = con_plantillas(25)
    almacen = AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [plantilla_json(n) for n in range(1, 11)])

    importar(repositorio, almacen)

    assert len(repositorio.listar(USUARIO, limite=100)) == 30
    assert (resultado(almacen)["nuevas"], resultado(almacen)["noImportadas"]) == (5, 5)
    assert resultado(almacen)["motivos"] == ["limite-alcanzado"]


def test_las_que_ya_existian_no_cuentan_para_el_limite() -> None:
    repositorio = con_plantillas(29)
    repositorio.crear(USUARIO, Plantilla.crear(uuid_n(1001), datos(), INICIO))  # la 30.ª
    almacen = AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [plantilla_json(1), plantilla_json(2)])

    importar(repositorio, almacen)

    # La primera ya estaba (no es un exceso); la segunda no cabe.
    assert (resultado(almacen)["yaExistian"], resultado(almacen)["noImportadas"]) == (1, 1)
    assert resultado(almacen)["motivos"] == ["limite-alcanzado"]


def test_importar_dos_veces_no_duplica_ni_cambia_el_primer_resultado() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [plantilla_json(1), plantilla_json(2)])
    importar(repositorio, almacen)
    primero = resultado(almacen)

    importar(repositorio, almacen)

    assert len(repositorio.listar(USUARIO, limite=100)) == 2
    assert resultado(almacen) == primero  # nuevas = 2: el primero gana


def test_sin_parte_importada_deja_un_resultado_con_el_motivo_y_no_falla() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()

    importar(repositorio, almacen)

    assert resultado(almacen) == {
        "formatVersion": 1,
        "nuevas": 0,
        "yaExistian": 0,
        "noImportadas": 0,
        "motivos": ["parte-no-encontrada"],
    }


def test_una_parte_vacia_deja_un_resultado_a_cero() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [])

    importar(repositorio, almacen)

    assert resultado(almacen)["nuevas"] == 0 and resultado(almacen)["motivos"] == []


def test_importa_en_la_cuenta_de_quien_lo_pide_y_no_en_otra() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [plantilla_json(1)])

    importar(repositorio, almacen)

    assert repositorio.listar("otra-persona", limite=10) == []


@pytest.mark.parametrize("id_", [123, None, "AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE"])
def test_un_id_que_no_es_un_uuid_en_texto_no_se_importa(id_: object) -> None:
    """Sin str(): str(None) daría "None" y str(123) "123" (plan 18.7)."""
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "plantillas", [plantilla_json(1) | {"id": id_}])

    importar(repositorio, almacen)

    assert resultado(almacen)["noImportadas"] == 1
    assert resultado(almacen)["motivos"] == ["datos-no-validos"]
