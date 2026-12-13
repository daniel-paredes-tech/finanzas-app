"""Contrato del consumidor de resumen-ia (ADR 0026): el `ResumenMensualRecalculado` que produce el
traductor de **informes** (que ya cumple su esquema, test_informes.py) lo acepta el lector de
`finanzas-copia-resumen-ia`. Si alguno de los dos lados cambia, este test lo ve.
"""

from datetime import timedelta
from typing import Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.movimiento import TipoMovimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.infraestructura import item_resumen
from contextos.informes.publicacion.traductor import traducir
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.entrada.eventos_de_resumen import leer_resumen
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import componer
from tests.unit.informes.falsos import AHORA, DICIEMBRE, USUARIO, movimiento


def _publicado(resumen: ResumenMensual, version: int = 3) -> dict[str, Any]:
    guardado = ResumenGuardado(resumen, version, AHORA, AHORA + timedelta(minutes=1))
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    nueva = {
        k: deserializador.deserialize(serializador.serialize(v))
        for k, v in item_resumen.a_item(USUARIO, guardado, "c-1").items()
    }
    cambio = CambioDeItem("e-1", "00001", TipoDeCambio.MODIFY, nueva, None, "2026-12-03T10:07:00Z")
    traducido = traducir(TipoDeCambio.MODIFY, nueva, None)
    assert traducido is not None  # un resumen nuevo siempre se publica
    evento = componer(cambio, traducido)
    return {"source": evento.fuente, "detail-type": evento.nombre, "detail": evento.detalle}


def test_acepta_un_resumen_con_gastos_e_ingresos() -> None:
    resumen = ResumenMensual.calcular(
        DICIEMBRE,
        [
            movimiento(
                "a", tipo=TipoMovimiento.INGRESO, categoria="NOMINA", importe_centimos=90000
            ),
            movimiento("b", categoria="OCIO", importe_centimos=15000),
            movimiento("c", categoria="OCIO", importe_centimos=6000),
            movimiento("d", categoria="ROPA", importe_centimos=100),
        ],
    )

    usuario, version, cifras = leer_resumen(_publicado(resumen, version=7))

    assert usuario == USUARIO
    assert version == 7
    assert str(cifras.mes) == str(DICIEMBRE)
    assert cifras.ingresos == 90000
    assert cifras.gastos == 21100
    assert cifras.num_transacciones == 4
    assert cifras.tasa_ahorro_puntos_basicos == resumen.tasa_ahorro_puntos_basicos
    # Solo las categorías de gasto: NOMINA (ingreso) no entra en la copia.
    assert cifras.gasto_por_categoria == {CategoriaGasto.OCIO: 21000, CategoriaGasto.ROPA: 100}


def test_acepta_un_mes_en_ceros() -> None:
    _, _, cifras = leer_resumen(_publicado(ResumenMensual(DICIEMBRE)))

    assert cifras.gasto_por_categoria == {}
    assert cifras.num_transacciones == 0
    assert cifras.tasa_ahorro_puntos_basicos is None
