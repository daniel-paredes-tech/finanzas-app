"""Lectura de los registros de DynamoDB Streams (formato de AWS) en `CambioDeItem`."""

from typing import Any

from compartido.eventos import TipoDeCambio
from plataforma.publicador.entrada.registros_stream import a_cambios_hasta_el_primer_ilegible


def registro(n: int, **cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "eventID": f"evento-{n}",
        "eventName": "MODIFY",
        "eventSource": "aws:dynamodb",
        "dynamodb": {
            "ApproximateCreationDateTime": 1764756000,  # 2025-12-03T10:00:00Z
            "Keys": {"PK": {"S": "USER#u"}, "SK": {"S": "TX#2026-12-03#x"}},
            "NewImage": {"tipoEntidad": {"S": "Transaccion"}, "importeCentimos": {"N": "999"}},
            "OldImage": {"tipoEntidad": {"S": "Transaccion"}, "importeCentimos": {"N": "1250"}},
            "SequenceNumber": f"{n:05d}",
            "StreamViewType": "NEW_AND_OLD_IMAGES",
        },
    }
    return base | cambios


def test_un_registro_completo() -> None:
    cambios, ilegible = a_cambios_hasta_el_primer_ilegible([registro(1)])

    assert ilegible is None
    (cambio,) = cambios
    assert (cambio.id_registro, cambio.posicion, cambio.tipo) == (
        "evento-1",
        "00001",
        TipoDeCambio.MODIFY,
    )
    assert cambio.nueva == {"tipoEntidad": "Transaccion", "importeCentimos": 999}
    assert cambio.vieja == {"tipoEntidad": "Transaccion", "importeCentimos": 1250}
    assert cambio.aproximado_en == "2025-12-03T10:00:00Z"
    assert cambio.tipo_entidad == "Transaccion"


def test_un_remove_no_tiene_imagen_nueva() -> None:
    borrado = registro(1, eventName="REMOVE")
    del borrado["dynamodb"]["NewImage"]

    (cambio,), _ = a_cambios_hasta_el_primer_ilegible([borrado])

    assert cambio.nueva is None
    assert cambio.tipo_entidad == "Transaccion"


def test_para_en_el_primer_registro_ilegible() -> None:
    roto = registro(2, eventName="DESCONOCIDO")

    cambios, ilegible = a_cambios_hasta_el_primer_ilegible([registro(1), roto, registro(3)])

    assert [c.posicion for c in cambios] == ["00001"]
    assert ilegible is not None and ilegible.posicion == "00002"


def test_sin_numero_de_secuencia_no_hay_posicion() -> None:
    roto = registro(1)
    del roto["dynamodb"]["SequenceNumber"]

    cambios, ilegible = a_cambios_hasta_el_primer_ilegible([roto])

    assert cambios == []
    assert ilegible is not None and ilegible.posicion is None


def test_una_imagen_con_formato_inesperado() -> None:
    roto = registro(1)
    roto["dynamodb"]["NewImage"] = ["no", "es", "un", "mapa"]

    _, ilegible = a_cambios_hasta_el_primer_ilegible([roto])

    assert ilegible is not None and ilegible.posicion == "00001"


def test_el_error_no_lleva_datos_del_item() -> None:
    roto = registro(1)
    # Un tipo de DynamoDB que no existe: el deserializador lo rechaza citando el valor.
    roto["dynamodb"]["NewImage"] = {"importeCentimos": {"ZZ": "1250"}}

    _, ilegible = a_cambios_hasta_el_primer_ilegible([roto])

    assert ilegible is not None
    assert "1250" not in str(ilegible)
    assert ilegible.__cause__ is None and ilegible.__suppress_context__
