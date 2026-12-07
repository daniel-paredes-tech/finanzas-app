"""Caso de uso: marcar (o desmarcar) el uso de una plantilla y recalcular su contador (ADR 0018).

Naturalmente idempotente y tolerante al desorden: la marca se escribe con una condición por
`versionTx` y el contador se **recalcula** contando las marcas vivas (nunca `ADD`, CLAUDE.md
3.5). Si el contador no cambia, no se escribe.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from contextos.plantillas.aplicacion.reloj import Reloj
from contextos.plantillas.aplicacion.repositorio_usos import (
    ConteoCambiado,
    ConteoGuardado,
    RepositorioDeUsos,
)
from contextos.plantillas.dominio.uso import UsoDePlantilla

INTENTOS = 3
# Más que cualquier reintento automático de AWS (como las lápidas de informes, ADR 0017).
VIDA_DE_UNA_LAPIDA = timedelta(days=30)


class DemasiadosConflictos(Exception):
    """El contador cambió en todos los intentos. EventBridge reintentará el evento."""


@dataclass(frozen=True, slots=True)
class UsoRegistrado:
    uso: UsoDePlantilla


@dataclass(frozen=True, slots=True)
class UsoEliminado:
    uso: UsoDePlantilla


CambioDeUso = UsoRegistrado | UsoEliminado


class ActualizarUsosDePlantilla:
    def __init__(self, usos: RepositorioDeUsos, reloj: Reloj, intentos: int = INTENTOS) -> None:
        self._usos = usos
        self._reloj = reloj
        self._intentos = intentos

    def ejecutar(self, usuario_id: str, cambio: CambioDeUso) -> bool:
        """Devuelve si se escribió un contador nuevo (False si ya estaba al día)."""
        ahora = self._reloj()
        uso = cambio.uso
        if isinstance(cambio, UsoRegistrado):
            self._usos.registrar_uso(usuario_id, uso, ahora)
        else:
            self._usos.marcar_eliminado(usuario_id, uso, ahora, ahora + VIDA_DE_UNA_LAPIDA)
        return self._recalcular(usuario_id, uso.id_plantilla)

    def _recalcular(self, usuario_id: str, id_plantilla: str) -> bool:
        for _ in range(self._intentos):
            # Primero el contador y después las marcas: si otro recálculo escribe entre medias,
            # habrá contado marcas iguales o más nuevas y la versión ya no coincidirá.
            anterior = self._usos.obtener_conteo(usuario_id, id_plantilla)
            usos = self._usos.contar_vivos(usuario_id, id_plantilla)
            if anterior is not None and anterior.usos == usos:
                return False
            nuevo = ConteoGuardado(
                usos=usos, version=1 if anterior is None else anterior.version + 1
            )
            try:
                self._usos.guardar_conteo(
                    usuario_id,
                    id_plantilla,
                    nuevo,
                    None if anterior is None else anterior.version,
                    self._reloj(),
                )
                return True
            except ConteoCambiado:
                continue
        raise DemasiadosConflictos()
