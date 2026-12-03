"""Caso de uso: listar las transacciones de un mes, con filtros opcionales.

Orden: de la más reciente a la más antigua por fecha y, dentro del mismo día, por
`creado_en` (la última registrada, primero). El `id` desempata para que el orden sea siempre
el mismo.
"""

from compartido.mes import Mes
from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.etiquetas import normalizar_etiqueta
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.transaccion import Transaccion


class ListarTransaccionesDelMes:
    def __init__(self, repositorio: RepositorioDeTransacciones) -> None:
        self._repositorio = repositorio

    def ejecutar(
        self,
        usuario_id: str,
        mes: Mes,
        etiqueta: str | None = None,
        metodo_pago: MetodoPago | None = None,
    ) -> list[Transaccion]:
        # Se normaliza igual que al guardar: "#Viaje" encuentra "viaje". Si no es válida,
        # EtiquetaInvalida (un error de validación del campo "etiqueta").
        buscada = normalizar_etiqueta(etiqueta) if etiqueta is not None else None

        transacciones = [
            t
            for t in self._repositorio.listar_mes(usuario_id, mes)
            if (buscada is None or t.tiene_etiqueta(buscada))
            and (metodo_pago is None or t.datos.metodo_pago is metodo_pago)
        ]
        return sorted(transacciones, key=lambda t: (t.fecha, t.creado_en, t.id), reverse=True)
