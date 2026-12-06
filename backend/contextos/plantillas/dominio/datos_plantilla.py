"""DatosPlantilla: los campos que escribe la persona, al crear y al editar una plantilla.

Mismas reglas por tipo que una transacción (categoría del tipo, naturaleza solo en gastos),
porque de una plantilla sale una transacción. Dos diferencias (ADR 0012):
- `importe` y `metodo_pago` son opcionales: sin importe, registrar abre el formulario con lo
  demás relleno; sin método, el cliente usa el último método empleado.
- Lleva `nombre` (lo que se ve en el botón) y `orden` (su posición), y no lleva fecha ni nota.

Dos formas de crearlo, como DatosTransaccion:
- `desde_valores(...)`: desde los valores del borde (JSON ya leído). Normaliza nombre y
  etiquetas, y devuelve **todos** los errores a la vez.
- El constructor, con tipos del dominio. Comprueba las mismas invariantes, para que no se
  pueda crear un DatosPlantilla inválido por ningún camino (p. ej. desde el repositorio).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from compartido.dinero import Dinero
from compartido.texto import tiene_caracteres_prohibidos
from contextos.plantillas.dominio.categoria import Categoria, categorias_de
from contextos.plantillas.dominio.errores import ErrorDeCampo, PlantillaInvalida
from contextos.plantillas.dominio.etiquetas import (
    MAX_ETIQUETAS,
    EtiquetaInvalida,
    es_etiqueta_normalizada,
    normalizar_etiquetas,
)
from contextos.plantillas.dominio.metodo_pago import MetodoPago
from contextos.plantillas.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.plantillas.dominio.tipo import Tipo

MONEDA = "EUR"
IMPORTE_MINIMO_CENTIMOS = 1
IMPORTE_MAXIMO_CENTIMOS = 100_000_000  # 1.000.000,00 €, como una transacción
MAX_NOMBRE = 40
ORDEN_MINIMO = 0
ORDEN_MAXIMO = 999


@dataclass(frozen=True, slots=True)
class DatosPlantilla:
    nombre: str
    tipo: Tipo
    importe: Dinero | None
    categoria: Categoria
    metodo_pago: MetodoPago | None
    naturaleza_gasto: NaturalezaGasto | None
    etiquetas: tuple[str, ...]
    orden: int

    def __post_init__(self) -> None:
        errores = [
            *_errores_nombre_normalizado(self.nombre),
            *_errores_importe(self.importe),
            *_errores_categoria_del_tipo(self.tipo, self.categoria),
            *_errores_naturaleza_del_tipo(self.tipo, self.naturaleza_gasto),
            *_errores_etiquetas_normalizadas(self.etiquetas),
            *_errores_orden(self.orden),
        ]
        if errores:
            raise PlantillaInvalida(tuple(errores))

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
        etiquetas: object,
        orden: object,
    ) -> DatosPlantilla:
        errores: list[ErrorDeCampo] = []

        nombre_leido = _leer_nombre(nombre, errores)
        tipo_leido = _leer_enum(Tipo, tipo, "tipo", errores)
        importe = _leer_importe(importe_centimos, errores)
        categoria_leida = _leer_enum(Categoria, categoria, "categoria", errores)
        if tipo_leido is not None and categoria_leida is not None:
            errores.extend(_errores_categoria_del_tipo(tipo_leido, categoria_leida))
        metodo_leido = None
        if metodo_pago is not None:
            metodo_leido = _leer_enum(MetodoPago, metodo_pago, "metodo_pago", errores)
        naturaleza_leida = None
        if naturaleza_gasto is not None:
            naturaleza_leida = _leer_enum(
                NaturalezaGasto, naturaleza_gasto, "naturaleza_gasto", errores
            )
        if tipo_leido is not None and (naturaleza_gasto is None or naturaleza_leida is not None):
            errores.extend(_errores_naturaleza_del_tipo(tipo_leido, naturaleza_leida))
        etiquetas_leidas = _leer_etiquetas(etiquetas, errores)
        orden_leido = _leer_orden(orden, errores)

        if errores:
            raise PlantillaInvalida(tuple(errores))
        # Sin errores, ninguno es None (salvo importe, método y naturaleza, que pueden serlo).
        assert nombre_leido is not None and tipo_leido is not None
        assert categoria_leida is not None and orden_leido is not None
        return cls(
            nombre=nombre_leido,
            tipo=tipo_leido,
            importe=importe,
            categoria=categoria_leida,
            metodo_pago=metodo_leido,
            naturaleza_gasto=naturaleza_leida,
            etiquetas=etiquetas_leidas,
            orden=orden_leido,
        )


# --- Lectura de los valores del borde (añaden a `errores` y devuelven None si fallan) ----


def _leer_nombre(valor: object, errores: list[ErrorDeCampo]) -> str | None:
    if not isinstance(valor, str):
        errores.append(ErrorDeCampo("nombre", "Debe ser un texto."))
        return None
    nombre = valor.strip()
    errores_nombre = _errores_nombre_normalizado(nombre)
    if errores_nombre:
        errores.extend(errores_nombre)
        return None
    return nombre


def _leer_enum[E: StrEnum](
    enum: type[E], valor: object, campo: str, errores: list[ErrorDeCampo]
) -> E | None:
    if isinstance(valor, str) and valor in enum.__members__.values():
        return enum(valor)
    errores.append(ErrorDeCampo(campo, f"Debe ser uno de: {', '.join(enum)}."))
    return None


def _leer_importe(valor: object, errores: list[ErrorDeCampo]) -> Dinero | None:
    if valor is None:
        return None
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


def _leer_orden(valor: object, errores: list[ErrorDeCampo]) -> int | None:
    if valor is None:
        return ORDEN_MINIMO
    errores_orden = _errores_orden(valor)
    if errores_orden:
        errores.extend(errores_orden)
        return None
    assert type(valor) is int
    return valor


# --- Invariantes (las comparten el constructor y desde_valores) ---------------------------


def _errores_nombre_normalizado(nombre: object) -> list[ErrorDeCampo]:
    # isinstance antes de nada: un ítem corrupto puede traer un nombre que no es texto.
    if (
        not isinstance(nombre, str)
        or not nombre
        or nombre != nombre.strip()
        or len(nombre) > MAX_NOMBRE
    ):
        return [
            ErrorDeCampo(
                "nombre", f"Debe tener de 1 a {MAX_NOMBRE} caracteres, sin espacios a los lados."
            )
        ]
    if tiene_caracteres_prohibidos(nombre, multilinea=False):
        return [ErrorDeCampo("nombre", "Debe ser una sola línea, sin caracteres de control.")]
    return []


def _errores_importe_centimos(centimos: int) -> list[ErrorDeCampo]:
    if not IMPORTE_MINIMO_CENTIMOS <= centimos <= IMPORTE_MAXIMO_CENTIMOS:
        # Sin el importe en el mensaje: puede acabar en los logs.
        return [
            ErrorDeCampo("importe_centimos", "Debe ser mayor que 0 y como máximo 1.000.000,00 €.")
        ]
    return []


def _errores_importe(importe: Dinero | None) -> list[ErrorDeCampo]:
    if importe is None:
        return []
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


def _errores_orden(orden: object) -> list[ErrorDeCampo]:
    # type() y no isinstance(): True no es la posición 1.
    if type(orden) is not int or not ORDEN_MINIMO <= orden <= ORDEN_MAXIMO:
        return [ErrorDeCampo("orden", f"Debe ser un entero de {ORDEN_MINIMO} a {ORDEN_MAXIMO}.")]
    return []
