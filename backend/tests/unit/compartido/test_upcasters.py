"""Tests de la cadena de upcasters (ADR 0006), con una entidad de prueba que va por la v3.

- v1 → v2: el atributo `nombre` pasa a llamarse `titulo`.
- v2 → v3: aparece `etiquetas`, con una lista vacía por defecto.
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

import pytest

from compartido.upcasters import (
    CadenaDeUpcasters,
    CadenaDeUpcastersIncompleta,
    TipoDeEntidadInesperado,
    VersionDeEsquemaFutura,
    VersionDeEsquemaInvalida,
)


def v1_a_v2(item: dict[str, Any]) -> dict[str, Any]:
    item["titulo"] = item.pop("nombre")
    return item


def v2_a_v3(item: dict[str, Any]) -> dict[str, Any]:
    item.setdefault("etiquetas", [])
    return item


def cadena() -> CadenaDeUpcasters:
    return CadenaDeUpcasters("Prueba", version_actual=3, pasos={1: v1_a_v2, 2: v2_a_v3})


def item(version: object, **atributos: Any) -> dict[str, Any]:
    base = {"PK": "USER#u1", "SK": "PRUEBA#1", "tipoEntidad": "Prueba", "schemaVersion": version}
    return base | atributos


# --- Actualizar ítems --------------------------------------------------------


def test_lleva_un_item_v1_hasta_la_version_actual() -> None:
    resultado = cadena().actualizar(item(1, nombre="Café"))

    assert resultado == item(3, titulo="Café", etiquetas=[])


def test_un_item_v2_solo_pasa_por_los_pasos_que_le_faltan() -> None:
    llamadas: list[int] = []

    def espia(paso: int, funcion: Any) -> Any:
        def envoltorio(i: dict[str, Any]) -> dict[str, Any]:
            llamadas.append(paso)
            resultado: dict[str, Any] = funcion(i)
            return resultado

        return envoltorio

    cadena_espiada = CadenaDeUpcasters(
        "Prueba", version_actual=3, pasos={1: espia(1, v1_a_v2), 2: espia(2, v2_a_v3)}
    )

    resultado = cadena_espiada.actualizar(item(2, titulo="Café"))

    assert llamadas == [2]
    assert resultado == item(3, titulo="Café", etiquetas=[])


def test_un_item_ya_actual_sale_igual_pero_es_una_copia() -> None:
    original = item(3, titulo="Café", etiquetas=["bar"])

    resultado = cadena().actualizar(original)

    assert resultado == original
    assert resultado is not original


def test_no_modifica_el_item_original_aunque_un_paso_lo_mute() -> None:
    def muta_por_dentro(i: dict[str, Any]) -> dict[str, Any]:
        i["etiquetas"].append("nueva")  # modifica la lista anidada en su sitio
        return i

    original = item(1, etiquetas=["bar"])
    cadena_que_muta = CadenaDeUpcasters("Prueba", version_actual=2, pasos={1: muta_por_dentro})

    cadena_que_muta.actualizar(original)

    assert original == item(1, etiquetas=["bar"])


def test_la_cadena_pone_schema_version_aunque_el_paso_no_lo_haga() -> None:
    def no_toca_la_version(i: dict[str, Any]) -> dict[str, Any]:
        return i

    cadena_simple = CadenaDeUpcasters("Prueba", version_actual=2, pasos={1: no_toca_la_version})

    assert cadena_simple.actualizar(item(1))["schemaVersion"] == 2


def test_acepta_schema_version_como_decimal_y_devuelve_int() -> None:
    # boto3 devuelve los números de DynamoDB como Decimal.
    resultado = cadena().actualizar(item(Decimal(1), nombre="Café"))

    assert resultado["schemaVersion"] == 3
    assert type(resultado["schemaVersion"]) is int


def test_acepta_cualquier_mapping_de_entrada() -> None:
    entrada: Mapping[str, Any] = item(3, titulo="Café", etiquetas=[])

    assert cadena().actualizar(entrada) == entrada


# --- Ítems que no se pueden actualizar ---------------------------------------


@pytest.mark.parametrize("version", [None, 0, -1, "1", Decimal("1.5"), 1.0, True])
def test_rechaza_schema_version_no_valida(version: object) -> None:
    with pytest.raises(VersionDeEsquemaInvalida):
        cadena().actualizar(item(version, nombre="Café"))


def test_rechaza_un_item_sin_schema_version() -> None:
    # No se supone v1: si falta, el escritor tiene un fallo y hay que verlo.
    sin_version = item(1, nombre="Café")
    del sin_version["schemaVersion"]

    with pytest.raises(VersionDeEsquemaInvalida):
        cadena().actualizar(sin_version)


def test_rechaza_un_item_de_una_version_futura() -> None:
    # Lo escribió un código más nuevo: rebajarlo perdería atributos.
    with pytest.raises(VersionDeEsquemaFutura):
        cadena().actualizar(item(4, titulo="Café", etiquetas=[], atributoNuevo="x"))


def test_rechaza_un_item_de_otro_tipo_de_entidad() -> None:
    otro = item(1, nombre="Café") | {"tipoEntidad": "Transaccion"}

    with pytest.raises(TipoDeEntidadInesperado):
        cadena().actualizar(otro)


def test_los_errores_no_incluyen_datos_del_item() -> None:
    # Pueden acabar en los logs: solo tipo y versiones, nunca el contenido.
    with pytest.raises(VersionDeEsquemaFutura) as error:
        cadena().actualizar(item(9, nota="cena con Ana, 84,50 €"))

    assert "Ana" not in str(error.value)
    assert "84" not in str(error.value)


# --- Configuración de la cadena ------------------------------------------------


def test_una_entidad_en_v1_no_necesita_pasos() -> None:
    cadena_v1 = CadenaDeUpcasters("Prueba", version_actual=1, pasos={})

    assert cadena_v1.actualizar(item(1, nombre="Café")) == item(1, nombre="Café")


@pytest.mark.parametrize(
    "pasos",
    [
        {1: v1_a_v2},  # falta el paso 2 → 3
        {2: v2_a_v3},  # falta el paso 1 → 2
        {1: v1_a_v2, 2: v2_a_v3, 3: v2_a_v3},  # sobra un paso 3 → 4
    ],
)
def test_rechaza_una_cadena_con_huecos_o_pasos_de_mas(pasos: dict[int, Any]) -> None:
    # Falla al construirla (al arrancar la Lambda), no con el primer ítem antiguo.
    with pytest.raises(CadenaDeUpcastersIncompleta):
        CadenaDeUpcasters("Prueba", version_actual=3, pasos=pasos)


@pytest.mark.parametrize("version_actual", [0, -1])
def test_rechaza_una_version_actual_menor_que_uno(version_actual: int) -> None:
    with pytest.raises(CadenaDeUpcastersIncompleta):
        CadenaDeUpcasters("Prueba", version_actual=version_actual, pasos={})
