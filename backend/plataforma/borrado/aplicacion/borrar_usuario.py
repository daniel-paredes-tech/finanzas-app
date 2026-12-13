"""Caso de uso: borrar todo lo de una persona (`--confirmar`, ADR 0027).

Orden:

1. **Desactivar** la cuenta y cerrar sus sesiones: que no pueda entrar (ni escribir) mientras
   se borra. Su access token sigue valiendo hasta que caduca (1 h).
2. **Dar de baja** su suscripción de email (su dirección vive ahí).
3. **Borrar sus archivos** (`<sub>/` en tickets e importaciones).
4. **Borrar sus ítems por rondas.** Borrar un `TX#` publica `TransaccionEliminada` (outbox) y
   los proyectores escriben después lápidas, el resumen recalculado, su copia en resumen-ia...
   Se repite hasta ver la tabla vacía **dos veces seguidas**, con una espera entre medias. Si
   tras `MAX_RONDAS` sigue habiendo ítems, `BorradoIncompleto`.
5. **Borrar la cuenta**, lo último: si algo falla antes, se puede repetir el borrado entero
   (la cuenta sigue ahí, desactivada).
6. Avisar de lo que no se puede borrar por persona: colas de fallidos con mensajes y
   suscripciones compartidas, sin filtro o pendientes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from plataforma.borrado.aplicacion.archivos import ArchivosDelUsuario
from plataforma.borrado.aplicacion.colas import ColasDeFallidos
from plataforma.borrado.aplicacion.cuenta import CuentaDelUsuario
from plataforma.borrado.aplicacion.datos import DatosDelUsuario
from plataforma.borrado.aplicacion.espera import Espera
from plataforma.borrado.aplicacion.suscripciones import (
    SuscripcionesDelUsuario,
    SuscripcionesEncontradas,
)
from plataforma.borrado.aplicacion.usuario import validar_usuario

MAX_RONDAS = 10
RONDAS_VACIAS_SEGUIDAS = 2
# Lo que tardan, con holgura, el stream, el publicador, EventBridge y un proyector.
SEGUNDOS_ENTRE_RONDAS = 20.0


class BorradoIncompleto(Exception):
    """Siguen apareciendo ítems tras `MAX_RONDAS`: algo sigue escribiendo (¿la persona?)."""

    def __init__(self, quedan: int) -> None:
        super().__init__(f"Quedan {quedan} ítems tras {MAX_RONDAS} rondas.")
        self.quedan = quedan


@dataclass(frozen=True, slots=True)
class InformeDeBorrado:
    items_borrados: int
    rondas: int
    archivos_borrados: dict[str, int]
    suscripciones_dadas_de_baja: int
    cuenta_borrada: bool
    suscripciones_sin_borrar: SuscripcionesEncontradas  # compartidas, sin filtro, pendientes
    colas_con_mensajes: dict[str, int]


class BorrarUsuario:
    def __init__(
        self,
        datos: DatosDelUsuario,
        archivos: Sequence[ArchivosDelUsuario],
        suscripciones: SuscripcionesDelUsuario,
        cuenta: CuentaDelUsuario,
        colas: ColasDeFallidos,
        espera: Espera,
    ) -> None:
        self._datos = datos
        self._archivos = archivos
        self._suscripciones = suscripciones
        self._cuenta = cuenta
        self._colas = colas
        self._espera = espera

    def ejecutar(self, usuario_id: str) -> InformeDeBorrado:
        usuario_id = validar_usuario(usuario_id)

        tiene_cuenta = self._cuenta.existe(usuario_id)
        if tiene_cuenta:
            self._cuenta.desactivar(usuario_id)

        encontradas = self._suscripciones.buscar(usuario_id)
        for arn in encontradas.propias:
            self._suscripciones.dar_de_baja(arn)

        archivos_borrados: dict[str, int] = {}
        for archivos in self._archivos:
            claves = archivos.claves(usuario_id)
            archivos.borrar(claves)
            archivos_borrados[archivos.nombre] = len(claves)

        items_borrados, rondas = self._borrar_items(usuario_id)

        if tiene_cuenta:
            self._cuenta.borrar(usuario_id)

        return InformeDeBorrado(
            items_borrados=items_borrados,
            rondas=rondas,
            archivos_borrados=archivos_borrados,
            suscripciones_dadas_de_baja=len(encontradas.propias),
            cuenta_borrada=tiene_cuenta,
            suscripciones_sin_borrar=SuscripcionesEncontradas(
                (), encontradas.compartidas, encontradas.sin_filtro, encontradas.pendientes
            ),
            colas_con_mensajes=self._colas.con_mensajes(),
        )

    def _borrar_items(self, usuario_id: str) -> tuple[int, int]:
        borrados = rondas = vacias = 0
        while True:
            claves = self._datos.claves(usuario_id)
            if claves:
                if rondas >= MAX_RONDAS:
                    raise BorradoIncompleto(len(claves))
                self._datos.borrar(usuario_id, claves)
                borrados += len(claves)
                rondas += 1
                vacias = 0
            else:
                vacias += 1
                if vacias >= RONDAS_VACIAS_SEGUIDAS:
                    return borrados, rondas
            self._espera(SEGUNDOS_ENTRE_RONDAS)
