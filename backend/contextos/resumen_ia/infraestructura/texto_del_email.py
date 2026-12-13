"""El asunto y el cuerpo del email del resumen mensual (ADR 0026, D4).

Las cifras las pone el código a partir del resumen; la IA solo aporta el comentario, y el email
lo dice. Va solo a la dirección de la persona (filtro por `usuarioId` en SNS, ADR 0022).
"""

import unicodedata

from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.resumen_del_mes import Comparacion, ResumenDelMes
from contextos.resumen_ia.infraestructura.formato import con_signo, euros, mes_en_texto, porcentaje
from contextos.resumen_ia.infraestructura.nombres_de_categoria import NOMBRES_DE_CATEGORIA

AVISO_IA = (
    "El comentario lo ha escrito una IA (Amazon Nova en Bedrock, en la UE) a partir de las "
    "cifras de arriba, sin ver tus movimientos. Las cifras las calcula la app."
)


def asunto(resumen: ResumenDelMes) -> str:
    """SNS exige un asunto **ASCII** de menos de 100 caracteres."""
    texto = f"Tu resumen de {mes_en_texto(resumen.mes)}"
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


def cuerpo(resumen: ResumenDelMes, comentario: Comentario | None) -> str:
    lineas = [f"Este es tu resumen de {mes_en_texto(resumen.mes)}.", ""]
    if comentario is not None:
        lineas += [comentario.texto, ""]
    lineas += [
        f"Ingresos: {euros(resumen.ingresos)}",
        f"Gastos: {euros(resumen.gastos)} "
        f"(fijos {euros(resumen.fijos)}, variables {euros(resumen.variables)})",
        _ahorro(resumen),
        f"Movimientos: {resumen.num_transacciones}",
    ]
    if resumen.principales:
        lineas += ["", "En qué se fue más dinero:"]
        lineas += [
            f"- {NOMBRES_DE_CATEGORIA[p.categoria]}: {euros(p.centimos)} "
            f"({porcentaje(p.peso_puntos_basicos)})"
            for p in resumen.principales
        ]
    if resumen.anterior is not None:
        lineas += ["", _comparacion(resumen.anterior)]
    if comentario is not None:
        lineas += ["", AVISO_IA]
    lineas += ["", "finanzas-app"]
    return "\n".join(lineas)


def _ahorro(resumen: ResumenDelMes) -> str:
    texto = f"Ahorro: {euros(resumen.ahorro)}"
    if resumen.tasa_ahorro_puntos_basicos is None:
        return texto
    return f"{texto} ({porcentaje(resumen.tasa_ahorro_puntos_basicos)} de tus ingresos)"


def _comparacion(anterior: Comparacion) -> str:
    inicio = f"Frente a {mes_en_texto(anterior.mes)}: gastaste"
    diferencia = anterior.diferencia_gastos
    if diferencia == 0:
        return f"{inicio} lo mismo."
    sentido = "más" if diferencia > 0 else "menos"
    texto = f"{inicio} {euros(abs(diferencia))} {sentido}"
    if anterior.variacion_gastos_puntos_basicos is None:
        return f"{texto}."
    return f"{texto} ({con_signo(porcentaje, anterior.variacion_gastos_puntos_basicos)})."
