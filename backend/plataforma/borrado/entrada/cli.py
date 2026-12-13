"""Línea de comandos del borrado: `python -m plataforma.borrado <sub> [--simular | --confirmar]`.

La lanza `scripts/borrar-usuario.sh` (ADR 0027). Por defecto **simula**: muestra lo que hay y
no borra nada. Con `--confirmar` lo muestra, pide escribir BORRAR y solo entonces borra.

Solo traduce: argumentos → caso de uso → texto. Escribe recuentos, nunca contenidos (importes,
notas, emails).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from plataforma.borrado.aplicacion.borrar_usuario import (
    BorradoIncompleto,
    BorrarUsuario,
    InformeDeBorrado,
)
from plataforma.borrado.aplicacion.hacer_inventario import HacerInventario
from plataforma.borrado.aplicacion.inventario import Inventario
from plataforma.borrado.aplicacion.suscripciones import SuscripcionesEncontradas
from plataforma.borrado.aplicacion.usuario import UsuarioNoValido, validar_usuario

CORRECTO = 0
ABORTADO = 1
ARGUMENTOS_NO_VALIDOS = 2
PALABRA_DE_CONFIRMACION = "BORRAR"
USO = "Uso: scripts/borrar-usuario.sh <sub> [--simular | --confirmar]"
NOTA_IDEMPOTENCIA = (
    "Recuerda: finanzas-idempotencia guarda 24 h la respuesta de cada alta (con su importe y su "
    "nota) y no se puede buscar por persona: caduca sola (docs/producto.md, «Privacidad»)."
)

# Cuándo repetir la simulación (revisión de la etapa 9, B1 y R3): cuando caduca el último access
# token de la persona (60 min en finanzas-web) y cuando acaban los reintentos de EventBridge.
REPETIR_TRAS = (timedelta(hours=1), timedelta(hours=24))

Preguntar = Callable[[str], str]
Escribir = Callable[[str], None]
Ahora = Callable[[], datetime]


def ejecutar(
    argumentos: Sequence[str],
    inventario: HacerInventario,
    borrar: BorrarUsuario,
    preguntar: Preguntar,
    escribir: Escribir,
    ahora: Ahora = datetime.now,
) -> int:
    try:
        usuario, confirmar = _leer_argumentos(argumentos)
    except UsuarioNoValido as error:
        escribir(f"{error}\n{USO}")
        return ARGUMENTOS_NO_VALIDOS
    except ValueError as error:
        escribir(f"{error}\n{USO}")
        return ARGUMENTOS_NO_VALIDOS

    hay = inventario.ejecutar(usuario)
    if hay.vacio:
        escribir(f"No hay nada que borrar de {usuario}.")
        _escribir_avisos(escribir, hay.suscripciones, hay.colas_con_mensajes)
        return CORRECTO
    _escribir_inventario(escribir, hay)

    if not confirmar:
        escribir("Simulación: no se ha borrado nada. Para borrar, añade --confirmar.")
        return CORRECTO

    respuesta = preguntar(f"Escribe {PALABRA_DE_CONFIRMACION} para borrar todo lo anterior: ")
    if respuesta != PALABRA_DE_CONFIRMACION:
        escribir("Cancelado: no se ha borrado nada.")
        return ABORTADO

    try:
        informe = borrar.ejecutar(usuario)
    except BorradoIncompleto as error:
        escribir(
            f"Borrado incompleto: {error} La cuenta sigue desactivada, pero no borrada: "
            "repite el borrado cuando nadie la esté usando."
        )
        return ABORTADO
    _escribir_informe(escribir, informe)
    momentos = " y del ".join((ahora() + tras).strftime("%d/%m/%Y %H:%M") for tras in REPETIR_TRAS)
    escribir(
        f"Repite la simulación (sin --confirmar) a partir del {momentos}: cuando caduca su último "
        "token y cuando acaban los reintentos de EventBridge. Debe decir que no hay nada."
    )
    return CORRECTO


def _leer_argumentos(argumentos: Sequence[str]) -> tuple[str, bool]:
    opciones = [a for a in argumentos if a.startswith("--")]
    posicionales = [a for a in argumentos if not a.startswith("--")]
    if len(posicionales) != 1:
        raise ValueError("Indica exactamente un sub.")
    if not set(opciones) <= {"--simular", "--confirmar"} or len(opciones) > 1:
        raise ValueError("Opciones: --simular (por defecto) o --confirmar, no las dos.")
    return validar_usuario(posicionales[0]), opciones == ["--confirmar"]


def _escribir_inventario(escribir: Escribir, hay: Inventario) -> None:
    tipos = ", ".join(f"{tipo} {n}" for tipo, n in hay.items_por_tipo.items())
    archivos = ", ".join(f"{nombre} {n}" for nombre, n in hay.archivos.items())
    escribir(f"Persona: {hay.usuario}")
    escribir(f"- Cuenta de Cognito: {'sí' if hay.cuenta else 'no'}")
    escribir(f"- finanzas-datos: {hay.total_items} ítems" + (f" ({tipos})" if tipos else ""))
    escribir(f"- Archivos: {archivos or 'ninguno'}")
    escribir(f"- Suscripciones de email suyas: {len(hay.suscripciones.propias)}")
    _escribir_avisos(escribir, hay.suscripciones, hay.colas_con_mensajes)


def _escribir_informe(escribir: Escribir, informe: InformeDeBorrado) -> None:
    archivos = ", ".join(f"{nombre} {n}" for nombre, n in informe.archivos_borrados.items())
    escribir("Borrado terminado:")
    escribir(
        f"- {informe.items_borrados} ítems en {informe.rondas} rondas y "
        f"{informe.verificaciones} verificaciones finales"
    )
    escribir(f"- Archivos: {archivos or 'ninguno'}")
    escribir(f"- Suscripciones dadas de baja: {informe.suscripciones_dadas_de_baja}")
    escribir(f"- Cuenta de Cognito borrada: {'sí' if informe.cuenta_borrada else 'no tenía'}")
    _escribir_avisos(escribir, informe.suscripciones_sin_borrar, informe.colas_con_mensajes)
    escribir(NOTA_IDEMPOTENCIA)


def _escribir_avisos(
    escribir: Escribir, suscripciones: SuscripcionesEncontradas, colas: dict[str, int]
) -> None:
    if suscripciones.compartidas:
        escribir(
            f"AVISO: {suscripciones.compartidas} suscripción(es) filtran por esta persona y "
            "alguna más: no se tocan. Revisa su filtro a mano."
        )
    if suscripciones.sin_filtro:
        escribir(
            f"AVISO: {suscripciones.sin_filtro} suscripción(es) sin filtro reciben los avisos "
            "de todos (ADR 0022). Revísalas."
        )
    if suscripciones.no_estandar:
        escribir(
            f"AVISO: {suscripciones.no_estandar} suscripción(es) con un filtro no estándar "
            "(p. ej. exists o prefix) podrían recibir los avisos de todos (ADR 0022). Revísalas."
        )
    if suscripciones.pendientes:
        escribir(
            f"AVISO: {suscripciones.pendientes} suscripción(es) sin confirmar: no se pueden "
            "dar de baja; SNS las borra solas si nadie las confirma."
        )
    for cola, mensajes in colas.items():
        escribir(
            f"AVISO: {cola} tiene {mensajes} mensaje(s) pendientes: pueden ser de esta persona "
            "(los de una cola de trabajo escribirían sus datos después del borrado; los de "
            "fallidos caducan a los 4 días y no se deben reinyectar)."
        )
