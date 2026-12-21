"""Exportar e importar los presupuestos en formato portable (mejora 05, plan 6 R3 y 12.1).

Interfaz que fijan estos tests (módulos de `contextos.presupuestos.aplicacion`):
- `exportar_presupuestos.ExportarPresupuestos(repositorio, marcas, almacen, reloj)`;
  `.ejecutar(usuario_id, id_exportacion)`. Cada presupuesto lleva `ultimoMesAvisado` solo si la
  marca de aviso más reciente es del mes actual o posterior (`marcas.ultimo_aviso_desde(usuario_id,
  categoria, desde: Mes) -> Mes | None`, método nuevo del puerto de marcas).
- `importar_presupuestos.ImportarPresupuestos(repositorio, marcas, almacen, reloj)`;
  `.ejecutar(usuario_id, id_importacion)`: crea los que no hay (por categoría; gana el existente),
  y por cada `ultimoMesAvisado` no anterior al mes actual deja la marca `marcas.marcar(...)`,
  para que no se repita un aviso que ya se envió (D4). Un mes pasado no deja nada.
"""

from typing import Any

from compartido.mes import Mes
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.presupuesto import Presupuesto
from tests.unit.portabilidad.almacen_de_contexto import AlmacenDeParteEnMemoria
from tests.unit.portabilidad.bateria import presupuesto as presupuesto_json
from tests.unit.portabilidad.fabricas import AHORA, ID, modulo
from tests.unit.portabilidad.falsos import RelojFalso
from tests.unit.presupuestos.dobles import INICIO, USUARIO, MarcasEnMemoria, RepositorioEnMemoria

DICIEMBRE = Mes(2026, 12)
NOVIEMBRE = Mes(2026, 11)


class MarcasConConsulta(MarcasEnMemoria):
    def ultimo_aviso_desde(self, usuario_id: str, categoria: CategoriaGasto, desde: Mes) -> Any:
        meses = [m for (u, c, m) in self.marcas if (u, c) == (usuario_id, categoria) and m >= desde]
        return max(meses) if meses else None


def exportar(
    repositorio: RepositorioEnMemoria, marcas: MarcasConConsulta, almacen: AlmacenDeParteEnMemoria
) -> None:
    caso = modulo("contextos.presupuestos.aplicacion.exportar_presupuestos").ExportarPresupuestos
    caso(repositorio, marcas, almacen, RelojFalso(AHORA)).ejecutar(USUARIO, ID)


def importar(
    repositorio: RepositorioEnMemoria, marcas: MarcasConConsulta, almacen: AlmacenDeParteEnMemoria
) -> None:
    caso = modulo("contextos.presupuestos.aplicacion.importar_presupuestos").ImportarPresupuestos
    caso(repositorio, marcas, almacen, RelojFalso(AHORA)).ejecutar(USUARIO, ID)


def con(*categorias: CategoriaGasto) -> RepositorioEnMemoria:
    repositorio = RepositorioEnMemoria()
    for categoria in categorias:
        repositorio.crear(USUARIO, Presupuesto.crear(categoria, 20000, INICIO))
    return repositorio


# --- Exportar ---------------------------------------------------------------------------------


def test_exporta_categoria_y_limite_sin_campos_tecnicos() -> None:
    almacen = AlmacenDeParteEnMemoria()

    exportar(con(CategoriaGasto.OCIO), MarcasConConsulta(), almacen)

    assert almacen.parte_exportada(USUARIO, ID) == {
        "formatVersion": 1,
        "presupuestos": [{"categoria": "OCIO", "limiteMensualCentimos": 20000}],
    }


def test_sin_presupuestos_escribe_la_parte_vacia() -> None:
    almacen = AlmacenDeParteEnMemoria()

    exportar(RepositorioEnMemoria(), MarcasConConsulta(), almacen)

    assert almacen.parte_exportada(USUARIO, ID) == {"formatVersion": 1, "presupuestos": []}


def test_lleva_el_ultimo_mes_avisado_si_es_del_mes_actual() -> None:
    marcas = MarcasConConsulta()
    marcas.marcar(USUARIO, CategoriaGasto.OCIO, NOVIEMBRE)
    marcas.marcar(USUARIO, CategoriaGasto.OCIO, DICIEMBRE)
    almacen = AlmacenDeParteEnMemoria()

    exportar(con(CategoriaGasto.OCIO), marcas, almacen)

    assert almacen.parte_exportada(USUARIO, ID)["presupuestos"][0]["ultimoMesAvisado"] == "2026-12"


def test_una_marca_de_un_mes_pasado_no_se_exporta() -> None:
    marcas = MarcasConConsulta()
    marcas.marcar(USUARIO, CategoriaGasto.ROPA, NOVIEMBRE)
    almacen = AlmacenDeParteEnMemoria()

    exportar(con(CategoriaGasto.ROPA, CategoriaGasto.OCIO), marcas, almacen)

    for exportado in almacen.parte_exportada(USUARIO, ID)["presupuestos"]:
        assert "ultimoMesAvisado" not in exportado


