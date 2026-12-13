"""Dobles en memoria de los puertos de resumen-ia, para los tests de los casos de uso (ADR 0026).

Imitan las escrituras condicionales de los adaptadores de DynamoDB (copia solo si la versión es
mayor, marca solo si no existe). Los adaptadores reales pasan los mismos comportamientos en
tests/integracion/resumen_ia/.
"""

from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from typing import Any

from compartido.mes import Mes
from contextos.resumen_ia.aplicacion.notificador import EnvioIncierto
from contextos.resumen_ia.aplicacion.redactor import RedaccionImposible
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.dominio.cifras_del_mes import CifrasDelMes
from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
OCTUBRE = Mes(2026, 10)
NOVIEMBRE = Mes(2026, 11)
DICIEMBRE = Mes(2026, 12)
# El día 1 a las 06:00 UTC (07:00 en Madrid): toca resumir noviembre.
UNO_DE_DICIEMBRE = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)

# Un `ResumenMensualRecalculado` de noviembre como lo recibe el consumidor (v1). Las cifras son
# las de `cifras()` (más una categoría de ingreso, que la copia descarta).
EVENTO: dict[str, Any] = {
    "source": "finanzas.informes",
    "detail-type": "ResumenMensualRecalculado",
    "detail": {
        "version": 1,
        "usuarioId": USUARIO,
        "correlationId": "c-1",
        "resumen": {
            "mes": "2026-11",
            "version": 4,
            "ingresos": 200000,
            "gastos": 150000,
            "fijos": 90000,
            "variables": 60000,
            "porCategoria": {"NOMINA": 200000, "VIVIENDA": 80000, "OCIO": 70000},
            "porMetodoPago": {"TARJETA": 150000},
            "tasaAhorroPuntosBasicos": 2500,
            "numTransacciones": 12,
        },
    },
}


def cifras(
    mes: Mes = NOVIEMBRE,
    *,
    ingresos: int = 200000,
    gastos: int = 150000,
    fijos: int = 90000,
    variables: int = 60000,
    por_categoria: Mapping[CategoriaGasto, int] | None = None,
    tasa: int | None = 2500,
    num_transacciones: int = 12,
) -> CifrasDelMes:
    if por_categoria is None:
        por_categoria = {
            CategoriaGasto.VIVIENDA: 80000,
            CategoriaGasto.ALIMENTACION: 40000,
            CategoriaGasto.OCIO: 20000,
            CategoriaGasto.TRANSPORTE: 10000,
        }
    return CifrasDelMes(
        mes=mes,
        ingresos=ingresos,
        gastos=gastos,
        fijos=fijos,
        variables=variables,
        gasto_por_categoria=dict(por_categoria),
        tasa_ahorro_puntos_basicos=tasa,
        num_transacciones=num_transacciones,
    )


class RelojFalso:
    def __init__(self, instante: datetime = UNO_DE_DICIEMBRE) -> None:
        self.instante = instante

    def __call__(self) -> datetime:
        return self.instante


class CopiasEnMemoria:
    def __init__(self) -> None:
        self.copias: dict[tuple[str, Mes], tuple[CifrasDelMes, int]] = {}

    def guardar(self, usuario_id: str, cifras: CifrasDelMes, version_resumen: int) -> bool:
        clave = (usuario_id, cifras.mes)
        actual = self.copias.get(clave)
        if actual is not None and actual[1] >= version_resumen:
            return False  # repetida o atrasada, como `versionResumen < :v`
        self.copias[clave] = (cifras, version_resumen)
        return True

    def obtener(self, usuario_id: str, mes: Mes) -> CifrasDelMes | None:
        guardada = self.copias.get((usuario_id, mes))
        return None if guardada is None else guardada[0]

    def usuarios_del_mes(self, mes: Mes) -> Iterator[str]:
        yield from sorted(u for (u, m) in self.copias if m == mes)


class MarcasEnMemoria:
    def __init__(self) -> None:
        self.marcas: set[tuple[str, Mes]] = set()
        self.marcar_falla_por_carrera: set[str] = set()

    def ya_enviado(self, usuario_id: str, mes: Mes) -> bool:
        return (usuario_id, mes) in self.marcas

    def marcar(self, usuario_id: str, mes: Mes) -> bool:
        if usuario_id in self.marcar_falla_por_carrera:
            # Otra ejecución marcó entre `ya_enviado` y `marcar`.
            self.marcas.add((usuario_id, mes))
            return False
        if (usuario_id, mes) in self.marcas:
            return False
        self.marcas.add((usuario_id, mes))
        return True

    def desmarcar(self, usuario_id: str, mes: Mes) -> None:
        self.marcas.discard((usuario_id, mes))


class RedactorFalso:
    """Devuelve un comentario fijo y guarda lo que recibió (solo el resumen: nunca el usuario).

    No sabe de quién es cada resumen (justo lo que se quiere): para que falle con una persona,
    se le dan los ingresos de su copia en `fallar_con_ingresos`.
    """

    def __init__(self) -> None:
        self.recibidos: list[ResumenDelMes] = []
        self.imposible = False
        self.fallar_con_ingresos: set[int] = set()

    def redactar(self, resumen: ResumenDelMes) -> Comentario:
        self.recibidos.append(resumen)
        if resumen.ingresos in self.fallar_con_ingresos:
            raise RuntimeError("Bedrock: ThrottlingException")
        if self.imposible:
            raise RedaccionImposible("El modelo no llamó a la herramienta.")
        return Comentario.desde_texto("Buen mes: has ahorrado la cuarta parte de lo que ganaste.")


class NotificadorFalso:
    def __init__(self) -> None:
        self.enviados: list[tuple[str, ResumenDelMes, Comentario | None]] = []
        self.fallar_para: set[str] = set()
        # SNS no respondió a tiempo: el email pudo salir (revisión de arquitectura, R1).
        self.incierto_para: set[str] = set()

    def enviar(
        self, usuario_id: str, resumen: ResumenDelMes, comentario: Comentario | None
    ) -> None:
        if usuario_id in self.fallar_para:
            raise RuntimeError("SNS no responde")
        if usuario_id in self.incierto_para:
            raise EnvioIncierto("Sin respuesta de SNS.")
        self.enviados.append((usuario_id, resumen, comentario))
