"""Lo único que recibe el modelo: los agregados del mes, ya formateados (ADR 0026, D4).

docs/producto.md, "Privacidad": ni transacciones, ni notas, ni comercios, ni el nombre, el email
o el `sub`. Los importes van ya en euros con formato español, para que el modelo no tenga que
convertir céntimos (y no se equivoque al hacerlo).
"""

from typing import Any

from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes
from contextos.resumen_ia.infraestructura.formato import con_signo, euros, mes_en_texto, porcentaje
from contextos.resumen_ia.infraestructura.nombres_de_categoria import NOMBRES_DE_CATEGORIA


def datos_para_la_ia(resumen: ResumenDelMes) -> dict[str, Any]:
    datos: dict[str, Any] = {
        "mes": mes_en_texto(resumen.mes),
        "ingresos": euros(resumen.ingresos),
        "gastos": euros(resumen.gastos),
        "gastosFijos": euros(resumen.fijos),
        "gastosVariables": euros(resumen.variables),
        "ahorro": euros(resumen.ahorro),
        "tasaDeAhorro": _porcentaje_o_nada(resumen.tasa_ahorro_puntos_basicos),
        "numeroDeMovimientos": resumen.num_transacciones,
        "categoriasPrincipales": [
            {
                "categoria": NOMBRES_DE_CATEGORIA[p.categoria],
                "importe": euros(p.centimos),
                "porcentajeDelGasto": porcentaje(p.peso_puntos_basicos),
            }
            for p in resumen.principales
        ],
    }
    if resumen.anterior is not None:
        anterior = resumen.anterior
        variacion = anterior.variacion_gastos_puntos_basicos
        datos["mesAnterior"] = {
            "mes": mes_en_texto(anterior.mes),
            "gastos": euros(anterior.gastos),
            "diferenciaDeGastos": con_signo(euros, anterior.diferencia_gastos),
            "variacionDeGastos": None if variacion is None else con_signo(porcentaje, variacion),
            "tasaDeAhorro": _porcentaje_o_nada(anterior.tasa_ahorro_puntos_basicos),
        }
    return datos


def _porcentaje_o_nada(puntos_basicos: int | None) -> str | None:
    return None if puntos_basicos is None else porcentaje(puntos_basicos)
