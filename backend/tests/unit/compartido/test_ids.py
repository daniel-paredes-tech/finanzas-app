"""Tests de generación y validación de IDs."""

import uuid

import pytest

from compartido.ids import es_sub, es_uuid_v4, id_por_hash, nuevo_id

# --- UUID v4 (IDs que genera el cliente o el servidor) ----------------------


def test_nuevo_id_es_un_uuid_v4_valido() -> None:
    assert es_uuid_v4(nuevo_id())


def test_nuevo_id_no_se_repite() -> None:
    assert len({nuevo_id() for _ in range(1000)}) == 1000


def test_acepta_un_uuid_v4_canonico() -> None:
    assert es_uuid_v4("3f2c8a1e-5b7d-4c9e-8f10-2a3b4c5d6e7f")


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "no-es-un-uuid",
        # Mayúsculas: "ABC" y "abc" serían dos claves distintas en DynamoDB.
        "3F2C8A1E-5B7D-4C9E-8F10-2A3B4C5D6E7F",
        # Sin guiones o con llaves: Python los entiende, pero no es la forma canónica.
        "3f2c8a1e5b7d4c9e8f102a3b4c5d6e7f",
        "{3f2c8a1e-5b7d-4c9e-8f10-2a3b4c5d6e7f}",
        # Con salto de línea al final: un `$` en la expresión regular lo dejaría pasar.
        "3f2c8a1e-5b7d-4c9e-8f10-2a3b4c5d6e7f\n",
        # Versión 1 (lleva la MAC y la hora de quien lo genera) y versión 7.
        str(uuid.uuid1()),
        "01890a5d-ac96-7b3c-8f10-2a3b4c5d6e7f",
        # Versión 4 con la variante equivocada (el primer carácter del cuarto grupo).
        "3f2c8a1e-5b7d-4c9e-cf10-2a3b4c5d6e7f",
    ],
)
def test_rechaza_lo_que_no_es_un_uuid_v4_canonico(texto: str) -> None:
    assert not es_uuid_v4(texto)


# --- ID determinista por hash (importación de CSV, etapa 6) ------------------


def test_mismas_partes_dan_el_mismo_id() -> None:
    assert id_por_hash("2026-12-01", "-1234", "Café Pepe", "1") == id_por_hash(
        "2026-12-01", "-1234", "Café Pepe", "1"
    )


def test_el_orden_de_las_partes_importa() -> None:
    assert id_por_hash("a", "b") != id_por_hash("b", "a")


def test_un_separador_dentro_de_una_parte_no_provoca_colisiones() -> None:
    # Con "|".join() estas dos filas darían el mismo texto, "a|b|c", y el mismo ID.
    assert id_por_hash("a|b", "c") != id_por_hash("a", "b|c")


def test_es_un_sha256_en_hexadecimal() -> None:
    resultado = id_por_hash("x")

    assert len(resultado) == 64
    assert set(resultado) <= set("0123456789abcdef")


def test_valor_de_referencia_fijo() -> None:
    # Si este test falla, ha cambiado la codificación del hash: todos los IDs de importación
    # cambiarían y reimportar un CSV ya importado duplicaría sus filas. No lo "arregles"
    # cambiando el valor esperado sin una migración (ADR 0006).
    assert (
        id_por_hash("2026-12-01", "-1234", "Café Pepe", "1")
        == "e100eb5c8372f0ff09b8d7428733a84be9f15d8efa28e29f9d0cbc03c2fc61d5"
    )


def test_exige_al_menos_una_parte() -> None:
    with pytest.raises(ValueError):
        id_por_hash()


@pytest.mark.parametrize(
    "texto",
    [
        "7d907754-d0c1-70df-8e10-74d30a4b8f93",  # un sub real de Cognito: no es v4
        "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a",
    ],
)
def test_es_sub(texto: str) -> None:
    assert es_sub(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "usuario",
        "7D907754-D0C1-70DF-8E10-74D30A4B8F93",
        "7d907754-d0c1-70df-8e10-74d30a4b8f93\n",
        "7d907754-d0c1-70df-8e10-74d30a4b8f93#x",
        "USER#7d907754-d0c1-70df-8e10-74d30a4b8f93",
        None,
        123,
    ],
)
def test_no_es_sub(texto: object) -> None:
    """Mantenimiento 01 (revisión de seguridad de las etapas 6, R3, y 8, R4): los lectores de
    eventos y de S3 exigen esta forma antes de construir `USER#<sub>` o `<sub>/`."""
    assert es_sub(texto) is False
