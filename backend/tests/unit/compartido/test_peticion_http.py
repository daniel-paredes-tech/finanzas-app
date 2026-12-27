"""Tests de compartido/peticion_http.py: las piezas técnicas del borde HTTP que comparten todas
las APIs. Un cambio aquí afecta a todas (revisión de arquitectura de la etapa 4, R7)."""

import pytest

from compartido.etag import FaltaIfMatch
from compartido.peticion_http import (
    MAX_BYTES_CUERPO,
    MAX_ERRORES,
    MAX_LONGITUD_CAMPO,
    PeticionInvalida,
    cabeceras_en_minusculas,
    clave_de_idempotencia,
    comprobar_campos,
    cuerpo_json,
    recortar,
    version_esperada,
)

# Con letras: así la versión en mayúsculas es de verdad otra (y debe rechazarse).
CLAVE = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"


def campos_con_error(error: pytest.ExceptionInfo[PeticionInvalida]) -> list[str]:
    return [campo for campo, _ in error.value.errores]


def test_cabeceras_en_minusculas() -> None:
    assert cabeceras_en_minusculas({"Idempotency-Key": "x", "IF-MATCH": "y"}) == {
        "idempotency-key": "x",
        "if-match": "y",
    }
    assert cabeceras_en_minusculas(None) == {}


def test_clave_de_idempotencia() -> None:
    assert clave_de_idempotencia({"idempotency-key": CLAVE}) == CLAVE


@pytest.mark.parametrize(
    "cabeceras", [{}, {"idempotency-key": "no-es-uuid"}, {"idempotency-key": CLAVE.upper()}]
)
def test_clave_de_idempotencia_invalida(cabeceras: dict[str, str]) -> None:
    with pytest.raises(PeticionInvalida) as error:
        clave_de_idempotencia(cabeceras)
    assert campos_con_error(error) == ["Idempotency-Key"]


def test_version_esperada() -> None:
    assert version_esperada({"if-match": '"3"'}) == 3
    with pytest.raises(FaltaIfMatch):  # sin la cabecera: 428, no 400
        version_esperada({})
    with pytest.raises(PeticionInvalida) as error:
        version_esperada({"if-match": "*"})
    assert campos_con_error(error) == ["If-Match"]


def test_cuerpo_json() -> None:
    assert cuerpo_json('{"a": 1}') == {"a": 1}


@pytest.mark.parametrize("texto", [None, "", "[1, 2]", "no es json", '"texto"', "1" * 5000])
def test_cuerpo_que_no_es_un_objeto(texto: str | None) -> None:
    with pytest.raises(PeticionInvalida) as error:
        cuerpo_json(texto)
    assert campos_con_error(error) == ["cuerpo"]


def test_cuerpo_demasiado_anidado_es_un_400_y_no_una_excepcion() -> None:
    texto = '{"a": ' + "[" * (MAX_BYTES_CUERPO - 100)  # cabe en el límite de tamaño
    with pytest.raises(PeticionInvalida) as error:
        cuerpo_json(texto)
    assert campos_con_error(error) == ["cuerpo"]


def test_cuerpo_demasiado_grande_se_rechaza_sin_leerlo() -> None:
    # Se mide en bytes UTF-8: "€" ocupa 3.
    texto = '{"nota": "' + "€" * (MAX_BYTES_CUERPO // 3) + '"}'
    with pytest.raises(PeticionInvalida) as error:
        cuerpo_json(texto)
    assert campos_con_error(error) == ["cuerpo"]


def test_comprobar_campos_que_faltan_o_sobran() -> None:
    with pytest.raises(PeticionInvalida) as error:
        comprobar_campos({"b": 1, "x": 2}, frozenset({"a", "b"}), frozenset({"c"}))
    assert error.value.errores == (("a", "Es obligatorio."), ("x", "No se admite."))


def test_comprobar_campos_acota_los_errores_y_recorta_los_nombres() -> None:
    sobrantes = {f"campo-{n}-" + "x" * 100: n for n in range(50)}
    with pytest.raises(PeticionInvalida) as error:
        comprobar_campos(sobrantes, frozenset(), frozenset())
    assert len(error.value.errores) == MAX_ERRORES
    assert all(len(campo) <= MAX_LONGITUD_CAMPO for campo, _ in error.value.errores)


def test_recortar() -> None:
    assert recortar("corto") == "corto"
    largo = recortar("x" * 200)
    assert len(largo) == MAX_LONGITUD_CAMPO and largo.endswith("…")
