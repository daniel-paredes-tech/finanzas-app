"""Comentario: el texto de la IA, revalidado antes de llegar a un email (ADR 0026, D4).

El modelo puede no respetar las instrucciones. Lo que llega al email es texto plano, corto, sin
enlaces, sin direcciones y sin HTML: un email con un enlace escrito por la IA se parecería
demasiado a un *phishing*.
"""

import pytest

from contextos.resumen_ia.dominio.comentario import MAX_CARACTERES, Comentario
from contextos.resumen_ia.dominio.errores import ComentarioNoValido


def test_quita_los_espacios_de_los_lados() -> None:
    assert Comentario.desde_texto("  Buen mes.\n").texto == "Buen mes."


def test_conserva_los_saltos_de_linea_y_unifica_los_de_windows() -> None:
    texto = Comentario.desde_texto("Primera frase.\r\n\r\nSegunda frase.").texto

    assert texto == "Primera frase.\n\nSegunda frase."


def test_el_maximo_es_inclusivo() -> None:
    assert MAX_CARACTERES == 1200
    assert len(Comentario.desde_texto("a" * MAX_CARACTERES).texto) == MAX_CARACTERES
    with pytest.raises(ComentarioNoValido):
        Comentario.desde_texto("a" * (MAX_CARACTERES + 1))


@pytest.mark.parametrize("texto", ["", "   ", "\n\n", None, 3, ["Buen mes."]])
def test_rechaza_lo_vacio_o_lo_que_no_es_texto(texto: object) -> None:
    with pytest.raises(ComentarioNoValido):
        Comentario.desde_texto(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Mira http://ejemplo.com",
        "Mira HTTPS://ejemplo.com",
        "Entra en www.ejemplo.com",
        "Escribe a alguien@ejemplo.com",
        "Un <b>buen</b> mes",
        "Fin del mes\x00",
        "Un ‮mes‬ al revés",  # cambio de dirección del texto (bidi)
        "Tab\x0bvertical",
        # Revisión de seguridad R5: dominios sin esquema ni www., y teléfonos.
        "Consulta bancoejemplo.es para más ideas",
        "Mira EJEMPLO.COM",
        "Llama al 600 123 456",
        "Llama al 600123456",
        "Llama al +34-600-123-456",
    ],
)
def test_rechaza_enlaces_direcciones_html_y_caracteres_de_control(texto: str) -> None:
    with pytest.raises(ComentarioNoValido):
        Comentario.desde_texto(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Has gastado 1.200,50 € en vivienda, un 12,5 % más que en octubre.",
        "Ahorraste 100.000,00 € este año: un 25,00 % de tus ingresos.",
        "Entre 2026 y 2027 el gasto bajó.",
    ],
)
def test_importes_porcentajes_y_anos_si_valen(texto: str) -> None:
    assert Comentario.desde_texto(texto).texto == texto


def test_los_errores_no_llevan_el_texto() -> None:
    """El motivo puede acabar en un log: no debe copiar lo que escribió el modelo."""
    with pytest.raises(ComentarioNoValido) as error:
        Comentario.desde_texto("Mira http://secreto.example")

    assert "secreto" not in str(error.value)
