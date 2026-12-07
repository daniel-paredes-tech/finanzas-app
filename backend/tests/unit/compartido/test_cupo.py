"""Tests del cupo diario por persona (ADR 0019): la ventana, el límite y el cambio de día.

Lógica pura: el contador es un falso en memoria que imita la escritura condicional de DynamoDB
(`ADD <tipo> :uno` con `attribute_not_exists(<tipo>) OR <tipo> < :limite`).
"""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from compartido.cupo import (
    CupoAgotado,
    LimitesDeCupo,
    TipoDePeticion,
    VentanaDeCupo,
    comprobar_cupo,
    tipo_de_metodo,
)

MADRID_INVIERNO = timezone(timedelta(hours=1))
USUARIO = "0b5c9a2e-1111-4222-8333-444455556666"
OTRO_USUARIO = "7d1e3f40-aaaa-4bbb-8ccc-ddddeeeeffff"


class ContadorEnMemoria:
    """Falso del puerto: suma solo si el contador aún no ha llegado al límite."""

    def __init__(self) -> None:
        self.valores: dict[tuple[str, TipoDePeticion], int] = {}
        self.llamadas: list[tuple[str, TipoDePeticion, int, int]] = []

    def consumir(self, clave: str, tipo: TipoDePeticion, limite: int, expira_en: int) -> bool:
        self.llamadas.append((clave, tipo, limite, expira_en))
        actual = self.valores.get((clave, tipo), 0)
        if actual >= limite:
            return False
        self.valores[(clave, tipo)] = actual + 1
        return True


def _a_las(hora: int, minuto: int = 0, segundo: int = 0, dia: int = 7) -> datetime:
    return datetime(2026, 12, dia, hora, minuto, segundo, tzinfo=UTC)


# --- Tipo de petición -------------------------------------------------------------------------


@pytest.mark.parametrize("metodo", ["GET", "HEAD", "get"])
def test_las_lecturas_son_get_y_head(metodo: str) -> None:
    assert tipo_de_metodo(metodo) is TipoDePeticion.LECTURA


@pytest.mark.parametrize("metodo", ["POST", "PUT", "DELETE", "PATCH", "delete"])
def test_las_escrituras_son_post_put_delete_y_patch(metodo: str) -> None:
    assert tipo_de_metodo(metodo) is TipoDePeticion.ESCRITURA


@pytest.mark.parametrize("metodo", ["OPTIONS", "TRACE", "", "GETX"])
def test_un_metodo_desconocido_cuenta_como_escritura(metodo: str) -> None:
    """Seguro por defecto: lo desconocido gasta el cupo más pequeño."""
    assert tipo_de_metodo(metodo) is TipoDePeticion.ESCRITURA


def test_el_tipo_es_el_nombre_del_atributo_del_contador() -> None:
    assert TipoDePeticion.ESCRITURA.value == "escrituras"
    assert TipoDePeticion.LECTURA.value == "lecturas"


# --- Límites ----------------------------------------------------------------------------------


def test_los_limites_por_defecto_son_los_del_adr() -> None:
    limites = LimitesDeCupo()

    assert limites.de(TipoDePeticion.ESCRITURA) == 300
    assert limites.de(TipoDePeticion.LECTURA) == 3000


@pytest.mark.parametrize("valor", [0, -1, True, 2.5, "300", None])
def test_un_limite_tiene_que_ser_un_entero_positivo(valor: object) -> None:
    with pytest.raises(ValueError):
        LimitesDeCupo(escrituras=valor)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        LimitesDeCupo(lecturas=valor)  # type: ignore[arg-type]


# --- Ventana (un día UTC) ---------------------------------------------------------------------


def test_la_clave_lleva_el_usuario_y_el_dia() -> None:
    ventana = VentanaDeCupo.de_instante(USUARIO, _a_las(10))

    assert ventana.dia == date(2026, 12, 7)
    assert ventana.clave == f"cupo#{USUARIO}#2026-12-07"


def test_el_dia_es_el_de_utc_y_no_el_de_madrid() -> None:
    """A las 00:30 en Madrid aún es el día anterior en UTC: mismo cupo que el resto de ese día."""
    madrugada_en_madrid = datetime(2026, 12, 8, 0, 30, tzinfo=MADRID_INVIERNO)

    ventana = VentanaDeCupo.de_instante(USUARIO, madrugada_en_madrid)

    assert ventana.dia == date(2026, 12, 7)


def test_el_ultimo_instante_del_dia_y_el_primero_del_siguiente_son_ventanas_distintas() -> None:
    ultimo_instante = datetime(2026, 12, 7, 23, 59, 59, 999_999, tzinfo=UTC)
    ultima = VentanaDeCupo.de_instante(USUARIO, ultimo_instante)
    primera = VentanaDeCupo.de_instante(USUARIO, _a_las(0, dia=8))

    assert ultima.dia == date(2026, 12, 7)
    assert primera.dia == date(2026, 12, 8)
    assert ultima.clave != primera.clave


