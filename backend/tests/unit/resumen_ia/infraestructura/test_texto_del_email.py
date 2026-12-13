"""El asunto y el cuerpo del email del resumen mensual (ADR 0026, D4).

Las cifras las pone el código; la IA solo aporta el comentario, y el email lo dice.
"""

from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes
from contextos.resumen_ia.infraestructura.texto_del_email import asunto, cuerpo
from tests.unit.resumen_ia.dobles import OCTUBRE, cifras

COMENTARIO = Comentario.desde_texto("Buen mes: has ahorrado la cuarta parte de lo que ganaste.")


def test_el_asunto_es_ascii_y_corto() -> None:
    texto = asunto(ResumenDelMes.componer(cifras(), None))

    assert texto == "Tu resumen de noviembre de 2026"
    assert texto.isascii() and len(texto) < 100  # lo exige SNS


def test_el_cuerpo_lleva_las_cifras_del_codigo() -> None:
    texto = cuerpo(ResumenDelMes.componer(cifras(), None), COMENTARIO)

    for linea in (
        "Este es tu resumen de noviembre de 2026.",
        "Ingresos: 2.000,00 €",
        "Gastos: 1.500,00 € (fijos 900,00 €, variables 600,00 €)",
        "Ahorro: 500,00 € (25,00 % de tus ingresos)",
        "Movimientos: 12",
        "- Vivienda: 800,00 € (53,33 %)",
        "- Alimentación: 400,00 € (26,67 %)",
        "- Ocio: 200,00 € (13,33 %)",
    ):
        assert linea in texto.splitlines(), linea


def test_el_comentario_va_con_el_aviso_de_que_es_de_una_ia() -> None:
    texto = cuerpo(ResumenDelMes.componer(cifras(), None), COMENTARIO)

    assert COMENTARIO.texto in texto
    assert "IA" in texto


def test_sin_comentario_no_hay_aviso_de_ia() -> None:
    texto = cuerpo(ResumenDelMes.componer(cifras(), None), None)

    assert "IA" not in texto
    assert "Ingresos: 2.000,00 €" in texto


def test_la_comparacion_con_el_mes_anterior() -> None:
    mas = cuerpo(ResumenDelMes.componer(cifras(), cifras(OCTUBRE, gastos=120000)), None)
    menos = cuerpo(ResumenDelMes.componer(cifras(), cifras(OCTUBRE, gastos=180000)), None)
    igual = cuerpo(ResumenDelMes.componer(cifras(), cifras(OCTUBRE)), None)
    sin_variacion = cuerpo(
        ResumenDelMes.componer(
            cifras(), cifras(OCTUBRE, gastos=0, fijos=0, variables=0, por_categoria={})
        ),
        None,
    )

    assert "Frente a octubre de 2026: gastaste 300,00 € más (+25,00 %)." in mas
    assert "Frente a octubre de 2026: gastaste 300,00 € menos (-16,67 %)." in menos
    assert "Frente a octubre de 2026: gastaste lo mismo." in igual
    assert "Frente a octubre de 2026: gastaste 1.500,00 € más." in sin_variacion


def test_sin_mes_anterior_no_hay_comparacion() -> None:
    assert "Frente a" not in cuerpo(ResumenDelMes.componer(cifras(), None), None)


def test_sin_ingresos_no_hay_tasa_y_el_ahorro_puede_ser_negativo() -> None:
    texto = cuerpo(ResumenDelMes.componer(cifras(ingresos=0, tasa=None), None), None)

    assert "Ahorro: -1.500,00 €" in texto.splitlines()
