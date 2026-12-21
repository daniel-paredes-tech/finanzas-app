"""Caso de uso: escribir la parte de transacciones de una exportación (mejora 05, ADR 0036).

Formato portable (`contratos/portabilidad/archivo.v1.json`, `ParteTransacciones`): sin
`version`, `correlationId` ni fechas técnicas; `nota` y `origenId` solo si existen. La parte se
escribe siempre, también vacía: la montadora espera las cuatro.

Lee por páginas de 100 con una pausa entre ellas, para no pasar del techo de lecturas de la
tabla (ADR 0019). Repetirlo reescribe la misma parte.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from contextos.transacciones.aplicacion.almacen_de_partes import AlmacenDePartes
from contextos.transacciones.aplicacion.lector_de_transacciones import LectorDeTransacciones
from contextos.transacciones.dominio.transaccion import Transaccion

FORMAT_VERSION = 1
TAMANO_PAGINA = 100
PAUSA_ENTRE_PAGINAS = 0.2  # segundos


class ExportarTransacciones:
    def __init__(
        self,
        lector: LectorDeTransacciones,
        almacen: AlmacenDePartes,
        pausa: Callable[[float], None],
    ) -> None:
        self._lector = lector
        self._almacen = almacen
        self._pausa = pausa

    def ejecutar(self, usuario_id: str, id_exportacion: str) -> int:
        portables: list[dict[str, Any]] = []
        cursor: Any = None
        while True:
            pagina, cursor = self._lector.pagina(
                usuario_id, limite=TAMANO_PAGINA, despues_de=cursor
            )
            portables.extend(a_portable(t) for t in pagina)
            if cursor is None:
                break
            self._pausa(PAUSA_ENTRE_PAGINAS)
        parte = {"formatVersion": FORMAT_VERSION, "transacciones": portables}
        contenido = json.dumps(parte, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._almacen.escribir_parte_exportada(usuario_id, id_exportacion, contenido)
        return len(portables)


def a_portable(transaccion: Transaccion) -> dict[str, Any]:
    datos = transaccion.datos
    portable: dict[str, Any] = {
        "id": transaccion.id,
        "fecha": datos.fecha.isoformat(),
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe.centimos,
        "moneda": datos.importe.moneda,
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "etiquetas": list(datos.etiquetas),
        "origen": transaccion.origen.value,
    }
    if datos.naturaleza_gasto is not None:
        portable["naturalezaGasto"] = datos.naturaleza_gasto.value
    if datos.nota is not None:
        portable["nota"] = datos.nota
    if transaccion.origen_id is not None:
        portable["origenId"] = transaccion.origen_id
    return portable