def test_la_marca_de_otra_categoria_o_de_otra_persona_no_cuenta() -> None:
    marcas = MarcasConConsulta()
    marcas.marcar(USUARIO, CategoriaGasto.OCIO, DICIEMBRE)
    marcas.marcar("otra-persona", CategoriaGasto.ROPA, DICIEMBRE)
    almacen = AlmacenDeParteEnMemoria()

    exportar(con(CategoriaGasto.ROPA), marcas, almacen)

    assert "ultimoMesAvisado" not in almacen.parte_exportada(USUARIO, ID)["presupuestos"][0]


# --- Importar ---------------------------------------------------------------------------------


def test_crea_el_presupuesto_nuevo_con_version_1_y_la_fecha_de_la_importacion() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "presupuestos", [presupuesto_json("OCIO")])

    importar(repositorio, MarcasConConsulta(), almacen)

    creado = repositorio.obtener(USUARIO, CategoriaGasto.OCIO)
    assert creado is not None
    assert (creado.limite_centimos, creado.version, creado.creado_en) == (20000, 1, AHORA)
    assert almacen.resultado(USUARIO, ID) == {
        "formatVersion": 1,
        "nuevas": 1,
        "yaExistian": 0,
        "noImportadas": 0,
        "motivos": [],
    }


def test_si_ya_hay_uno_de_esa_categoria_gana_el_de_la_cuenta() -> None:
    """D3: también en presupuestos, donde la identidad es la categoría."""
    repositorio = con(CategoriaGasto.OCIO)  # límite 20000
    almacen = AlmacenDeParteEnMemoria()
    del_archivo = presupuesto_json("OCIO", limiteMensualCentimos=99999)
    almacen.poner_parte(USUARIO, ID, "presupuestos", [del_archivo])

    importar(repositorio, MarcasConConsulta(), almacen)

    existente = repositorio.obtener(USUARIO, CategoriaGasto.OCIO)
    assert existente is not None and existente.limite_centimos == 20000
    resultado = almacen.resultado(USUARIO, ID)
    assert (resultado["nuevas"], resultado["yaExistian"]) == (0, 1)


def test_el_aviso_del_mes_actual_deja_la_marca_para_no_repetir_el_email() -> None:
    marcas, almacen = MarcasConConsulta(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(
        USUARIO, ID, "presupuestos", [presupuesto_json("OCIO", ultimoMesAvisado="2026-12")]
    )

    importar(RepositorioEnMemoria(), marcas, almacen)

    assert (USUARIO, CategoriaGasto.OCIO, DICIEMBRE) in marcas.marcas


def test_el_aviso_de_un_mes_pasado_no_deja_nada() -> None:
    marcas, almacen = MarcasConConsulta(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(
        USUARIO, ID, "presupuestos", [presupuesto_json("OCIO", ultimoMesAvisado="2026-11")]
    )

    importar(RepositorioEnMemoria(), marcas, almacen)

    assert marcas.marcas == set()


def test_sin_ultimo_mes_avisado_no_hay_marca() -> None:
    marcas, almacen = MarcasConConsulta(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "presupuestos", [presupuesto_json("OCIO")])

    importar(RepositorioEnMemoria(), marcas, almacen)

    assert marcas.marcas == set()


def test_una_marca_ya_escrita_no_falla_al_repetir_la_importacion() -> None:
    marcas, almacen = MarcasConConsulta(), AlmacenDeParteEnMemoria()
    marcas.marcar(USUARIO, CategoriaGasto.OCIO, DICIEMBRE)
    almacen.poner_parte(
        USUARIO, ID, "presupuestos", [presupuesto_json("OCIO", ultimoMesAvisado="2026-12")]
    )

    importar(RepositorioEnMemoria(), marcas, almacen)  # no lanza

    assert len(marcas.marcas) == 1


def test_un_limite_que_el_dominio_no_acepta_es_no_importado() -> None:
    repositorio, almacen = RepositorioEnMemoria(), AlmacenDeParteEnMemoria()
    almacen.poner_parte(
        USUARIO,
        ID,
        "presupuestos",
        [presupuesto_json("OCIO", limiteMensualCentimos=0), presupuesto_json("ROPA")],
    )

    importar(repositorio, MarcasConConsulta(), almacen)

    assert repositorio.obtener(USUARIO, CategoriaGasto.OCIO) is None
    assert repositorio.obtener(USUARIO, CategoriaGasto.ROPA) is not None
    assert almacen.resultado(USUARIO, ID)["noImportadas"] == 1
    assert almacen.resultado(USUARIO, ID)["motivos"] == ["datos-no-validos"]


def test_importar_dos_veces_no_duplica_ni_cambia_el_primer_resultado() -> None:
    repositorio, marcas = RepositorioEnMemoria(), MarcasConConsulta()
    almacen = AlmacenDeParteEnMemoria()
    almacen.poner_parte(USUARIO, ID, "presupuestos", [presupuesto_json("OCIO")])
    importar(repositorio, marcas, almacen)
    primero = almacen.resultado(USUARIO, ID)

    importar(repositorio, marcas, almacen)

    assert len(repositorio.listar(USUARIO)) == 1
    assert almacen.resultado(USUARIO, ID) == primero


def test_sin_parte_importada_deja_un_resultado_con_el_motivo() -> None:
    almacen = AlmacenDeParteEnMemoria()

    importar(RepositorioEnMemoria(), MarcasConConsulta(), almacen)

    assert almacen.resultado(USUARIO, ID)["motivos"] == ["parte-no-encontrada"]
