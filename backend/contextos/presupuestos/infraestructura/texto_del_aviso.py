"""El asunto y el cuerpo del email de un aviso de presupuesto (ADR 0022).

Presentación del canal email: vive junto a su adaptador, no en el dominio. Lleva solo lo que
la persona necesita (categoría, mes, límite y gastado): ni transacciones ni notas
(docs/producto.md, "Privacidad"). Va solo a su dirección (filtro por `usuarioId` en SNS).
"""

import unicodedata

from compartido.mes import Mes
from contextos.presupuestos.dominio.aviso import AvisoDePresupuesto
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto

NOMBRES_DE_CATEGORIA: dict[CategoriaGasto, str] = {
    CategoriaGasto.VIVIENDA: "Vivienda",
    CategoriaGasto.SUMINISTROS: "Suministros",
    CategoriaGasto.ALIMENTACION: "Alimentación",
    CategoriaGasto.RESTAURANTES: "Restaurantes",
    CategoriaGasto.TRANSPORTE: "Transporte",
    CategoriaGasto.SALUD: "Salud",
    CategoriaGasto.OCIO: "Ocio",
    CategoriaGasto.ROPA: "Ropa",
    CategoriaGasto.SUSCRIPCIONES: "Suscripciones",
    CategoriaGasto.EDUCACION: "Educación",
    CategoriaGasto.REGALOS: "Regalos",
    CategoriaGasto.OTROS_GASTOS: "Otros gastos",
}

_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def asunto(aviso: AvisoDePresupuesto) -> str:
    """SNS exige un asunto **ASCII** de menos de 100 caracteres: sin tildes ("Alimentacion")."""
    texto = f"Presupuesto superado: {NOMBRES_DE_CATEGORIA[aviso.categoria]}"
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


def cuerpo(aviso: AvisoDePresupuesto) -> str:
    exceso = aviso.gastado_centimos - aviso.limite_centimos
    return (
        f"Has superado tu presupuesto de {NOMBRES_DE_CATEGORIA[aviso.categoria]} "
        f"de {_mes_en_texto(aviso.mes)}.\n\n"
        f"Límite: {euros(aviso.limite_centimos)}\n"
        f"Gastado: {euros(aviso.gastado_centimos)} ({euros(exceso)} de más)\n\n"
        "Solo recibirás este aviso una vez al mes por categoría.\n"
        "finanzas-app"
    )


def euros(centimos: int) -> str:
    """1234567 → "12.345,67 €" (formato español: punto de miles y coma decimal)."""
    signo = "-" if centimos < 0 else ""
    enteros, resto = divmod(abs(centimos), 100)
    return f"{signo}{enteros:,}".replace(",", ".") + f",{resto:02d} €"


def _mes_en_texto(mes: Mes) -> str:
    return f"{_MESES[mes.numero - 1]} de {mes.anio}"
