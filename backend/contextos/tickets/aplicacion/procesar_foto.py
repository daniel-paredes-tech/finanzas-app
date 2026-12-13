"""Caso de uso: leer la foto de un ticket con la IA (ADR 0025).

1. Solo se procesa un ticket que siga `PROCESANDO`: un evento repetido no vuelve a llamar a la
   IA (que cuesta dinero). Una foto sin ticket (se eliminó antes) se borra.
2. A la IA solo le llega la imagen (docs/producto.md, "Privacidad").
3. La lectura la interpreta el dominio: legible → `PENDIENTE` con los datos; ilegible, respuesta
   inválida o foto demasiado grande → `FALLIDO`. Un fallo pasajero de la IA se propaga: la cola
   lo reintenta y el ticket sigue `PROCESANDO`.
4. La transición es condicional a la versión leída: si mientras tanto la persona confirmó o
   eliminó el ticket, gana su cambio y la lectura se descarta.
5. **La foto se borra en cuanto se ha leído** (también si queda `FALLIDO` o si ganó el cambio de
   la persona): nadie la vuelve a usar (mantenimiento 01; revisión de seguridad de la etapa 8,
   R2). Solo se borra **después** de la transición: si algo falla antes, la cola reintenta y la
   foto tiene que seguir ahí. Si el borrado fallara, el ciclo de vida del bucket la quita a los
   30 días.

Dos subidas distintas a la misma URL (antes de que caduque) pueden procesarse a la vez: solo una
transición gana y la otra se descarta, sin duplicar nada (ADR 0024).
"""

from __future__ import annotations

from datetime import date

from compartido.hora_peninsular import fecha_peninsular
from contextos.tickets.aplicacion.almacen_de_fotos import AlmacenDeFotos, FotoDemasiadoGrande
from contextos.tickets.aplicacion.clave_de_foto import clave_de_la_foto
from contextos.tickets.aplicacion.extractor import ExtractorDeTickets, LecturaImposible
from contextos.tickets.aplicacion.reloj import Reloj
from contextos.tickets.aplicacion.repositorio import RepositorioDeTickets
from contextos.tickets.dominio.datos_extraidos import DatosExtraidos
from contextos.tickets.dominio.errores import TicketNoEncontrado, VersionDistinta
from contextos.tickets.dominio.interpretacion import interpretar
from contextos.tickets.dominio.ticket import TAMANO_MAXIMO_BYTES, Estado


class ProcesarFoto:
    def __init__(
        self,
        tickets: RepositorioDeTickets,
        almacen: AlmacenDeFotos,
        extractor: ExtractorDeTickets,
        reloj: Reloj,
    ) -> None:
        self._tickets = tickets
        self._almacen = almacen
        self._extractor = extractor
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_ticket: str) -> bool:
        """True si ha leído la foto ahora; False si no había nada que hacer."""
        clave = clave_de_la_foto(usuario_id, id_ticket)
        ticket = self._tickets.obtener(usuario_id, id_ticket)
        if ticket is None:
            self._almacen.borrar(clave)
            return False
        if ticket.estado is not Estado.PROCESANDO:
            # Ya leído (evento repetido) o rellenado a mano: la foto no hace falta. Borrarla
            # otra vez no hace nada (mantenimiento 01).
            self._almacen.borrar(clave)
            return False
        ahora = self._reloj()
        try:
            foto = self._almacen.leer(clave, TAMANO_MAXIMO_BYTES)
        except FotoDemasiadoGrande:
            datos = None
        else:
            if foto is None:
                return False
            # "Hoy" para validar la fecha del ticket: el de la persona, en la España peninsular.
            datos = self._leer(foto, fecha_peninsular(ahora))
        nuevo = ticket.leido(datos, ahora) if datos is not None else ticket.fallido(ahora)
        try:
            self._tickets.guardar(usuario_id, nuevo, ticket.version)
        except (VersionDistinta, TicketNoEncontrado):
            self._almacen.borrar(clave)  # ganó el cambio de la persona: ya no hace falta
            return False
        self._almacen.borrar(clave)
        return True

    def _leer(self, foto: bytes, hoy: date) -> DatosExtraidos | None:
        try:
            lectura = self._extractor.leer(foto)
        except LecturaImposible:
            return None
        return interpretar(lectura, hoy)
