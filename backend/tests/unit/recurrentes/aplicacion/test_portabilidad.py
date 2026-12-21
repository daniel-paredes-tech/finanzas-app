"""Exportar e importar los recurrentes en formato portable (mejora 05, plan 6 R5 y 12.1).

Interfaz que fijan estos tests (módulos de `contextos.recurrentes.aplicacion`):
- `exportar_recurrentes.ExportarRecurrentes(repositorio, almacen)`; `.ejecutar(usuario_id,
  id_exportacion)`. Lleva `ultimoMesGenerado` y `fechaGenerada` juntos o ninguno.
- `importar_recurrentes.ImportarRecurrentes(repositorio, almacen, reloj)`; `.ejecutar(usuario_id,
  id_importacion)`: crea con el mismo id, `version` 1, `creado_en` = ahora y **conserva
  `ultimo_mes_generado` y `ultima_fecha_generada`** (así el ejecutor no repite un mes ya generado).
  Gana lo existente. Límite de 30 por persona.
"""

from datetime import date

import pytest

from compartido.mes import Mes
from contextos.recurrentes.dominio.recurrente import Recurrente
from tests.unit.portabilidad.almacen_de_contexto import AlmacenDeParteEnMemoria
from tests.unit.portabilidad.bateria import recurrente as recurrente_json
from tests.unit.portabilidad.bateria import sin, uuid_n
from tests.unit.portabilidad.fabricas import AHORA, ID, modulo
from tests.unit.portabilidad.falsos import RelojFalso
from tests.unit.recurrentes.dobles import RecurrentesEnMemoria
from tests.unit.recurrentes.fabricas import INICIO, USUARIO, datos, id_numero

DICIEMBRE = Mes(2026, 12)
GENERADO = {"ultimoMesGenerado": "2026-12", "fechaGenerada": "2026-12-01"}


def exportar(repositorio: RecurrentesEnMemoria, almacen: AlmacenDeParteEnMemoria) -> None:
    caso = modulo("contextos.recurrentes.aplicacion.exportar_recurrentes").ExportarRecurrentes
    caso(repositorio, almacen).ejecutar(USUARIO, ID)


def importar(repositorio: RecurrentesEnMemoria, almacen: AlmacenDeParteEnMemoria) -> None:
    caso = modulo("contextos.recurrentes.aplicacion.importar_recurrentes").ImportarRecurrentes
    caso(repositorio, almacen, RelojFalso(AHORA)).ejecutar(USUARIO, ID)


def con_recurrentes(n: int) -> RecurrentesEnMemoria:
    repositorio = RecurrentesEnMemoria()
    for i in range(n):
        repositorio.crear(USUARIO, Recurrente.crear(id_numero(i + 1), datos(), INICIO))
    return repositorio


# --- Exportar ---------------------------------------------------------------------------------


def test_exporta_el_recurrente_sin_marca_ni_campos_tecnicos() -> None:
    repositorio = RecurrentesEnMemoria()
    repositorio.crear(USUARIO, Recurrente.crear(uuid_n(2001), datos(), INICIO))
    almacen = AlmacenDeParteEnMemoria()

    exportar(repositorio, almacen)

    assert almacen.parte_exportada(USUARIO, ID) == {
        "formatVersion": 1,
        "recurrentes": [
            {
                "id": uuid_n(2001),
                "nombre": "Alquiler",
                "tipo": "GASTO",
                "importeCentimos": 80000,
                "moneda": "EUR",
                "categoria": "VIVIENDA",
                "metodoPago": "TRANSFERENCIA",
                "naturalezaGasto": "FIJO",
                "diaDelMes": 1,
                "activo": True,
                "etiquetas": [],
            }
        ],
    }


def test_exporta_el_mes_generado_y_su_fecha_juntos() -> None:
    from dataclasses import replace

    base = Recurrente.crear(uuid_n(2001), datos(), INICIO)
    marcado = replace(
        base, ultimo_mes_generado=DICIEMBRE, ultima_fecha_generada=date(2026, 12, 1), version=2
    )
    repositorio = RecurrentesEnMemoria()
    repositorio.crear(USUARIO, marcado)
    almacen = AlmacenDeParteEnMemoria()

    exportar(repositorio, almacen)

    exportado = almacen.parte_exportada(USUARIO, ID)["recurrentes"][0]
    assert (exportado["ultimoMesGenerado"], exportado["fechaGenerada"]) == ("2026-12", "2026-12-01")
    assert "version" not in exportado and "creadoEn" not in exportado


def test_un_ingreso_se_exporta_sin_naturaleza_y_con_etiquetas() -> None:
    repositorio = RecurrentesEnMemoria()
    ingreso = datos(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None, etiquetas=["a"])
    repositorio.crear(USUARIO, Recurrente.crear(uuid_n(2001), ingreso, INICIO))
    almacen = AlmacenDeParteEnMemoria()

    exportar(repositorio, almacen)

    exportado = almacen.parte_exportada(USUARIO, ID)["recurrentes"][0]
    assert "naturalezaGasto" not in exportado and exportado["etiquetas"] == ["a"]


def test_sin_recurrentes_escribe_la_parte_vacia() -> None:
    almacen = AlmacenDeParteEnMemoria()

    exportar(RecurrentesEnMemoria(), almacen)

    assert almacen.parte_exportada(USUARIO, ID) == {"formatVersion": 1, "recurrentes": []}


# --- Importar ---------------------------------------------------------------------------------


