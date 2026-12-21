"""Transacciones y la portabilidad: pedir (`CrearTransaccionSolicitada`) y exportar
(`ExportarTransacciones`). Mejora 05, plan 6 R4 y 12.1; ADR 0005 enmendado.

Interfaz que fijan estos tests:
- `CrearTransaccionSolicitada.ejecutar(..., desde_portabilidad=False)`: con `True`, acepta cualquier
  origen con la regla de id de **ese** origen (`IMP-` con IMPORTACION, `REC-` con RECURRENTE, ningún
  prefijo del sistema en los demás), `origen_id` puede ser `None` en MANUAL y siempre deja la
  guarda `TXID#`. Sin `True`, todo sigue igual (solo IMPORTACION y RECURRENTE).
- `aplicacion.exportar_transacciones.ExportarTransacciones(lector, almacen, pausa)`;
  `.ejecutar(usuario_id, id_exportacion)` -> cuántas exportó. El lector es el puerto
  `LectorDeTransacciones.pagina(usuario_id, *, limite, despues_de) -> (lista, siguiente)`, con
  `siguiente = None` en la última. Pide páginas de 100 y hace `pausa(segundos > 0)` entre ellas.
"""

from datetime import date
from typing import Any

import pytest

from contextos.transacciones.aplicacion.crear_transaccion_solicitada import (
    CrearTransaccionSolicitada,
    OrigenNoSolicitable,
)
from contextos.transacciones.aplicacion.repositorio import ResultadoDeSolicitud
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion
from tests.unit.portabilidad.almacen_de_contexto import AlmacenDeParteEnMemoria
from tests.unit.portabilidad.fabricas import ID as ID_EXPORTACION
from tests.unit.portabilidad.fabricas import modulo
from tests.unit.transacciones.aplicacion.fabricas import INICIO, USUARIO, RelojFalso, datos
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria

UUID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
OTRO_UUID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
IMP = "IMP-0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0"
REC = f"REC-{PLANTILLA}-2026-12"
DIA = date(2026, 12, 3)


def pedir(
    repositorio: RepositorioEnMemoria, id_: str, origen: Origen, origen_id: str | None
) -> Any:
    caso: Any = CrearTransaccionSolicitada(repositorio, RelojFalso())
    return caso.ejecutar(
        USUARIO, id_, datos(nota="Cena"), origen, origen_id, desde_portabilidad=True
    )


# --- Pedir desde portabilidad -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("id_", "origen", "origen_id"),
    [
        (UUID, Origen.MANUAL, None),
        (UUID, Origen.PLANTILLA, PLANTILLA),
        (UUID, Origen.TICKET, UUID),
        (REC, Origen.RECURRENTE, PLANTILLA),
        (IMP, Origen.IMPORTACION, OTRO_UUID),
    ],
)
def test_portabilidad_crea_cualquier_origen_con_su_id_y_su_nota(
    id_: str, origen: Origen, origen_id: str | None
) -> None:
    repositorio = RepositorioEnMemoria()

    assert pedir(repositorio, id_, origen, origen_id) is ResultadoDeSolicitud.CREADA

    creada = repositorio.obtener(USUARIO, DIA, id_)
    assert creada is not None
    assert (creada.origen, creada.origen_id, creada.version) == (origen, origen_id, 1)
    assert creada.datos.nota == "Cena"


@pytest.mark.parametrize(
    ("id_", "origen", "origen_id"),
    [
        (REC, Origen.MANUAL, None),  # prefijo de recurrente con origen MANUAL
        (IMP, Origen.PLANTILLA, PLANTILLA),
        (UUID, Origen.RECURRENTE, PLANTILLA),  # sin prefijo REC-
        (UUID, Origen.IMPORTACION, OTRO_UUID),  # sin prefijo IMP-
        (REC, Origen.IMPORTACION, PLANTILLA),  # prefijo de otro origen
    ],
)
def test_cada_origen_exige_la_regla_de_id_del_suyo(
    id_: str, origen: Origen, origen_id: str | None
) -> None:
    with pytest.raises(OrigenNoSolicitable):
        pedir(RepositorioEnMemoria(), id_, origen, origen_id)


def test_pedirla_dos_veces_no_duplica_tampoco_una_manual() -> None:
    repositorio = RepositorioEnMemoria()
    pedir(repositorio, UUID, Origen.MANUAL, None)

    assert pedir(repositorio, UUID, Origen.MANUAL, None) is ResultadoDeSolicitud.YA_PEDIDA
    assert len(repositorio.items) == 1


def test_una_manual_pedida_deja_guarda_y_lo_borrado_no_se_recrea() -> None:
    """Reimportar nunca duplica, aunque la persona la haya borrado en la cuenta nueva."""
    repositorio = RepositorioEnMemoria()
    pedir(repositorio, UUID, Origen.MANUAL, None)
    assert (USUARIO, UUID) in repositorio.guardas
    del repositorio.items[(USUARIO, DIA, UUID)]

    assert pedir(repositorio, UUID, Origen.MANUAL, None) is ResultadoDeSolicitud.YA_PEDIDA
    assert repositorio.items == {}


def test_sin_portabilidad_una_manual_sigue_sin_poderse_pedir() -> None:
    caso = CrearTransaccionSolicitada(RepositorioEnMemoria(), RelojFalso())

    with pytest.raises(OrigenNoSolicitable):
        caso.ejecutar(USUARIO, UUID, datos(), Origen.MANUAL, None)


