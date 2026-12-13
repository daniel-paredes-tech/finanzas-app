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
5. **Verificación final** (revisión de arquitectura de la etapa 9, B1): esperar
   `SEGUNDOS_VERIFICACION_FINAL` (cubre los reintentos asíncronos de Lambda, al minuto y a los
   2 minutos) y volver a mirar ítems y archivos. Si aparece algo (un reintento, una subida con
   el token que aún vale), se borra y se verifica otra vez, hasta `MAX_VERIFICACIONES`.
6. **Borrar la cuenta**, lo último: si algo falla antes, se puede repetir el borrado entero
   (la cuenta sigue ahí, desactivada).
7. Avisar de lo que no se puede borrar por persona: colas con mensajes pendientes y
   suscripciones compartidas, sin filtro, no estándar o pendientes. Los reintentos de
   EventBridge duran hasta 24 h: por eso el informe pide repetir la simulación más tarde.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from plataforma.borrado.aplicacion.archivos import ArchivosDelUsuario
from plataforma.borrado.aplicacion.colas import ColasConMensajes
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
# Los reintentos asíncronos de Lambda llegan al minuto y a los 2 minutos de un fallo.
SEGUNDOS_VERIFICACION_FINAL = 300.0
MAX_VERIFICACIONES = 3


class BorradoIncompleto(Exception):
    """Siguen apareciendo ítems o archivos: algo sigue escribiendo (¿la persona, un reintento?)."""

    def __init__(self, quedan: int) -> None:
        super().__init__(f"Siguen apareciendo datos ({quedan} ítems o archivos).")
        self.quedan = quedan


@dataclass(frozen=True, slots=True)
class InformeDeBorrado:
    items_borrados: int
    rondas: int
    verificaciones: int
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
        colas: ColasConMensajes,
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

        archivos_borrados = {archivos.nombre: 0 for archivos in self._archivos}
        items_borrados = rondas = verificaciones = 0
        while True:
            for archivos in self._archivos:
                archivos_borrados[archivos.nombre] += self._borrar_archivos(archivos, usuario_id)
            borrados, rondas = self._borrar_items(usuario_id, rondas)
            items_borrados += borrados
            self._espera(SEGUNDOS_VERIFICACION_FINAL)
            verificaciones += 1
            quedan = self._lo_que_queda(usuario_id)
            if not quedan:
                break
            if verificaciones >= MAX_VERIFICACIONES:
                raise BorradoIncompleto(quedan)

        if tiene_cuenta:
            self._cuenta.borrar(usuario_id)

        return InformeDeBorrado(
            items_borrados=items_borrados,
            rondas=rondas,
            verificaciones=verificaciones,
            archivos_borrados=archivos_borrados,
            suscripciones_dadas_de_baja=len(encontradas.propias),
            cuenta_borrada=tiene_cuenta,
            suscripciones_sin_borrar=SuscripcionesEncontradas(
                (),
                encontradas.compartidas,
                encontradas.sin_filtro,
                encontradas.pendientes,
                encontradas.no_estandar,
            ),
            colas_con_mensajes=self._colas.con_mensajes(),
        )

    @staticmethod
    def _borrar_archivos(archivos: ArchivosDelUsuario, usuario_id: str) -> int:
        claves = archivos.claves(usuario_id)
        if claves:
            archivos.borrar(claves)
        return len(claves)

    def _lo_que_queda(self, usuario_id: str) -> int:
        return len(self._datos.claves(usuario_id)) + sum(
            len(archivos.claves(usuario_id)) for archivos in self._archivos
        )

    def _borrar_items(self, usuario_id: str, rondas: int) -> tuple[int, int]:
        """(ítems borrados, rondas acumuladas). `MAX_RONDAS` cuenta las de todo el borrado."""
        borrados = vacias = 0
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
