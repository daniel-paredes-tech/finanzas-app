"""La batería de archivos de portabilidad, válidos e inválidos (plan de la mejora 05, 12.1 y 12.3).

La usan dos tests: el validador a mano del dominio (`unit/portabilidad/test_validador_archivo.py`) y
el JSON Schema `contratos/portabilidad/archivo.v1.json` (`contratos/test_portabilidad_archivo.py`).
Los dos deben dar el mismo veredicto. Las reglas que un JSON Schema no puede expresar (ids únicos,
prefijos `REC-`/`IMP-` con su origen, caracteres prohibidos, meses no posteriores al de la
exportación...) llevan `solo_validador=True`: el esquema las deja pasar y el validador no.

Datos ficticios: nada de personas reales.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

EXPORTADO_EN = "2026-12-20T10:00:00Z"
CATEGORIAS_GASTO = (
    "VIVIENDA",
    "SUMINISTROS",
    "ALIMENTACION",
    "RESTAURANTES",
    "TRANSPORTE",
    "SALUD",
    "OCIO",
    "ROPA",
    "SUSCRIPCIONES",
    "EDUCACION",
    "REGALOS",
    "OTROS_GASTOS",
)
IMP_ID = "IMP-" + "0f" * 32


def uuid_n(n: int) -> str:
    """Un UUID v4 distinto para cada n."""
    return f"{n:08x}-0000-4000-8000-000000000000"


def sin(datos: dict[str, Any], *campos: str) -> dict[str, Any]:
    return {k: v for k, v in datos.items() if k not in campos}


def transaccion(n: int = 1, **cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": uuid_n(n),
        "fecha": "2026-12-03",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["viaje"],
        "origen": "MANUAL",
        "nota": "Cena con amigos",
    }
    return base | cambios


def ingreso(n: int = 2, **cambios: Any) -> dict[str, Any]:
    base = sin(transaccion(n), "naturalezaGasto")
    return (
        base
        | {
            "tipo": "INGRESO",
            "categoria": "NOMINA",
            "importeCentimos": 180000,
            "metodoPago": "TRANSFERENCIA",
            "etiquetas": [],
            "fecha": "2026-12-01",
        }
        | cambios
    )


def plantilla(n: int = 1, **cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": uuid_n(1000 + n),
        "nombre": "Café",
        "tipo": "GASTO",
        "categoria": "RESTAURANTES",
        "etiquetas": ["desayuno"],
        "orden": 0,
        "importeCentimos": 150,
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
    }
    return base | cambios


def presupuesto(categoria: str = "OCIO", **cambios: Any) -> dict[str, Any]:
    return {"categoria": categoria, "limiteMensualCentimos": 20000} | cambios


def recurrente(n: int = 1, **cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": uuid_n(2000 + n),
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
    return base | cambios


def archivo(**cambios: Any) -> dict[str, Any]:
    """Un archivo válido mínimo (listas vacías)."""
    base: dict[str, Any] = {
        "formatVersion": 1,
        "app": "finanzas-app",
        "exportadoEn": EXPORTADO_EN,
        "transacciones": [],
        "plantillas": [],
        "presupuestos": [],
        "recurrentes": [],
    }
    return base | cambios


def archivo_completo() -> dict[str, Any]:
    """Uno con un poco de todo: cada origen, un ingreso, plantillas, presupuestos y recurrentes."""
    return archivo(
        transacciones=[
            transaccion(1),
            ingreso(2),
            transaccion(3, origen="PLANTILLA", origenId=uuid_n(1001)),
            transaccion(
                4, id=f"REC-{uuid_n(2001)}-2026-12", origen="RECURRENTE", origenId=uuid_n(2001)
            ),
            transaccion(5, id=IMP_ID, origen="IMPORTACION", origenId=uuid_n(7)),
            transaccion(6, origen="TICKET", origenId=uuid_n(6)),
        ],
        plantillas=[plantilla(1), sin(plantilla(2), "importeCentimos", "metodoPago")],
        presupuestos=[presupuesto("OCIO"), presupuesto("ROPA", ultimoMesAvisado="2026-12")],
        recurrentes=[
            recurrente(1, ultimoMesGenerado="2026-12", fechaGenerada="2026-12-01"),
            sin(recurrente(2, tipo="INGRESO", categoria="NOMINA"), "naturalezaGasto"),
        ],
    )


@dataclass(frozen=True)
class Caso:
    nombre: str
    datos: Any
    valido: bool
    solo_validador: bool = False


def _tx(**cambios: Any) -> dict[str, Any]:
    return archivo(transacciones=[transaccion(**cambios)])


def _pl(**cambios: Any) -> dict[str, Any]:
    return archivo(plantillas=[plantilla(**cambios)])


def _pr(**cambios: Any) -> dict[str, Any]:
    return archivo(presupuestos=[presupuesto(**cambios)])


def _re(**cambios: Any) -> dict[str, Any]:
    return archivo(recurrentes=[recurrente(**cambios)])


def _ok(nombre: str, datos: Any) -> Caso:
    return Caso(nombre, datos, True)


def _mal(nombre: str, datos: Any, *, solo_validador: bool = False) -> Caso:
    return Caso(nombre, datos, False, solo_validador)


def _validos() -> list[Caso]:
    en_el_mes = {"ultimoMesGenerado": "2026-12", "fechaGenerada": "2026-12-01"}
    return [
        _ok("mínimo, con listas vacías", archivo()),
        _ok("completo", archivo_completo()),
        _ok("5.000 transacciones", archivo(transacciones=[transaccion(n) for n in range(5000)])),
        _ok("40 plantillas", archivo(plantillas=[plantilla(n) for n in range(40)])),
        _ok("12 presupuestos", archivo(presupuestos=[presupuesto(c) for c in CATEGORIAS_GASTO])),
        _ok("40 recurrentes", archivo(recurrentes=[recurrente(n) for n in range(40)])),
        _ok("importe máximo", _tx(importeCentimos=100_000_000)),
        _ok("nota de 500", _tx(nota="n" * 500)),
        _ok("nombre de 40", _pl(nombre="n" * 40)),
        _ok("nota con salto de línea (vale en una nota)", _tx(nota="línea 1\nlínea 2")),
        _ok("año bisiesto", _tx(fecha="2028-02-29")),
        _ok("recurrente generado en el mes de la exportación", _re(**en_el_mes)),
        _ok("presupuesto avisado en el mes de la exportación", _pr(ultimoMesAvisado="2026-12")),
        _ok("ticket con id = origenId", _tx(origen="TICKET", origenId=uuid_n(1))),
        _ok("importación con su prefijo", _tx(id=IMP_ID, origen="IMPORTACION", origenId=uuid_n(9))),
        _ok("sin nota ni etiquetas largas", archivo(transacciones=[sin(transaccion(), "nota")])),
    ]


def _invalidos_de_cabecera() -> list[Caso]:
    return [
        _mal("formatVersion 0", archivo(formatVersion=0)),
        _mal("formatVersion 2 (más nuevo)", archivo(formatVersion=2)),
        _mal("sin formatVersion", sin(archivo(), "formatVersion")),
        _mal("app distinto", archivo(app="otra-app")),
        _mal("sin exportadoEn", sin(archivo(), "exportadoEn")),
        _mal("exportadoEn sin Z", archivo(exportadoEn="2026-12-20 10:00:00")),
        _mal("no es un objeto", []),
        _mal("campo desconocido en la raíz", archivo(extra=1)),
        _mal("campo desconocido en una transacción", _tx(extra=1)),
        _mal("sub en la raíz", archivo(sub="7d907754-d0c1-70df-0000-000000000000")),
        _mal("usuarioId en una transacción", _tx(usuarioId="x")),
        _mal("sub en una plantilla", _pl(sub="x")),
        _mal("PK en un presupuesto", _pr(PK="USER#x")),
        _mal("version en un recurrente", _re(version=1)),
    ]


def _invalidos_de_tamano_e_ids() -> list[Caso]:
    return [
        _mal("5.001 transacciones", archivo(transacciones=[transaccion(n) for n in range(5001)])),
        _mal("41 plantillas", archivo(plantillas=[plantilla(n) for n in range(41)])),
        _mal(
            "13 presupuestos",
            archivo(presupuestos=[presupuesto(c) for c in (*CATEGORIAS_GASTO, "OCIO")]),
        ),
        _mal("41 recurrentes", archivo(recurrentes=[recurrente(n) for n in range(41)])),
        _mal(
            "id repetido en transacciones",
            archivo(transacciones=[transaccion(1), transaccion(1, importeCentimos=5)]),
            solo_validador=True,
        ),
        _mal(
            "id repetido en plantillas",
            archivo(plantillas=[plantilla(1), plantilla(1, nombre="Otro")]),
            solo_validador=True,
        ),
        _mal(
            "id repetido en recurrentes",
            archivo(recurrentes=[recurrente(1), recurrente(1, nombre="Otro")]),
            solo_validador=True,
        ),
        _mal(
            "presupuesto repetido por categoría",
            archivo(presupuestos=[presupuesto(), presupuesto(limiteMensualCentimos=5)]),
            solo_validador=True,
        ),
        _mal("REC- con origen MANUAL", _tx(id=f"REC-{uuid_n(2001)}-2026-12"), solo_validador=True),
        _mal(
            "IMP- con origen RECURRENTE",
            _tx(id=IMP_ID, origen="RECURRENTE", origenId=uuid_n(2001)),
            solo_validador=True,
        ),
        _mal(
            "UUID con origen RECURRENTE",
            _tx(origen="RECURRENTE", origenId=uuid_n(2001)),
            solo_validador=True,
        ),
        _mal(
            "UUID con origen IMPORTACION",
            _tx(origen="IMPORTACION", origenId=uuid_n(9)),
            solo_validador=True,
        ),
        _mal(
            "ticket con id distinto de origenId",
            _tx(origen="TICKET", origenId=uuid_n(99)),
            solo_validador=True,
        ),
        _mal("MANUAL con origenId", _tx(origenId=uuid_n(5))),
        _mal("PLANTILLA sin origenId", _tx(origen="PLANTILLA")),
        _mal("origen desconocido", _tx(origen="OTRO")),
        _mal("id con #", _tx(id="a#b")),
    ]


def _invalidos_de_reglas_y_textos() -> list[Caso]:
    de_ingreso = sin(plantilla(tipo="INGRESO", categoria="OCIO"), "naturalezaGasto")
    sin_naturaleza = sin(transaccion(), "naturalezaGasto")
    return [
        _mal("gasto sin naturalezaGasto", archivo(transacciones=[sin_naturaleza])),
        _mal("ingreso con naturalezaGasto", _tx(tipo="INGRESO", categoria="NOMINA")),
        _mal("categoría de ingreso en un gasto", _tx(categoria="NOMINA")),
        _mal("plantilla de ingreso con categoría de gasto", archivo(plantillas=[de_ingreso])),
        _mal("presupuesto de una categoría de ingreso", _pr(categoria="NOMINA")),
        _mal("importe 0", _tx(importeCentimos=0)),
        _mal("importe 100.000.001", _tx(importeCentimos=100_000_001)),
        _mal("importe booleano", _tx(importeCentimos=True)),
        _mal("importe con decimales", _tx(importeCentimos=12.5)),
        _mal("moneda distinta", _tx(moneda="USD")),
        _mal("límite de presupuesto 0", _pr(limiteMensualCentimos=0)),
        _mal("nota de 501", _tx(nota="n" * 501)),
        _mal("nota vacía", _tx(nota="")),
        _mal("nombre de 41", _pl(nombre="n" * 41)),
        _mal("nombre vacío", _re(nombre="")),
        _mal("nota con bidi", _tx(nota="a\u202eb"), solo_validador=True),
        _mal("nota con C1", _tx(nota="a\x9bb"), solo_validador=True),
        _mal("nombre con salto de línea", _pl(nombre="a\nb"), solo_validador=True),
        _mal("nota con espacios a los lados", _tx(nota=" hola "), solo_validador=True),
        _mal("etiqueta con mayúsculas", _tx(etiquetas=["Viaje"])),
        _mal("11 etiquetas", _tx(etiquetas=[f"e{n}" for n in range(11)])),
        _mal("etiquetas repetidas", _tx(etiquetas=["a", "a"])),
    ]


def _invalidos_de_fechas() -> list[Caso]:
    futuro = {"ultimoMesGenerado": "2027-01", "fechaGenerada": "2027-01-01"}
    de_otro_mes = {"ultimoMesGenerado": "2026-12", "fechaGenerada": "2026-11-30"}
    return [
        _mal("fecha imposible", _tx(fecha="2027-02-30")),
        _mal("fecha sin ceros", _tx(fecha="2026-1-3")),
        _mal("ultimoMesGenerado sin fechaGenerada", _re(ultimoMesGenerado="2026-12")),
        _mal("fechaGenerada sin ultimoMesGenerado", _re(fechaGenerada="2026-12-01")),
        _mal("fechaGenerada de otro mes", _re(**de_otro_mes), solo_validador=True),
        _mal("ultimoMesGenerado posterior a la exportación", _re(**futuro), solo_validador=True),
        _mal(
            "ultimoMesGenerado posterior al mes de exportadoEn, aunque no al actual",
            archivo(
                exportadoEn="2026-11-15T10:00:00Z",
                recurrentes=[recurrente(ultimoMesGenerado="2026-12", fechaGenerada="2026-12-01")],
            ),
            solo_validador=True,
        ),
        _mal("ultimoMesAvisado futuro", _pr(ultimoMesAvisado="2027-01"), solo_validador=True),
        _mal("mes con formato roto", _pr(ultimoMesAvisado="2026-13")),
        _mal("diaDelMes 32", _re(diaDelMes=32)),
        _mal("diaDelMes 0", _re(diaDelMes=0)),
        _mal("activo no booleano", _re(activo="si")),
        _mal("orden 1000", _pl(orden=1000)),
    ]


CASOS: tuple[Caso, ...] = (
    *_validos(),
    *_invalidos_de_cabecera(),
    *_invalidos_de_tamano_e_ids(),
    *_invalidos_de_reglas_y_textos(),
    *_invalidos_de_fechas(),
)