# --- ExportarTransacciones --------------------------------------------------------------------


class LectorEnMemoria:
    """El puerto de lectura: páginas de transacciones en orden, con un cursor opaco."""

    def __init__(self, transacciones: list[Transaccion]) -> None:
        self.transacciones = transacciones
        self.peticiones: list[int] = []

    def pagina(
        self, usuario_id: str, *, limite: int, despues_de: int | None
    ) -> tuple[list[Transaccion], int | None]:
        self.peticiones.append(limite)
        inicio = despues_de or 0
        fin = inicio + limite
        siguiente = fin if fin < len(self.transacciones) else None
        return self.transacciones[inicio:fin], siguiente


def transaccion(n: int, **cambios: Any) -> Transaccion:
    return Transaccion.registrar(f"{n:08x}-0000-4000-8000-000000000000", datos(**cambios), INICIO)


def exportar(lector: LectorEnMemoria, pausas: list[float] | None = None) -> AlmacenDeParteEnMemoria:
    almacen = AlmacenDeParteEnMemoria()
    pausa = (pausas if pausas is not None else []).append
    clase = modulo("contextos.transacciones.aplicacion.exportar_transacciones")
    exportadas = clase.ExportarTransacciones(lector, almacen, pausa).ejecutar(
        USUARIO, ID_EXPORTACION
    )
    assert exportadas == len(lector.transacciones)
    return almacen


def test_mapea_cada_transaccion_al_formato_portable() -> None:
    lector = LectorEnMemoria([transaccion(1, nota="Cena", etiquetas=["viaje"])])

    parte = exportar(lector).parte_exportada(USUARIO, ID_EXPORTACION)

    assert parte == {
        "formatVersion": 1,
        "transacciones": [
            {
                "id": "00000001-0000-4000-8000-000000000000",
                "fecha": "2026-12-03",
                "tipo": "GASTO",
                "importeCentimos": 1250,
                "moneda": "EUR",
                "categoria": "RESTAURANTES",
                "metodoPago": "TARJETA",
                "naturalezaGasto": "VARIABLE",
                "etiquetas": ["viaje"],
                "origen": "MANUAL",
                "nota": "Cena",
            }
        ],
    }


def test_sin_nota_ni_origen_id_no_lleva_esos_campos_y_con_origen_id_si() -> None:
    manual = transaccion(1)
    de_plantilla = Transaccion.registrar(
        "00000002-0000-4000-8000-000000000000", datos(), INICIO, Origen.PLANTILLA, PLANTILLA
    )

    parte = exportar(LectorEnMemoria([manual, de_plantilla])).parte_exportada(
        USUARIO, ID_EXPORTACION
    )

    primera, segunda = parte["transacciones"]
    assert "nota" not in primera and "origenId" not in primera
    assert (segunda["origen"], segunda["origenId"]) == ("PLANTILLA", PLANTILLA)


def test_un_ingreso_sale_sin_naturaleza() -> None:
    ingreso = transaccion(1, tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None)

    parte = exportar(LectorEnMemoria([ingreso])).parte_exportada(USUARIO, ID_EXPORTACION)

    assert "naturalezaGasto" not in parte["transacciones"][0]


def test_no_lleva_version_ni_correlation_id_ni_fechas_tecnicas() -> None:
    parte = exportar(LectorEnMemoria([transaccion(1)])).parte_exportada(USUARIO, ID_EXPORTACION)

    permitidos = {
        "id",
        "fecha",
        "tipo",
        "importeCentimos",
        "moneda",
        "categoria",
        "metodoPago",
        "naturalezaGasto",
        "etiquetas",
        "origen",
        "origenId",
        "nota",
    }
    assert set(parte["transacciones"][0]) <= permitidos


def test_sin_transacciones_escribe_la_parte_vacia() -> None:
    parte = exportar(LectorEnMemoria([])).parte_exportada(USUARIO, ID_EXPORTACION)

    assert parte == {"formatVersion": 1, "transacciones": []}


def test_pide_paginas_de_100_y_hace_una_pausa_entre_ellas() -> None:
    lector = LectorEnMemoria([transaccion(n) for n in range(1, 251)])
    pausas: list[float] = []

    parte = exportar(lector, pausas).parte_exportada(USUARIO, ID_EXPORTACION)

    assert lector.peticiones == [100, 100, 100]
    assert len(parte["transacciones"]) == 250
    assert len(pausas) == 2 and all(p > 0 for p in pausas)


def test_con_exactamente_una_pagina_no_pide_otra_ni_hace_pausa() -> None:
    lector = LectorEnMemoria([transaccion(n) for n in range(1, 101)])
    pausas: list[float] = []

    exportar(lector, pausas)

    assert lector.peticiones == [100]
    assert pausas == []


def test_exporta_las_5000_sin_perder_ninguna() -> None:
    lector = LectorEnMemoria([transaccion(n) for n in range(1, 5001)])

    parte = exportar(lector).parte_exportada(USUARIO, ID_EXPORTACION)

    assert len({t["id"] for t in parte["transacciones"]}) == 5000


def test_repetir_la_exportacion_reescribe_la_misma_parte() -> None:
    lector = LectorEnMemoria([transaccion(1)])
    primero = exportar(lector).exportadas
    segundo = exportar(lector).exportadas

    assert primero == segundo
