"""El nombre en español de cada categoría de gasto (para el email y para la IA)."""

from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto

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
