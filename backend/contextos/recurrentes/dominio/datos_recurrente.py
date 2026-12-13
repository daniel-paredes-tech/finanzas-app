"""DatosRecurrente: los campos que escribe la persona, al crear y al editar un recurrente.

Mismas reglas por tipo que una transacción (categoría del tipo, naturaleza solo en gastos),
porque de un recurrente sale una transacción cada mes. Importe y método son obligatorios: nadie
está delante para completarlos. El `nombre` (mismas reglas que el de una plantilla) será la
`nota` de cada transacción, y las `etiquetas` (normalizadas como en transacciones, mantenimiento
02) irán en cada una.

Como DatosPlantilla: `desde_valores(...)` lee los valores del borde y devuelve **todos** los
errores a la vez; el constructor comprueba las mismas invariantes con tipos del dominio.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from compartido.texto import tiene_caracteres_prohibidos
from contextos.recurrentes.dominio.calendario import DIA_MAXIMO, DIA_MINIMO
from contextos.recurrentes.dominio.categoria import Categoria, categorias_de
from contextos.recurrentes.dominio.errores import ErrorDeCampo, RecurrenteInvalido
from contextos.recurrentes.dominio.etiquetas import (
    MAX_ETIQUETAS,
    EtiquetaInvalida,
    es_etiqueta_normalizada,
    normalizar_etiquetas,
)
from contextos.recurrentes.dominio.metodo_pago import MetodoPago
from contextos.recurrentes.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.recurrentes.dominio.tipo import Tipo

MONEDA = "EUR"
IMPORTE_MINIMO_CENTIMOS = 1
IMPORTE_MAXIMO_CENTIMOS = 100_000_000  # 1.000.000,00 €, como una transacción
MAX_NOMBRE = 40


@dataclass(frozen=True, slots=True)
class DatosRecurrente:
    nombre: str
    tipo: Tipo
    importe_centimos: int
    categoria: Categoria
    metodo_pago: MetodoPago
    naturaleza_gasto: NaturalezaGasto | None
    dia_del_mes: int
    activo: bool
    # Con valor por defecto y al final: los recurrentes de antes no tenían etiquetas.
    etiquetas: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        errores = [
            *_errores_nombre(self.nombre),
            *_errores_importe(self.importe_centimos),
            *_errores_enum(MetodoPago, self.metodo_pago, "metodo_pago"),
            *_errores_categoria_del_tipo(self.tipo, self.categoria),
            *_errores_naturaleza_del_tipo(self.tipo, self.naturaleza_gasto),
            *_errores_dia(self.dia_del_mes),
            *_errores_activo(self.activo),
            *_errores_etiquetas_normalizadas(self.etiquetas),
        ]
        if errores:
            raise RecurrenteInvalido(tuple(errores))

    @classmethod
    def desde_valores(
        cls,
        *,
        nombre: object,
        tipo: object,
        importe_centimos: object,
        categoria: object,
        metodo_pago: object,
        naturaleza_gasto: object,
        dia_del_mes: object,
        activo: object,
        etiquetas: object = None,
    ) -> DatosRecurrente:
        errores: list[ErrorDeCampo] = []
        nombre_leido = nombre.strip() if isinstance(nombre, str) else nombre
        errores.extend(_errores_nombre(nombre_leido))
        tipo_leido = _leer_enum(Tipo, tipo, "tipo", errores)
        errores.extend(_errores_importe(importe_centimos))
        categoria_leida = _leer_enum(Categoria, categoria, "categoria", errores)
        if tipo_leido is not None and categoria_leida is not None:
            errores.extend(_errores_categoria_del_tipo(tipo_leido, categoria_leida))
        metodo_leido = _leer_enum(MetodoPago, metodo_pago, "metodo_pago", errores)
        naturaleza_leida = None
        if naturaleza_gasto is not None:
            naturaleza_leida = _leer_enum(
                NaturalezaGasto, naturaleza_gasto, "naturaleza_gasto", errores
            )
        if tipo_leido is not None and (naturaleza_gasto is None or naturaleza_leida is not None):
            errores.extend(_errores_naturaleza_del_tipo(tipo_leido, naturaleza_leida))
        errores.extend(_errores_dia(dia_del_mes))
        errores.extend(_errores_activo(activo))
        etiquetas_leidas = _leer_etiquetas(etiquetas, errores)

        if errores:
            raise RecurrenteInvalido(tuple(errores))
        assert isinstance(nombre_leido, str) and tipo_leido is not None
        assert categoria_leida is not None and metodo_leido is not None
        assert type(importe_centimos) is int and type(dia_del_mes) is int
        assert type(activo) is bool
        return cls(
            nombre=nombre_leido,
            tipo=tipo_leido,
            importe_centimos=importe_centimos,
            categoria=categoria_leida,
            metodo_pago=metodo_leido,
            naturaleza_gasto=naturaleza_leida,
            dia_del_mes=dia_del_mes,
            activo=activo,
            etiquetas=etiquetas_leidas,
        )


def _leer_enum[E: StrEnum](
    enum: type[E], valor: object, campo: str, errores: list[ErrorDeCampo]
) -> E | None:
    if isinstance(valor, str) and valor in enum.__members__.values():
        return enum(valor)
    errores.append(ErrorDeCampo(campo, f"Debe ser uno de: {', '.join(enum)}."))
    return None


# --- Invariantes (las comparten el constructor y desde_valores) ---------------------------


def _errores_nombre(nombre: object) -> list[ErrorDeCampo]:
    if not isinstance(nombre, str) or not nombre or nombre != nombre.strip():
        return [ErrorDeCampo("nombre", f"Debe tener de 1 a {MAX_NOMBRE} caracteres.")]
    if len(nombre) > MAX_NOMBRE:
        return [ErrorDeCampo("nombre", f"Debe tener de 1 a {MAX_NOMBRE} caracteres.")]
    if tiene_caracteres_prohibidos(nombre, multilinea=False):
        return [ErrorDeCampo("nombre", "Debe ser una sola línea, sin caracteres de control.")]
    return []


def _errores_importe(importe: object) -> list[ErrorDeCampo]:
    # type() y no isinstance(): True no es 1 céntimo. Sin el valor en el mensaje.
    if type(importe) is not int or not (
        IMPORTE_MINIMO_CENTIMOS <= importe <= IMPORTE_MAXIMO_CENTIMOS
    ):
        return [
            ErrorDeCampo(
                "importe_centimos",
                f"Debe ser un entero de céntimos entre {IMPORTE_MINIMO_CENTIMOS} "
                f"y {IMPORTE_MAXIMO_CENTIMOS}.",
            )
        ]
    return []


def _errores_enum(enum: type[StrEnum], valor: object, campo: str) -> list[ErrorDeCampo]:
    if not isinstance(valor, enum):
        return [ErrorDeCampo(campo, f"Debe ser uno de: {', '.join(enum)}.")]
    return []


def _errores_categoria_del_tipo(tipo: object, categoria: object) -> list[ErrorDeCampo]:
    if not isinstance(tipo, Tipo):
        return [ErrorDeCampo("tipo", f"Debe ser uno de: {', '.join(Tipo)}.")]
    if not isinstance(categoria, Categoria) or categoria not in categorias_de(tipo):
        return [ErrorDeCampo("categoria", f"No es una categoría de {tipo.value.lower()}.")]
    return []


def _errores_naturaleza_del_tipo(tipo: object, naturaleza: object) -> list[ErrorDeCampo]:
    if tipo is Tipo.GASTO and not isinstance(naturaleza, NaturalezaGasto):
        return [ErrorDeCampo("naturaleza_gasto", "Es obligatoria en los gastos.")]
    if tipo is Tipo.INGRESO and naturaleza is not None:
        return [ErrorDeCampo("naturaleza_gasto", "Los ingresos no la llevan.")]
    return []


def _errores_dia(dia: object) -> list[ErrorDeCampo]:
    if type(dia) is not int or not DIA_MINIMO <= dia <= DIA_MAXIMO:
        return [ErrorDeCampo("dia_del_mes", f"Debe ser un entero de {DIA_MINIMO} a {DIA_MAXIMO}.")]
    return []


def _errores_activo(activo: object) -> list[ErrorDeCampo]:
    if type(activo) is not bool:
        return [ErrorDeCampo("activo", "Debe ser true o false.")]
    return []


def _leer_etiquetas(valor: object, errores: list[ErrorDeCampo]) -> tuple[str, ...]:
    try:
        return normalizar_etiquetas(valor)
    except EtiquetaInvalida as error:
        errores.extend(error.errores)
        return ()


def _errores_etiquetas_normalizadas(etiquetas: object) -> list[ErrorDeCampo]:
    if (
        not isinstance(etiquetas, tuple)
        or len(etiquetas) > MAX_ETIQUETAS
        or len(set(etiquetas)) != len(etiquetas)
        or not all(isinstance(e, str) and es_etiqueta_normalizada(e) for e in etiquetas)
    ):
        return [
            ErrorDeCampo(
                "etiquetas", f"Deben estar normalizadas, sin repetir y ser {MAX_ETIQUETAS} o menos."
            )
        ]
    return []
