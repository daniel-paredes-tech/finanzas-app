"""DatosTransaccion: los campos que escribe la persona, al registrar y al editar.

Dos formas de crearlo:
- `desde_valores(...)`: desde los valores del borde (JSON ya leído: textos, enteros, listas
  y None). Normaliza etiquetas y nota, y devuelve **todos** los errores a la vez.
- El constructor, con tipos del dominio. Comprueba las mismas invariantes, para que no se
  pueda crear un DatosTransaccion inválido por ningún camino (p. ej. desde el repositorio).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from compartido.dinero import Dinero
from contextos.transacciones.dominio.categoria import Categoria, categorias_de
from contextos.transacciones.dominio.errores import ErrorDeCampo, TransaccionInvalida
from contextos.transacciones.dominio.etiquetas import (
    MAX_ETIQUETAS,
    EtiquetaInvalida,
    es_etiqueta_normalizada,
    normalizar_etiquetas,
)
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.transacciones.dominio.tipo import Tipo

MONEDA = "EUR"
IMPORTE_MINIMO_CENTIMOS = 1
IMPORTE_MAXIMO_CENTIMOS = 100_000_000  # 1.000.000,00 €
MAX_NOTA = 500

# Solo YYYY-MM-DD: date.fromisoformat también acepta "20261203" o "2026-W49-4".
_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# Caracteres de control (salvo tabulador y saltos de línea) y los de cambio de dirección del
# texto (bidi): pueden falsear cómo se ve la nota en la web o en un CSV (seguridad, R8).
_CARACTERES_PROHIBIDOS_EN_NOTA = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]"
)


@dataclass(frozen=True, slots=True)
class DatosTransaccion:
    fecha: date
    tipo: Tipo
    importe: Dinero
    categoria: Categoria
    metodo_pago: MetodoPago
    naturaleza_gasto: NaturalezaGasto | None
    etiquetas: tuple[str, ...]
    nota: str | None

    def __post_init__(self) -> None:
        errores = [
            *_errores_importe(self.importe),
            *_errores_categoria_del_tipo(self.tipo, self.categoria),
            *_errores_naturaleza_del_tipo(self.tipo, self.naturaleza_gasto),
            *_errores_etiquetas_normalizadas(self.etiquetas),
            *_errores_nota_normalizada(self.nota),
        ]
        if errores:
            raise TransaccionInvalida(tuple(errores))

    @classmethod
    def desde_valores(
        cls,
        *,
        fecha: object,
        tipo: object,
        importe_centimos: object,
        categoria: object,
        metodo_pago: object,
        naturaleza_gasto: object,
        etiquetas: object,
        nota: object,
    ) -> DatosTransaccion:
        errores: list[ErrorDeCampo] = []

        fecha_leida = _leer_fecha(fecha, errores)
        tipo_leido = _leer_enum(Tipo, tipo, "tipo", errores)
        importe = _leer_importe(importe_centimos, errores)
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
        etiquetas_leidas = _leer_etiquetas(etiquetas, errores)
        nota_leida = _leer_nota(nota, errores)

        if errores:
            raise TransaccionInvalida(tuple(errores))
        # Sin errores, ninguno es None (salvo naturaleza y nota, que pueden serlo).
        assert fecha_leida is not None and tipo_leido is not None and importe is not None
        assert categoria_leida is not None and metodo_leido is not None
        return cls(
            fecha=fecha_leida,
            tipo=tipo_leido,
            importe=importe,
            categoria=categoria_leida,
            metodo_pago=metodo_leido,
            naturaleza_gasto=naturaleza_leida,
            etiquetas=etiquetas_leidas,
            nota=nota_leida,
        )


# --- Lectura de los valores del borde (añaden a `errores` y devuelven None si fallan) ----


def _leer_fecha(valor: object, errores: list[ErrorDeCampo]) -> date | None:
    if isinstance(valor, str) and _FECHA.fullmatch(valor):
        try:
            return date.fromisoformat(valor)
        except ValueError:
            pass  # p. ej. 2026-02-30
    elif isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    errores.append(ErrorDeCampo("fecha", "Debe ser una fecha válida con el formato YYYY-MM-DD."))
    return None


def _leer_enum[E: StrEnum](
    enum: type[E], valor: object, campo: str, errores: list[ErrorDeCampo]
) -> E | None:
    if isinstance(valor, str) and valor in enum.__members__.values():
        return enum(valor)
    errores.append(ErrorDeCampo(campo, f"Debe ser uno de: {', '.join(enum)}."))
    return None


def _leer_importe(valor: object, errores: list[ErrorDeCampo]) -> Dinero | None:
    # type() y no isinstance(): True no es 1 céntimo.
    if type(valor) is int:
        errores_importe = _errores_importe_centimos(valor)
        if not errores_importe:
            return Dinero(valor, MONEDA)
        errores.extend(errores_importe)
        return None
    errores.append(ErrorDeCampo("importe_centimos", "Debe ser un número entero de céntimos."))
    return None


def _leer_etiquetas(valor: object, errores: list[ErrorDeCampo]) -> tuple[str, ...]:
    try:
        return normalizar_etiquetas(valor)
    except EtiquetaInvalida as error:
        errores.extend(error.errores)
        return ()


def _leer_nota(valor: object, errores: list[ErrorDeCampo]) -> str | None:
    if valor is None:
        return None
    if not isinstance(valor, str):
        errores.append(ErrorDeCampo("nota", "Debe ser un texto."))
        return None
    nota = valor.strip()
    if len(nota) > MAX_NOTA:
        errores.append(ErrorDeCampo("nota", f"Como máximo {MAX_NOTA} caracteres."))
        return None
    if _CARACTERES_PROHIBIDOS_EN_NOTA.search(nota):
        errores.append(ErrorDeCampo("nota", "No admite caracteres de control."))
        return None
    return nota or None  # una nota en blanco es que no hay nota


# --- Invariantes (las comparten el constructor y desde_valores) ---------------------------


def _errores_importe_centimos(centimos: int) -> list[ErrorDeCampo]:
    if not IMPORTE_MINIMO_CENTIMOS <= centimos <= IMPORTE_MAXIMO_CENTIMOS:
        # Sin el importe en el mensaje: puede acabar en los logs.
        return [
            ErrorDeCampo("importe_centimos", "Debe ser mayor que 0 y como máximo 1.000.000,00 €.")
        ]
    return []


def _errores_importe(importe: Dinero) -> list[ErrorDeCampo]:
    if importe.moneda != MONEDA:
        return [ErrorDeCampo("importe_centimos", f"Por ahora solo se admite {MONEDA}.")]
    return _errores_importe_centimos(importe.centimos)


def _errores_categoria_del_tipo(tipo: Tipo, categoria: Categoria) -> list[ErrorDeCampo]:
    if categoria not in categorias_de(tipo):
        return [ErrorDeCampo("categoria", f"No es una categoría de {tipo.value.lower()}.")]
    return []


def _errores_naturaleza_del_tipo(
    tipo: Tipo, naturaleza: NaturalezaGasto | None
) -> list[ErrorDeCampo]:
    if tipo is Tipo.GASTO and naturaleza is None:
        return [ErrorDeCampo("naturaleza_gasto", "Un gasto debe ser FIJO o VARIABLE.")]
    if tipo is Tipo.INGRESO and naturaleza is not None:
        return [ErrorDeCampo("naturaleza_gasto", "Un ingreso no lleva naturaleza de gasto.")]
    return []


def _errores_etiquetas_normalizadas(etiquetas: tuple[str, ...]) -> list[ErrorDeCampo]:
    if (
        len(etiquetas) > MAX_ETIQUETAS
        or len(set(etiquetas)) != len(etiquetas)
        or not all(es_etiqueta_normalizada(e) for e in etiquetas)
    ):
        return [
            ErrorDeCampo(
                "etiquetas", f"Deben estar normalizadas, sin repetir y ser {MAX_ETIQUETAS} o menos."
            )
        ]
    return []


def _errores_nota_normalizada(nota: object) -> list[ErrorDeCampo]:
    if nota is None:
        return []
    # isinstance antes de nada: un ítem corrupto puede traer una nota que no es texto.
    if (
        not isinstance(nota, str)
        or not nota
        or nota != nota.strip()
        or len(nota) > MAX_NOTA
        or _CARACTERES_PROHIBIDOS_EN_NOTA.search(nota)
    ):
        return [
            ErrorDeCampo(
                "nota", f"Debe tener de 1 a {MAX_NOTA} caracteres, sin espacios a los lados."
            )
        ]
    return []
