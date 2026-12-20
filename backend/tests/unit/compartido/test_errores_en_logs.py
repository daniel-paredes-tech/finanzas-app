"""Cómo se registra un error en los logs sin datos personales (auditoría H-09).

`resumen_del_error` sale de `tickets/entrada/errores_en_logs.py` a `compartido/`: es una función
pura y sin AWS, y la regla de privacidad debe ser la misma en todas las APIs (revisión de seguridad
de la etapa 8, R1). El mensaje de una excepción de botocore puede llevar claves de S3 (`<sub>/<id>`)
o URLs, así que nunca se registra.
"""

from typing import Any

import pytest

from compartido.errores_en_logs import resumen_del_error


class ErrorDeAws(Exception):
    """Una excepción con `response`, como `botocore.exceptions.ClientError`."""

    def __init__(self, mensaje: str, response: Any) -> None:
        super().__init__(mensaje)
        self.response = response


def test_un_error_normal_solo_deja_su_tipo() -> None:
    assert resumen_del_error(ValueError("importe 98765 de Mercadona")) == {"tipo": "ValueError"}


def test_un_error_de_aws_deja_su_tipo_y_su_codigo() -> None:
    error = ErrorDeAws("fallo", {"Error": {"Code": "ProvisionedThroughputExceededException"}})

    assert resumen_del_error(error) == {
        "tipo": "ErrorDeAws",
        "codigo": "ProvisionedThroughputExceededException",
    }


def test_nunca_incluye_el_mensaje_ni_los_datos_de_la_respuesta() -> None:
    error = ErrorDeAws(
        "Key 0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a/foto.jpg https://bucket.example.com/x",
        {"Error": {"Code": "NoSuchKey", "Message": "clave secreta"}, "ResponseMetadata": {"a": 1}},
    )

    texto = repr(resumen_del_error(error))

    assert "0d9e8f7a" not in texto
    assert "example.com" not in texto
    assert "clave secreta" not in texto
    assert "ResponseMetadata" not in texto


@pytest.mark.parametrize(
    "respuesta",
    [None, "texto", 5, [], {}, {"Error": {}}, {"Error": {"Code": 404}}, {"Error": "mal"}],
)
def test_una_respuesta_rara_no_rompe_el_registro_del_error(respuesta: Any) -> None:
    """Registrar un error nunca debe provocar otro: sin código válido, solo el tipo."""
    try:
        resumen = resumen_del_error(ErrorDeAws("x", respuesta))
    except Exception as fallo:  # pragma: no cover - el test falla si llega aquí
        pytest.fail(f"resumen_del_error ha lanzado {type(fallo).__name__}")

    assert resumen == {"tipo": "ErrorDeAws"}


def test_tickets_ya_no_tiene_su_propia_copia_y_usa_la_comun() -> None:
    """Una sola regla de privacidad: la copia de `tickets/entrada/` se elimina (H-09)."""
    from tests.arquitectura.analisis import CONTEXTOS

    assert not (CONTEXTOS / "tickets" / "entrada" / "errores_en_logs.py").exists()
    for modulo in ("api.py", "procesador.py"):
        codigo = (CONTEXTOS / "tickets" / "entrada" / modulo).read_text(encoding="utf-8")
        assert "from compartido.errores_en_logs import resumen_del_error" in codigo, modulo


def test_el_tipo_es_el_de_la_clase_concreta() -> None:
    class ErrorEspecifico(KeyError):
        pass

    assert resumen_del_error(ErrorEspecifico("k")) == {"tipo": "ErrorEspecifico"}