def test_crea_el_recurrente_con_su_id_version_1_y_la_fecha_de_la_importacion() -> None:
    repositorio, almacen = RecurrentesEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "recurrentes", [recurrente_json(1)])

    importar(repositorio, almacen)

    creado = repositorio.obtener(USUARIO, uuid_n(2001))
    assert creado is not None
    assert (creado.version, creado.creado_en, creado.actualizado_en) == (1, AHORA, AHORA)
    assert creado.datos.dia_del_mes == 1 and creado.datos.activo
    assert (creado.ultimo_mes_generado, creado.ultima_fecha_generada) == (None, None)
    assert almacen.resultado(USUARIO, ID)["nuevas"] == 1


def test_conserva_el_mes_generado_y_su_fecha() -> None:
    repositorio, almacen = RecurrentesEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "recurrentes", [recurrente_json(1, **GENERADO)])

    importar(repositorio, almacen)

    creado = repositorio.obtener(USUARIO, uuid_n(2001))
    assert creado is not None
    assert creado.ultimo_mes_generado == DICIEMBRE
    assert creado.ultima_fecha_generada == date(2026, 12, 1)


def test_el_ejecutor_no_vuelve_a_generar_el_mes_ya_generado_en_la_cuenta_vieja() -> None:
    """R5: la marca importada impide una generación duplicada, aunque sea el día del recurrente."""
    repositorio, almacen = RecurrentesEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "recurrentes", [recurrente_json(1, **GENERADO)])
    importar(repositorio, almacen)
    candidato = repositorio.del_dia(1)[0]

    marcado = repositorio.marcar(
        candidato, 1, DICIEMBRE, date(2026, 12, 1), "corr", AHORA.replace(year=2027)
    )

    assert marcado is False
    assert repositorio.marcar(
        candidato, 1, Mes(2027, 1), date(2027, 1, 1), "corr", AHORA.replace(year=2028)
    )


def test_si_ya_existe_uno_con_ese_id_gana_el_de_la_cuenta() -> None:
    repositorio = RecurrentesEnMemoria()
    existente = Recurrente.crear(uuid_n(2001), datos(nombre="El mío"), INICIO)
    repositorio.crear(USUARIO, existente)
    almacen = AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "recurrentes", [recurrente_json(1, nombre="Del archivo")])

    importar(repositorio, almacen)

    assert repositorio.obtener(USUARIO, uuid_n(2001)) == existente
    assert almacen.resultado(USUARIO, ID)["yaExistian"] == 1


def test_un_dato_que_el_dominio_no_acepta_es_no_importado_sin_valores() -> None:
    repositorio, almacen = RecurrentesEnMemoria(), AlmacenDeParteEnMemoria()
    mala = recurrente_json(1, nombre="a\u202eb")
    almacen.poner_parte(USUARIO, ID, "recurrentes", [mala, recurrente_json(2)])

    importar(repositorio, almacen)

    assert repositorio.obtener(USUARIO, uuid_n(2001)) is None
    assert repositorio.obtener(USUARIO, uuid_n(2002)) is not None
    assert almacen.resultado(USUARIO, ID)["noImportadas"] == 1
    assert almacen.resultado(USUARIO, ID)["motivos"] == ["datos-no-validos"]


def test_el_limite_de_30_corta_los_que_sobran() -> None:
    repositorio = con_recurrentes(25)
    almacen = AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "recurrentes", [recurrente_json(n) for n in range(1, 11)])

    importar(repositorio, almacen)

    assert len(repositorio.listar(USUARIO, limite=100)) == 30
    resultado = almacen.resultado(USUARIO, ID)
    assert (resultado["nuevas"], resultado["noImportadas"]) == (5, 5)
    assert resultado["motivos"] == ["limite-alcanzado"]


def test_un_ingreso_sin_naturaleza_se_importa() -> None:
    repositorio, almacen = RecurrentesEnMemoria(), AlmacenDeParteEnMemoria()
    ingreso = sin(recurrente_json(1, tipo="INGRESO", categoria="NOMINA"), "naturalezaGasto")
    almacen.poner_parte(USUARIO, ID, "recurrentes", [ingreso])

    importar(repositorio, almacen)

    assert repositorio.obtener(USUARIO, uuid_n(2001)) is not None


def test_importar_dos_veces_no_duplica_ni_cambia_el_primer_resultado() -> None:
    repositorio, almacen = RecurrentesEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "recurrentes", [recurrente_json(1), recurrente_json(2)])
    importar(repositorio, almacen)
    primero = almacen.resultado(USUARIO, ID)

    importar(repositorio, almacen)

    assert len(repositorio.listar(USUARIO, limite=100)) == 2
    assert almacen.resultado(USUARIO, ID) == primero


def test_sin_parte_importada_deja_un_resultado_con_el_motivo() -> None:
    almacen = AlmacenDeParteEnMemoria()

    importar(RecurrentesEnMemoria(), almacen)

    assert almacen.resultado(USUARIO, ID)["motivos"] == ["parte-no-encontrada"]


@pytest.mark.parametrize("id_", [123, None, "AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE"])
def test_un_id_que_no_es_un_uuid_en_texto_no_se_importa(id_: object) -> None:
    """Sin str(): str(None) daría "None" y str(123) "123" (plan 18.7)."""
    repositorio, almacen = RecurrentesEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "recurrentes", [recurrente_json(1) | {"id": id_}])

    importar(repositorio, almacen)

    assert almacen.resultado(USUARIO, ID)["noImportadas"] == 1
    assert almacen.resultado(USUARIO, ID)["motivos"] == ["datos-no-validos"]