def test_una_hora_sin_zona_horaria_se_rechaza() -> None:
    with pytest.raises(ValueError):
        VentanaDeCupo.de_instante(USUARIO, datetime(2026, 12, 7, 10, 0))  # noqa: DTZ001


@pytest.mark.parametrize("usuario", ["", "con#almohadilla", None, 123])
def test_un_usuario_vacio_o_con_almohadilla_se_rechaza(usuario: object) -> None:
    """La almohadilla separa las partes de la clave: un usuario con ella podría pisar otra."""
    with pytest.raises(ValueError):
        VentanaDeCupo.de_instante(usuario, _a_las(10))  # type: ignore[arg-type]


def test_el_contador_caduca_dos_dias_despues_del_inicio_de_la_ventana() -> None:
    ventana = VentanaDeCupo.de_instante(USUARIO, _a_las(10))

    assert ventana.expira_en == int(datetime(2026, 12, 9, tzinfo=UTC).timestamp())


@pytest.mark.parametrize(
    ("instante", "esperado"),
    [
        (_a_las(0), 86_400),
        (_a_las(12), 43_200),
        (_a_las(23, 59, 59), 1),
        (datetime(2026, 12, 7, 23, 59, 59, 500_000, tzinfo=UTC), 1),
        (datetime(2026, 12, 7, 23, 59, 58, 1, tzinfo=UTC), 2),
    ],
)
def test_segundos_hasta_el_cambio_de_dia_redondea_hacia_arriba(
    instante: datetime, esperado: int
) -> None:
    """`Retry-After` nunca es 0: con 0, el cliente reintentaría antes de que cambie el día."""
    ventana = VentanaDeCupo.de_instante(USUARIO, instante)

    assert ventana.segundos_hasta_el_cambio(instante) == esperado


# --- Comprobar el cupo ------------------------------------------------------------------------


def test_una_peticion_dentro_del_cupo_pasa_y_consume_del_tipo_correcto() -> None:
    contador = ContadorEnMemoria()

    comprobar_cupo(contador, LimitesDeCupo(), USUARIO, "POST", _a_las(10))

    assert contador.llamadas == [
        (
            f"cupo#{USUARIO}#2026-12-07",
            TipoDePeticion.ESCRITURA,
            300,
            int(datetime(2026, 12, 9, tzinfo=UTC).timestamp()),
        )
    ]


def test_se_llega_al_limite_exacto_y_la_siguiente_se_rechaza() -> None:
    contador = ContadorEnMemoria()
    limites = LimitesDeCupo(escrituras=3)

    for _ in range(3):
        comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(10))
    with pytest.raises(CupoAgotado) as error:
        comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(18))

    assert error.value.tipo is TipoDePeticion.ESCRITURA
    assert error.value.reintentar_en_segundos == 6 * 3600


def test_agotar_las_escrituras_no_bloquea_las_lecturas() -> None:
    contador = ContadorEnMemoria()
    limites = LimitesDeCupo(escrituras=1, lecturas=1)

    comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(10))
    with pytest.raises(CupoAgotado):
        comprobar_cupo(contador, limites, USUARIO, "PUT", _a_las(10))

    comprobar_cupo(contador, limites, USUARIO, "GET", _a_las(10))


def test_el_cupo_de_una_persona_no_afecta_a_otra() -> None:
    contador = ContadorEnMemoria()
    limites = LimitesDeCupo(escrituras=1)

    comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(10))
    with pytest.raises(CupoAgotado):
        comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(10))

    comprobar_cupo(contador, limites, OTRO_USUARIO, "POST", _a_las(10))


def test_al_cambiar_de_dia_el_cupo_vuelve_a_empezar() -> None:
    contador = ContadorEnMemoria()
    limites = LimitesDeCupo(escrituras=1)

    comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(23, 59, 59))
    with pytest.raises(CupoAgotado) as error:
        comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(23, 59, 59))
    assert error.value.reintentar_en_segundos == 1

    comprobar_cupo(contador, limites, USUARIO, "POST", _a_las(0, dia=8))


def test_el_mensaje_del_error_no_lleva_el_usuario() -> None:
    """Los errores acaban en los logs: nunca el `sub` (docs/producto.md, "Privacidad")."""
    contador = ContadorEnMemoria()
    limites = LimitesDeCupo(lecturas=1)
    comprobar_cupo(contador, limites, USUARIO, "GET", _a_las(10))

    with pytest.raises(CupoAgotado) as error:
        comprobar_cupo(contador, limites, USUARIO, "GET", _a_las(10))

    assert USUARIO not in str(error.value)
    assert error.value.tipo is TipoDePeticion.LECTURA
