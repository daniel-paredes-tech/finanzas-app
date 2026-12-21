"""El validador a mano del archivo de portabilidad (`datos.json`; plan 8 y 18.1, ADR 0036, D10).

Dos niveles:
- **Archivo** (`ArchivoNoValido`, se rechaza entero): la estructura de `$defs/EstructuraDelArchivo`
  de `contratos/portabilidad/archivo.v1.json` y más de 5.000 transacciones.
- **Elemento** (se deja fuera y se cuenta en `Descartes`): cada elemento contra su `$defs/<Tipo>`
  y lo que un JSON Schema no puede expresar: posición (límite del archivo), ids únicos, el prefijo
  y la forma de cada id según su origen, caracteres prohibidos (`compartido/texto.py`) y meses que
  solo escribe el sistema posteriores al de la exportación o al actual.

Los motivos son textos o códigos fijos: nunca llevan un valor del archivo (plan 9.3).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from compartido.ids import es_uuid_v4
from compartido.mes import Mes, MesInvalido
from compartido.texto import tiene_caracteres_prohibidos
from contextos.portabilidad.dominio.categorias import (
    CATEGORIAS_GASTO,
    CATEGORIAS_INGRESO,
    METODOS_DE_PAGO,
    NATURALEZAS,
    ORIGENES,
)
from contextos.portabilidad.dominio.descartes import Descartes
from contextos.portabilidad.dominio.errores import ArchivoNoValido
from contextos.portabilidad.dominio.formato import (
    FORMAT_VERSION_ACTUAL,
    VERSIONES_ACEPTADAS,
    convertir_a_actual,
)
from contextos.portabilidad.dominio.motivos import (
    DATOS_NO_VALIDOS,
    LIMITE_ALCANZADO,
    MES_POSTERIOR,
    REPETIDO,
)
from contextos.portabilidad.dominio.partes import PARTES
from contextos.portabilidad.dominio.recuento import Recuento
from contextos.portabilidad.dominio.resumen import Resumen

APP = "finanzas-app"
MAX_TRANSACCIONES = 5000
MAX_PLANTILLAS = 40
MAX_PRESUPUESTOS = 12
MAX_RECURRENTES = 40
MAX_IMPORTE = 100_000_000
MAX_NOMBRE = 40
MAX_NOTA = 500
MAX_ETIQUETAS = 10
MAX_ORDEN = 999

MOTIVO_VERSION_NUEVA = (
    "El archivo es de una versión más nueva de la app: actualízala antes de importarlo."
)
MOTIVO_ESTRUCTURA = "El archivo no tiene la estructura de un archivo de finanzas-app."
MOTIVO_DEMASIADAS_TRANSACCIONES = (
    "El archivo tiene más de 5.000 movimientos, el máximo que se puede importar de una vez."
)

_RAIZ = frozenset({"formatVersion", "app", "exportadoEn", *PARTES})
_INSTANTE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ID_SEGURO = re.compile(r"[A-Za-z0-9-]{1,128}")
_ETIQUETA = re.compile(r"[a-z0-9ñáéíóúü](?:[a-z0-9ñáéíóúü-]{0,28}[a-z0-9ñáéíóúü])?")
# El único id que genera `recurrentes/dominio/calendario.py`: REC-<uuid v4>-<YYYY-MM>.
_ID_RECURRENTE = re.compile(r"REC-(.{36})-([0-9]{4}-[0-9]{2})")
_PREFIJO_POR_ORIGEN = {"IMPORTACION": "IMP-", "RECURRENTE": "REC-"}
_PREFIJOS_DEL_SISTEMA = tuple(_PREFIJO_POR_ORIGEN.values())
_ORIGENES_DEL_CLIENTE = frozenset({"MANUAL", "PLANTILLA", "TICKET"})

_CAMPOS_TRANSACCION = frozenset(
    {
        "id",
        "fecha",
        "tipo",
        "importeCentimos",
        "moneda",
        "categoria",
        "metodoPago",
        "naturalezaGasto",
        "etiquetas",
        "nota",
        "origen",
        "origenId",
    }
)
_OBLIGATORIOS_TRANSACCION = _CAMPOS_TRANSACCION - {"naturalezaGasto", "nota", "origenId"}
_CAMPOS_PLANTILLA = frozenset(
    {
        "id",
        "nombre",
        "tipo",
        "categoria",
        "etiquetas",
        "orden",
        "importeCentimos",
        "metodoPago",
        "naturalezaGasto",
    }
)
_OBLIGATORIOS_PLANTILLA = frozenset({"id", "nombre", "tipo", "categoria", "etiquetas", "orden"})
_CAMPOS_PRESUPUESTO = frozenset({"categoria", "limiteMensualCentimos", "ultimoMesAvisado"})
_OBLIGATORIOS_PRESUPUESTO = frozenset({"categoria", "limiteMensualCentimos"})
_CAMPOS_RECURRENTE = frozenset(
    {
        "id",
        "nombre",
        "tipo",
        "importeCentimos",
        "moneda",
        "categoria",
        "metodoPago",
        "naturalezaGasto",
        "diaDelMes",
        "activo",
        "etiquetas",
        "ultimoMesGenerado",
        "fechaGenerada",
    }
)
_OBLIGATORIOS_RECURRENTE = _CAMPOS_RECURRENTE - {
    "naturalezaGasto",
    "ultimoMesGenerado",
    "fechaGenerada",
}

Elemento = dict[str, Any]


@dataclass(frozen=True, slots=True)
class ArchivoValido:
    format_version: int
    exportado_en: datetime
    transacciones: tuple[Elemento, ...]
    plantillas: tuple[Elemento, ...]
    presupuestos: tuple[Elemento, ...]
    recurrentes: tuple[Elemento, ...]
    descartes: Mapping[str, Descartes]

    def resumen(self) -> Resumen:
        fechas = [date.fromisoformat(t["fecha"]) for t in self.transacciones]
        recuento = Recuento(
            len(self.transacciones),
            len(self.plantillas),
            len(self.presupuestos),
            len(self.recurrentes),
        )
        return Resumen(
            format_version=self.format_version,
            exportado_en=self.exportado_en,
            recuento=recuento,
            primera_fecha=min(fechas) if fechas else None,
            ultima_fecha=max(fechas) if fechas else None,
            descartes=dict(self.descartes),
        )

    def parte(self, contexto: str) -> dict[str, Any]:
        """La forma de `<contexto>.import.json`: `{"formatVersion": 1, "<contexto>": [...]}`."""
        if contexto not in PARTES:
            raise ValueError("Esa parte no existe.")
        return {"formatVersion": FORMAT_VERSION_ACTUAL, contexto: list(getattr(self, contexto))}


def validar_archivo(datos: object, ahora: datetime) -> ArchivoValido:
    """El archivo ya leído de `datos.json` con lo válido y lo descartado, o `ArchivoNoValido`."""
    exportado_en = _validar_cabecera(datos)
    assert isinstance(datos, dict)
    actual = convertir_a_actual(datos)
    listas = {contexto: _lista(actual, contexto) for contexto in PARTES}
    # Cuenta todos los elementos, también los que no serían válidos (D10).
    if len(listas["transacciones"]) > MAX_TRANSACCIONES:
        raise ArchivoNoValido(MOTIVO_DEMASIADAS_TRANSACCIONES)
    tope = min(Mes.de_fecha(exportado_en.date()), Mes.de_fecha(ahora.astimezone(UTC).date()))
    aceptados: dict[str, tuple[Elemento, ...]] = {}
    descartes: dict[str, Descartes] = {}
    for contexto in PARTES:
        aceptados[contexto], descartes[contexto] = _filtrar(
            listas[contexto], _REGLAS[contexto], tope
        )
    return ArchivoValido(
        format_version=FORMAT_VERSION_ACTUAL,
        exportado_en=exportado_en,
        transacciones=aceptados["transacciones"],
        plantillas=aceptados["plantillas"],
        presupuestos=aceptados["presupuestos"],
        recurrentes=aceptados["recurrentes"],
        descartes=descartes,
    )


@dataclass(frozen=True, slots=True)
class _Regla:
    maximo: int | None  # posición máxima en el archivo; None = sin tope por posición
    es_valido: Callable[[Any], bool]
    mes: Callable[[Elemento], Mes | None]  # el mes que solo escribe el sistema, si lo lleva
    clave: str  # lo que no se puede repetir


def _filtrar(
    elementos: list[Any], regla: _Regla, tope: Mes
) -> tuple[tuple[Elemento, ...], Descartes]:
    """Plan 18.1: posición, forma y reglas, mes posterior y repetido, en ese orden."""
    aceptados: list[Elemento] = []
    vistos: set[Any] = set()
    descartes = Descartes()
    for posicion, elemento in enumerate(elementos, start=1):
        motivo = _motivo(elemento, posicion, regla, tope, vistos)
        if motivo is None:
            aceptados.append(elemento)
            vistos.add(elemento[regla.clave])
        else:
            descartes = descartes.con(motivo)
    return tuple(aceptados), descartes


def _motivo(elemento: Any, posicion: int, regla: _Regla, tope: Mes, vistos: set[Any]) -> str | None:
    if regla.maximo is not None and posicion > regla.maximo:
        return LIMITE_ALCANZADO
    if not regla.es_valido(elemento):
        return DATOS_NO_VALIDOS
    mes = regla.mes(elemento)
    if mes is not None and mes > tope:
        return MES_POSTERIOR
    if elemento[regla.clave] in vistos:
        return REPETIDO
    return None


def _mes_de_campo(campo: str) -> Callable[[Elemento], Mes | None]:
    def mes(elemento: Elemento) -> Mes | None:
        return Mes.desde_texto(elemento[campo]) if campo in elemento else None

    return mes


def _mes_del_id_recurrente(t: Elemento) -> Mes | None:
    if t["origen"] != "RECURRENTE":
        return None
    encontrado = _ID_RECURRENTE.fullmatch(t["id"])
    assert encontrado is not None  # ya lo ha comprobado `_origen`
    return Mes.desde_texto(encontrado.group(2))


def _lista(datos: Mapping[str, Any], clave: str) -> list[Any]:
    lista = datos[clave]
    if not isinstance(lista, list):
        raise ArchivoNoValido(MOTIVO_ESTRUCTURA)
    return lista


# --- La cabecera -------------------------------------------------------------------------------


def _validar_cabecera(datos: object) -> datetime:
    if not isinstance(datos, dict) or set(datos) != _RAIZ:
        raise ArchivoNoValido(MOTIVO_ESTRUCTURA)
    version = datos["formatVersion"]
    if type(version) is int and version > FORMAT_VERSION_ACTUAL:
        raise ArchivoNoValido(MOTIVO_VERSION_NUEVA)
    if type(version) is not int or version not in VERSIONES_ACEPTADAS or datos["app"] != APP:
        raise ArchivoNoValido(MOTIVO_ESTRUCTURA)
    exportado_en = _instante(datos["exportadoEn"])
    if exportado_en is None:
        raise ArchivoNoValido(MOTIVO_ESTRUCTURA)
    return exportado_en


def _instante(valor: object) -> datetime | None:
    if not isinstance(valor, str) or not _INSTANTE.fullmatch(valor):
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None


# --- Cada tipo de elemento ---------------------------------------------------------------------


def _es_transaccion_valida(t: object) -> bool:
    if not _campos(t, _CAMPOS_TRANSACCION, _OBLIGATORIOS_TRANSACCION):
        return False
    assert isinstance(t, dict)
    return (
        _es_fecha(t["fecha"]) is not None
        and _importe(t["importeCentimos"])
        and t["moneda"] == "EUR"
        and _en(t["metodoPago"], METODOS_DE_PAGO)
        and _tipo_categoria_y_naturaleza(t)
        and _etiquetas(t["etiquetas"])
        and ("nota" not in t or _texto(t["nota"], MAX_NOTA, multilinea=True))
        and _origen(t)
    )


def _origen(t: Elemento) -> bool:
    id_, origen = t["id"], t["origen"]
    if not isinstance(id_, str) or not _ID_SEGURO.fullmatch(id_) or not _en(origen, ORIGENES):
        return False
    prefijo = _PREFIJO_POR_ORIGEN.get(origen)
    if prefijo is None and id_.startswith(_PREFIJOS_DEL_SISTEMA):
        return False
    if prefijo is not None and not id_.startswith(prefijo):
        return False
    if origen == "RECURRENTE" and not _es_id_recurrente(id_):
        return False
    if origen in _ORIGENES_DEL_CLIENTE and not es_uuid_v4(id_):
        return False
    return _origen_id(t.get("origenId"), origen, id_)


def _origen_id(origen_id: object, origen: str, id_: str) -> bool:
    if origen == "MANUAL":
        return origen_id is None
    if not isinstance(origen_id, str) or not _ID_SEGURO.fullmatch(origen_id):
        return False
    if origen == "PLANTILLA":
        return es_uuid_v4(origen_id)
    return origen != "TICKET" or origen_id == id_


def _es_id_recurrente(id_: str) -> bool:
    encontrado = _ID_RECURRENTE.fullmatch(id_)
    return (
        encontrado is not None
        and es_uuid_v4(encontrado.group(1))
        and _es_mes(encontrado.group(2)) is not None
    )


def _es_plantilla_valida(p: object) -> bool:
    if not _campos(p, _CAMPOS_PLANTILLA, _OBLIGATORIOS_PLANTILLA):
        return False
    assert isinstance(p, dict)
    return (
        _es_uuid(p["id"])
        and _texto(p["nombre"], MAX_NOMBRE, multilinea=False)
        and _tipo_categoria_y_naturaleza(p)
        and _etiquetas(p["etiquetas"])
        and _entero_entre(p["orden"], 0, MAX_ORDEN)
        and ("importeCentimos" not in p or _importe(p["importeCentimos"]))
        and ("metodoPago" not in p or _en(p["metodoPago"], METODOS_DE_PAGO))
    )


def _es_presupuesto_valido(p: object) -> bool:
    if not _campos(p, _CAMPOS_PRESUPUESTO, _OBLIGATORIOS_PRESUPUESTO):
        return False
    assert isinstance(p, dict)
    return (
        _en(p["categoria"], CATEGORIAS_GASTO)
        and _importe(p["limiteMensualCentimos"])
        and ("ultimoMesAvisado" not in p or _es_mes(p["ultimoMesAvisado"]) is not None)
    )


def _es_recurrente_valido(r: object) -> bool:
    if not _campos(r, _CAMPOS_RECURRENTE, _OBLIGATORIOS_RECURRENTE):
        return False
    assert isinstance(r, dict)
    return (
        _es_uuid(r["id"])
        and _texto(r["nombre"], MAX_NOMBRE, multilinea=False)
        and _importe(r["importeCentimos"])
        and r["moneda"] == "EUR"
        and _en(r["metodoPago"], METODOS_DE_PAGO)
        and _tipo_categoria_y_naturaleza(r)
        and _entero_entre(r["diaDelMes"], 1, 31)
        and isinstance(r["activo"], bool)
        and _etiquetas(r["etiquetas"])
        and _generacion(r)
    )


def _generacion(r: Elemento) -> bool:
    """`ultimoMesGenerado` y `fechaGenerada` van juntos, y la fecha es de ese mes."""
    if ("ultimoMesGenerado" in r) != ("fechaGenerada" in r):
        return False
    if "ultimoMesGenerado" not in r:
        return True
    mes = _es_mes(r["ultimoMesGenerado"])
    fecha = _es_fecha(r["fechaGenerada"])
    return mes is not None and fecha is not None and mes.contiene(fecha)


# --- Piezas ------------------------------------------------------------------------------------


def _campos(elemento: object, admitidos: frozenset[str], obligatorios: frozenset[str]) -> bool:
    return isinstance(elemento, dict) and obligatorios <= set(elemento) <= admitidos


def _en(valor: object, admitidos: Collection[str]) -> bool:
    """Solo un texto puede estar en una lista de códigos (una lista no se puede ni buscar)."""
    return isinstance(valor, str) and valor in admitidos


def _tipo_categoria_y_naturaleza(elemento: Elemento) -> bool:
    tipo = elemento["tipo"]
    categoria = elemento["categoria"]
    naturaleza = elemento.get("naturalezaGasto")
    if tipo == "GASTO":
        return _en(categoria, CATEGORIAS_GASTO) and _en(naturaleza, NATURALEZAS)
    if tipo == "INGRESO":
        return _en(categoria, CATEGORIAS_INGRESO) and "naturalezaGasto" not in elemento
    return False


def _importe(valor: object) -> bool:
    return _entero_entre(valor, 1, MAX_IMPORTE)


def _entero_entre(valor: object, minimo: int, maximo: int) -> bool:
    # type() y no isinstance(): True no es un número.
    return type(valor) is int and minimo <= valor <= maximo


def _texto(valor: object, maximo: int, *, multilinea: bool) -> bool:
    return (
        isinstance(valor, str)
        and 1 <= len(valor) <= maximo
        and valor == valor.strip()
        and not tiene_caracteres_prohibidos(valor, multilinea=multilinea)
    )


def _etiquetas(valor: object) -> bool:
    return (
        isinstance(valor, list)
        and len(valor) <= MAX_ETIQUETAS
        and all(isinstance(e, str) and _ETIQUETA.fullmatch(e) for e in valor)
        and len(set(valor)) == len(valor)
    )


def _es_uuid(valor: object) -> bool:
    return isinstance(valor, str) and es_uuid_v4(valor)


def _es_fecha(valor: object) -> date | None:
    if not isinstance(valor, str) or not _FECHA.fullmatch(valor):
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        return None


def _es_mes(valor: object) -> Mes | None:
    try:
        return Mes.desde_texto(valor)
    except MesInvalido:
        return None


_REGLAS: Mapping[str, _Regla] = {
    "transacciones": _Regla(None, _es_transaccion_valida, _mes_del_id_recurrente, "id"),
    "plantillas": _Regla(MAX_PLANTILLAS, _es_plantilla_valida, lambda _: None, "id"),
    "presupuestos": _Regla(
        MAX_PRESUPUESTOS, _es_presupuesto_valido, _mes_de_campo("ultimoMesAvisado"), "categoria"
    ),
    "recurrentes": _Regla(
        MAX_RECURRENTES, _es_recurrente_valido, _mes_de_campo("ultimoMesGenerado"), "id"
    ),
}
