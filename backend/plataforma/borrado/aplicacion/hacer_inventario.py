"""Caso de uso: inventario de lo que hay de una persona, sin borrar nada (`--simular`, ADR 0027)."""

from collections.abc import Sequence

from plataforma.borrado.aplicacion.archivos import ArchivosDelUsuario
from plataforma.borrado.aplicacion.colas import ColasConMensajes
from plataforma.borrado.aplicacion.cuenta import CuentaDelUsuario
from plataforma.borrado.aplicacion.datos import DatosDelUsuario
from plataforma.borrado.aplicacion.inventario import Inventario, por_tipo
from plataforma.borrado.aplicacion.suscripciones import SuscripcionesDelUsuario
from plataforma.borrado.aplicacion.usuario import validar_usuario


class HacerInventario:
    def __init__(
        self,
        datos: DatosDelUsuario,
        archivos: Sequence[ArchivosDelUsuario],
        suscripciones: SuscripcionesDelUsuario,
        cuenta: CuentaDelUsuario,
        colas: ColasConMensajes,
    ) -> None:
        self._datos = datos
        self._archivos = archivos
        self._suscripciones = suscripciones
        self._cuenta = cuenta
        self._colas = colas

    def ejecutar(self, usuario_id: str) -> Inventario:
        usuario_id = validar_usuario(usuario_id)
        return Inventario(
            usuario=usuario_id,
            cuenta=self._cuenta.existe(usuario_id),
            items_por_tipo=por_tipo(self._datos.claves(usuario_id)),
            archivos={a.nombre: len(a.claves(usuario_id)) for a in self._archivos},
            suscripciones=self._suscripciones.buscar(usuario_id),
            colas_con_mensajes=self._colas.con_mensajes(),
        )
