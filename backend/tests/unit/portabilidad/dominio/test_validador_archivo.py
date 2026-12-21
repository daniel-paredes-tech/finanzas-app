"""El validador a mano del archivo de portabilidad (plan 8 y 12.1; ADR 0036).

Interfaz que fijan estos tests:
- `dominio.archivo.validar_archivo(datos, ahora)` -> `ArchivoValido`, o lanza
  `dominio.errores.ArchivoNoValido` con un `motivo` fijo (texto sin ningún valor del archivo).
  `ahora` (instante UTC) es el "mes actual" de las reglas de meses del sistema.
- `ArchivoValido`: `format_version`, `exportado_en` (datetime UTC), `transacciones`, `plantillas`,
  `presupuestos`, `recurrentes` (tuplas de diccionarios, tal cual vienen),
  `.resumen()` -> `dominio.resumen.Resumen` y `.parte(contexto)` -> `{"formatVersion": 1,
  "<contexto>": [...]}`, la forma de `<contexto>.import.json`.

La batería (`bateria.py`) es la misma que pasa el JSON Schema en `contratos/`.

D10 (plan 18.1): solo la estructura y más de 5.000 transacciones rechazan el archivo entero; un
elemento que no vale se deja fuera y se cuenta en `ArchivoValido.descartes[contexto]`
(`Descartes(no_validos, motivos)`). Un caso "no válido" de la batería es, por tanto, un archivo
que se rechaza **o** que descarta algo.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest

from tests.unit.portabilidad.bateria import (
    CASOS,
    Caso,
    archivo,
    archivo_completo,
    plantilla,
    presupuesto,
    recurrente,
    transaccion,
    uuid_n,
)
from tests.unit.portabilidad.fabricas import dominio

AHORA = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def validar(datos: Any) -> Any:
    return dominio("archivo").validar_archivo(datos, AHORA)


def no_valido() -> Any:
    return dominio("errores").ArchivoNoValido


@pytest.mark.parametrize("caso", [c for c in CASOS if c.valido], ids=lambda c: c.nombre)
def test_los_archivos_validos_se_aceptan(caso: Caso) -> None:
    assert validar(caso.datos) is not None


def descartados(datos: Any) -> int:
    """Cuántos elementos deja fuera, o -1 si rechaza el archivo entero."""
    try:
        valido = validar(datos)
    except no_valido():
        return -1
    return sum(d.no_validos for d in valido.descartes.values())


@pytest.mark.parametrize("caso", [c for c in CASOS if c.valido], ids=lambda c: c.nombre)
def test_los_archivos_validos_no_descartan_nada(caso: Caso) -> None:
    assert descartados(caso.datos) == 0


@pytest.mark.parametrize("caso", [c for c in CASOS if not c.valido], ids=lambda c: c.nombre)
def test_los_archivos_invalidos_se_rechazan_o_descartan_algo(caso: Caso) -> None:
    assert descartados(caso.datos) != 0


def test_una_version_mas_nueva_se_rechaza_con_su_propio_mensaje() -> None:
    with pytest.raises(no_valido()) as error:
        validar(archivo(formatVersion=2))

    assert "más nueva" in error.value.motivo


def test_el_motivo_no_lleva_ningun_valor_del_archivo() -> None:
    """Privacidad (plan 9.3): ni la nota, ni el importe, ni el nombre llegan al motivo."""
    secreto = archivo(sub="SECRETO-731")

    with pytest.raises(no_valido()) as error:
        validar(secreto)

    assert "SECRETO" not in error.value.motivo and "731" not in error.value.motivo


def test_los_descartes_y_el_resumen_no_llevan_ningun_valor_del_archivo() -> None:
    secreto = archivo(transacciones=[transaccion(nota="SECRETO-NOTA-731", importeCentimos=0)])

    valido = validar(secreto)

    assert "SECRETO" not in repr(valido.descartes) and "SECRETO" not in repr(valido.resumen())
    assert valido.transacciones == ()


def test_un_archivo_valido_expone_sus_listas_y_su_instante() -> None:
    valido = validar(archivo_completo())

    assert valido.format_version == 1
    assert valido.exportado_en == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    assert len(valido.transacciones) == 6
    assert len(valido.plantillas) == 2
    assert len(valido.presupuestos) == 2
    assert len(valido.recurrentes) == 2


def test_el_resumen_cuenta_y_da_la_primera_y_la_ultima_fecha() -> None:
    resumen = validar(archivo_completo()).resumen()

    recuento = resumen.recuento
    assert (
        recuento.transacciones,
        recuento.plantillas,
        recuento.presupuestos,
        recuento.recurrentes,
    ) == (6, 2, 2, 2)
    assert (resumen.primera_fecha, resumen.ultima_fecha) == (date(2026, 12, 1), date(2026, 12, 3))
    assert resumen.exportado_en == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    assert resumen.format_version == 1


def test_el_resumen_de_un_archivo_sin_transacciones_no_tiene_fechas() -> None:
    resumen = validar(archivo()).resumen()

    assert (resumen.primera_fecha, resumen.ultima_fecha) == (None, None)
    assert resumen.recuento.transacciones == 0


def test_cada_parte_tiene_la_forma_de_su_archivo_import_json() -> None:
    valido = validar(archivo_completo())

    for contexto in ("transacciones", "plantillas", "presupuestos", "recurrentes"):
        parte = valido.parte(contexto)
        assert set(parte) == {"formatVersion", contexto}
        assert parte["formatVersion"] == 1
        assert parte[contexto] == list(getattr(valido, contexto))


def test_las_partes_de_un_archivo_vacio_existen_y_estan_vacias() -> None:
    valido = validar(archivo())

    assert valido.parte("plantillas") == {"formatVersion": 1, "plantillas": []}
    assert valido.parte("transacciones") == {"formatVersion": 1, "transacciones": []}


def test_validar_no_modifica_lo_que_recibe() -> None:
    datos = archivo_completo()
    copia = archivo_completo()

    validar(datos)

    assert datos == copia


def test_un_mes_del_sistema_igual_al_de_exportadoen_vale_porque_la_regla_es_no_posterior() -> None:
    assert validar(archivo_completo()).recurrentes[0]["ultimoMesGenerado"] == "2026-12"


# --- D10: nivel archivo ------------------------------------------------------------------------


def test_5000_transacciones_validas_se_aceptan() -> None:
    valido = validar(archivo(transacciones=[transaccion(n) for n in range(1, 5001)]))

    assert len(valido.transacciones) == 5000


def test_5001_transacciones_rechazan_el_archivo_entero_aunque_alguna_no_valga() -> None:
    muchas = [transaccion(n) for n in range(1, 5001)] + [transaccion(9999, importeCentimos=0)]

    with pytest.raises(no_valido()) as error:
        validar(archivo(transacciones=muchas))

    assert error.value.motivo == dominio("archivo").MOTIVO_DEMASIADAS_TRANSACCIONES


@pytest.mark.parametrize("lista", [{}, None, "x"])
def test_una_lista_que_no_es_una_lista_rechaza_el_archivo(lista: Any) -> None:
    with pytest.raises(no_valido()):
        validar(archivo(plantillas=lista))


# --- D10: nivel elemento -----------------------------------------------------------------------


def motivos(valido: Any, contexto: str) -> tuple[int, tuple[str, ...]]:
    d = valido.descartes[contexto]
    return d.no_validos, d.motivos


@pytest.mark.parametrize("elemento", [5, "x", None, []])
def test_un_elemento_que_no_es_un_objeto_se_descarta(elemento: Any) -> None:
    valido = validar(archivo(transacciones=[elemento, transaccion(2)]))

    assert motivos(valido, "transacciones") == (1, ("datos-no-validos",))
    assert [t["id"] for t in valido.transacciones] == [uuid_n(2)]


@pytest.mark.parametrize(
    "id_",
    [
        f"REC-{uuid_n(7)}-2026-13",
        "REC-abc-2026-12",
        "REC-AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE-2026-12",
        f"REC-{uuid_n(7)}-2026-12-x",
    ],
)
def test_un_id_rec_sin_la_forma_exacta_no_vale(id_: str) -> None:
    tx = transaccion(id=id_, origen="RECURRENTE", origenId=uuid_n(7))

    assert motivos(validar(archivo(transacciones=[tx])), "transacciones")[1] == (
        "datos-no-validos",
    )


@pytest.mark.parametrize(
    ("contexto", "fabrica", "maximo"),
    [("plantillas", plantilla, 40), ("recurrentes", recurrente, 40)],
)
def test_por_encima_del_limite_por_posicion_se_descarta(
    contexto: str, fabrica: Any, maximo: int
) -> None:
    justos = [fabrica(n) for n in range(1, maximo + 1)]
    assert motivos(validar(archivo(**{contexto: justos})), contexto) == (0, ())

    # El de más, aunque además no valga: la posición va primero.
    sobra = fabrica(maximo + 1, id="no-es-uuid")
    valido = validar(archivo(**{contexto: [*justos, sobra]}))
    assert motivos(valido, contexto) == (1, ("limite-alcanzado",))
    assert len(getattr(valido, contexto)) == maximo


def test_por_encima_de_12_presupuestos_se_descarta() -> None:
    from tests.unit.portabilidad.bateria import CATEGORIAS_GASTO

    # Solo hay 12 categorías: el 13.º repite una, pero la posición va antes que el repetido.
    trece = [presupuesto(c) for c in CATEGORIAS_GASTO] + [presupuesto("OCIO")]
    valido = validar(archivo(presupuestos=trece))

    assert motivos(valido, "presupuestos") == (1, ("limite-alcanzado",))
    assert len(valido.presupuestos) == 12


def test_un_mes_del_sistema_posterior_se_descarta() -> None:
    rec = recurrente(1, ultimoMesGenerado="2027-01", fechaGenerada="2027-01-05")
    pre = presupuesto("OCIO", ultimoMesAvisado="2027-01")
    tx_bien = transaccion(1, id=f"REC-{uuid_n(1)}-2026-12", origen="RECURRENTE", origenId=uuid_n(1))
    tx_mal = transaccion(2, id=f"REC-{uuid_n(1)}-2027-01", origen="RECURRENTE", origenId=uuid_n(1))

    valido = validar(
        archivo(recurrentes=[rec], presupuestos=[pre], transacciones=[tx_bien, tx_mal])
    )

    assert motivos(valido, "recurrentes") == (1, ("mes-posterior",))
    assert motivos(valido, "presupuestos") == (1, ("mes-posterior",))
    assert motivos(valido, "transacciones") == (1, ("mes-posterior",))
    assert [t["id"] for t in valido.transacciones] == [tx_bien["id"]]


def test_con_el_reloj_atrasado_el_tope_es_el_mes_actual() -> None:
    rec = recurrente(1, ultimoMesGenerado="2027-01", fechaGenerada="2027-01-05")
    datos = archivo(exportadoEn="2027-01-10T10:00:00Z", recurrentes=[rec])

    assert motivos(validar(datos), "recurrentes") == (1, ("mes-posterior",))


def test_un_repetido_se_descarta_y_se_queda_el_primero() -> None:
    primera = transaccion(1, nota="La primera")
    segunda = transaccion(1, nota="La segunda")

    valido = validar(archivo(transacciones=[primera, segunda]))

    assert motivos(valido, "transacciones") == (1, ("repetido",))
    assert [t["nota"] for t in valido.transacciones] == ["La primera"]


def test_un_primero_no_valido_no_ocupa_su_id() -> None:
    mala = transaccion(1, importeCentimos=0)
    buena = transaccion(1)

    valido = validar(archivo(transacciones=[mala, buena]))

    assert motivos(valido, "transacciones") == (1, ("datos-no-validos",))
    assert len(valido.transacciones) == 1


def test_dos_presupuestos_de_la_misma_categoria_se_quedan_con_el_primero() -> None:
    valido = validar(
        archivo(presupuestos=[presupuesto("OCIO"), presupuesto("OCIO", limiteMensualCentimos=1)])
    )

    assert motivos(valido, "presupuestos") == (1, ("repetido",))


def test_los_motivos_salen_una_vez_y_en_orden_de_aparicion() -> None:
    lista = [
        transaccion(1, importeCentimos=0),
        transaccion(2),
        transaccion(2),
        transaccion(3, moneda="USD"),
    ]

    assert motivos(validar(archivo(transacciones=lista)), "transacciones") == (
        3,
        ("datos-no-validos", "repetido"),
    )


def test_si_todo_es_invalido_queda_un_archivo_vacio_con_sus_descartes() -> None:
    valido = validar(archivo(transacciones=[transaccion(1, importeCentimos=0)]))
    resumen = valido.resumen()

    assert resumen.recuento.transacciones == 0
    assert resumen.primera_fecha is None and resumen.ultima_fecha is None
    assert resumen.descartes["transacciones"].no_validos == 1
