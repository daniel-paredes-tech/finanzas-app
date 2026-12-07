"""Caso de uso: convertir el CSV subido en solicitudes de transacción y su informe (ADR 0020).

1. Reserva la importación para **esa versión** del archivo (su etag, que trae el evento de S3).
   Un evento repetido de una importación terminada no hace nada, salvo borrar el archivo (una
   subida tardía con la misma URL). Otro archivo mientras se procesa el primero no entra: nunca
   se mezclan dos archivos (revisión S-B1). Un evento duplicado del mismo archivo puede entrar a
   la vez, sin efectos duplicados (ver "Naturalmente idempotente").
   Un archivo sin importación se borra.
2. Lee **esa versión** del archivo (como mucho 1 MB) y la valida entera: si no vale, o si el
   archivo ya es otro (se volvió a subir), `RECHAZADA` con el motivo.
3. Por cada fila válida, su ID determinista y su `SOLICITUDTX#` (el outbox), **a ritmo
   controlado** (E4). Ya pedida por otra importación: "ya importada". Si la pidió esta misma
   (un reintento tras un fallo a medias), cuenta como nueva.
4. Una fila nueva con la fecha y el importe de un movimiento no importado es "posible duplicada":
   se avisa y se importa igual.
5. Guarda el informe y **borra el CSV** (E6).

Naturalmente idempotente: repetirlo entero da el mismo informe y no pide nada dos veces.
"""

from __future__ import annotations

from collections.abc import Callable

from contextos.importacion.aplicacion.almacen_de_archivos import (
    AlmacenDeArchivos,
    ArchivoCambiado,
    ArchivoDemasiadoGrande,
)
from contextos.importacion.aplicacion.clave_de_archivo import clave_del_archivo
from contextos.importacion.aplicacion.reloj import Reloj
from contextos.importacion.aplicacion.repositorio_huellas import RepositorioDeHuellas
from contextos.importacion.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.importacion.aplicacion.repositorio_solicitudes import (
    RepositorioDeSolicitudes,
    ResultadoDeRegistro,
)
from contextos.importacion.dominio.codificacion import decodificar
from contextos.importacion.dominio.errores import ArchivoRechazado
from contextos.importacion.dominio.extracto import Extracto, leer_extracto
from contextos.importacion.dominio.identificador import ids_de
from contextos.importacion.dominio.importacion import (
    TAMANO_MAXIMO_BYTES,
    Estado,
    Informe,
    PosibleDuplicada,
)
from contextos.importacion.dominio.solicitud import solicitud_de

PAUSA_ENTRE_SOLICITUDES = 0.1  # segundos: como mucho 10 escrituras por segundo (E4)


class ProcesarArchivo:
    def __init__(
        self,
        importaciones: RepositorioDeImportaciones,
        almacen: AlmacenDeArchivos,
        solicitudes: RepositorioDeSolicitudes,
        huellas: RepositorioDeHuellas,
        reloj: Reloj,
        dormir: Callable[[float], None],
    ) -> None:
        self._importaciones = importaciones
        self._almacen = almacen
        self._solicitudes = solicitudes
        self._huellas = huellas
        self._reloj = reloj
        self._dormir = dormir

    def ejecutar(self, usuario_id: str, id_importacion: str, etag: str) -> bool:
        """True si la ha procesado ahora; False si no había nada que hacer."""
        clave = clave_del_archivo(usuario_id, id_importacion)
        importacion = self._importaciones.obtener(usuario_id, id_importacion)
        if importacion is None:
            self._almacen.borrar(clave)
            return False
        if not self._importaciones.empezar_proceso(usuario_id, id_importacion, etag, self._reloj()):
            # Si ya terminó, lo que haya en la clave sobra. Si se está procesando otro archivo,
            # no se toca: ese proceso lo borrará al terminar (E6).
            if importacion.estado.terminada:
                self._almacen.borrar(clave)
            return False
        try:
            extracto = self._extracto(clave, etag)
        except ArchivoRechazado as rechazo:
            self._terminar(
                usuario_id, id_importacion, Estado.RECHAZADA, Informe(motivo_rechazo=str(rechazo))
            )
            return True
        informe = self._pedir_filas(usuario_id, id_importacion, extracto)
        self._terminar(usuario_id, id_importacion, Estado.COMPLETADA, informe)
        return True

    def _extracto(self, clave: str, etag: str) -> Extracto:
        try:
            datos = self._almacen.leer(clave, TAMANO_MAXIMO_BYTES, etag)
        except ArchivoDemasiadoGrande:
            raise ArchivoRechazado("El archivo pasa de 1 MB.") from None
        except ArchivoCambiado:
            raise ArchivoRechazado(
                "El archivo cambió mientras se importaba. Vuelve a importarlo."
            ) from None
        if datos is None:
            raise ArchivoRechazado("No se ha recibido el archivo. Vuelve a importarlo.")
        return leer_extracto(decodificar(datos))

    def _pedir_filas(self, usuario_id: str, id_importacion: str, extracto: Extracto) -> Informe:
        nuevas = ya_importadas = 0
        posibles: list[PosibleDuplicada] = []
        for posicion, (fila, id_tx) in enumerate(
            zip(extracto.filas, ids_de(extracto.filas), strict=True)
        ):
            if posicion > 0:
                self._dormir(PAUSA_ENTRE_SOLICITUDES)
            solicitud = solicitud_de(fila, id_tx, id_importacion)
            resultado = self._solicitudes.registrar(usuario_id, solicitud, self._reloj())
            if resultado is ResultadoDeRegistro.YA_IMPORTADA_ANTES:
                ya_importadas += 1
                continue
            nuevas += 1
            parecidas = self._huellas.parecidas(usuario_id, fila.fecha, fila.importe_centimos)
            if parecidas:
                posibles.append(
                    PosibleDuplicada(
                        fila.numero,
                        fila.fecha,
                        abs(fila.importe_centimos),
                        fila.concepto,
                        parecidas[0],
                    )
                )
        return Informe(
            filas_totales=extracto.filas_totales,
            nuevas=nuevas,
            ya_importadas=ya_importadas,
            posibles_duplicadas=tuple(posibles),
            errores=extracto.errores,
        )

    def _terminar(
        self, usuario_id: str, id_importacion: str, estado: Estado, informe: Informe
    ) -> None:
        self._importaciones.terminar(usuario_id, id_importacion, estado, informe, self._reloj())
        self._almacen.borrar(clave_del_archivo(usuario_id, id_importacion))
