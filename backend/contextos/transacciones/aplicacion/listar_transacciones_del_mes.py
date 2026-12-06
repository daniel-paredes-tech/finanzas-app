"""Caso de uso: listar las transacciones de un mes, con filtros opcionales.

Orden: de la más reciente a la más antigua por fecha y, dentro del mismo día, por
`creado_en` (la última registrada, primero). El `id` desempata para que el orden sea siempre
el mismo.

Tope (ADR 0008): como mucho LIMITE_DEL_LISTADO, las de fecha más reciente. Se pide uno más
al repositorio para saber si hay más sin contarlas. Los filtros se aplican después del tope.
"""

from dataclasses import dataclass

from compartido.mes import Mes
from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.etiquetas import normalizar_etiqueta
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.transaccion import Transaccion

# Un mes personal rara vez pasa de unos cientos: es una protección, no una paginación.
LIMITE_DEL_LISTADO = 500


@dataclass(frozen=True, slots=True)
class ListadoDelMes:
    transacciones: list[Transaccion]
    truncado: bool  # el mes tiene más de las que caben en el tope


class ListarTransaccionesDelMes:
    def __init__(
        self, repositorio: RepositorioDeTransacciones, limite: int = LIMITE_DEL_LISTADO
    ) -> None:
        self._repositorio = repositorio
        self._limite = limite

    def ejecutar(
        self,
        usuario_id: str,
        mes: Mes,
        etiqueta: str | None = None,
        metodo_pago: MetodoPago | None = None,
    ) -> ListadoDelMes:
        # Se normaliza igual que al guardar: "#Viaje" encuentra "viaje". Si no es válida,
        # EtiquetaInvalida (un error de validación del campo "etiqueta").
        buscada = normalizar_etiqueta(etiqueta) if etiqueta is not None else None

        leidas = self._repositorio.listar_mes(usuario_id, mes, limite=self._limite + 1)
        truncado = len(leidas) > self._limite
        if truncado:
            # Fuera la de clave menor (fecha más antigua): la que solo se pidió para saberlo.
            leidas = sorted(leidas, key=lambda t: (t.fecha, t.id), reverse=True)[: self._limite]

        transacciones = [
            t
            for t in leidas
            if (buscada is None or t.tiene_etiqueta(buscada))
            and (metodo_pago is None or t.datos.metodo_pago is metodo_pago)
        ]
        ordenadas = sorted(transacciones, key=lambda t: (t.fecha, t.creado_en, t.id), reverse=True)
        return ListadoDelMes(ordenadas, truncado)
