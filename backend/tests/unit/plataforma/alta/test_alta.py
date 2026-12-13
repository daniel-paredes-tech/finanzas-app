"""Alta con código de invitación (ADR 0030): dominio, casos de uso y handlers con puertos falsos."""

import io
import logging
from collections.abc import Iterator
from typing import Any

import pytest

from plataforma.alta.aplicacion.admitir_registro import AdmitirRegistro
from plataforma.alta.aplicacion.suscribir_a_los_avisos import SuscribirALosAvisos
from plataforma.alta.dominio.codigo_invitacion import coincide, es_hash, hash_de
from plataforma.alta.dominio.errores import Motivo, Origen, RegistroRechazado
from plataforma.alta.entrada import pre_registro, tras_confirmar
from plataforma.alta.entrada.eventos_cognito import EventoIlegible

CODIGO = "pino-azul-rio-42"
POOL = "eu-south-2_EVKzVxutg"
SUB = "8a1b2c3d-0000-7000-8000-000000000001"


class HashFijo:
    def __init__(self, valor: str | None) -> None:
        self.valor = valor

    def leer(self) -> str | None:
        return self.valor


class ContadorFijo:
    def __init__(self, n: int) -> None:
        self.n = n
        self.llamadas = 0

    def contar(self) -> int:
        self.llamadas += 1
        return self.n


class SuscripcionesFalsas:
    def __init__(self, error: Exception | None = None) -> None:
        self.hechas: list[tuple[str, str]] = []
        self.error = error

    def suscribir(self, email: str, usuario_id: str) -> None:
        if self.error:
            raise self.error
        self.hechas.append((email, usuario_id))


def admitir(personas: int = 0, guardado: str | None = None) -> tuple[AdmitirRegistro, ContadorFijo]:
    contador = ContadorFijo(personas)
    hash_ = hash_de(CODIGO) if guardado is None else guardado
    return AdmitirRegistro(HashFijo(hash_), contador, maximo=8), contador


def capturar(logger: Any) -> Iterator[io.StringIO]:
    """Lo que escribe el Logger de Powertools (capsys no lo ve: escribe en el stdout que había
    al importar el handler). Mismo truco que en tests/integracion/plataforma/test_handler.py."""
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(logger.registered_formatter)
    logger.addHandler(manejador)
    yield salida
    logging.getLogger(logger.name).removeHandler(manejador)


@pytest.fixture
def logs_pre() -> Iterator[io.StringIO]:
    yield from capturar(pre_registro.logger)


@pytest.fixture
def logs_tras() -> Iterator[io.StringIO]:
    yield from capturar(tras_confirmar.logger)


# --- Dominio ---------------------------------------------------------------------------------


def test_el_codigo_coincide_sin_mayusculas_ni_espacios() -> None:
    assert coincide("  Pino-Azul-RIO-42 ", hash_de(CODIGO))


@pytest.mark.parametrize("codigo", ["pino-azul-rio-43", "", "   ", None, 42, "x" * 65])
def test_lo_que_no_es_el_codigo_no_coincide(codigo: object) -> None:
    assert not coincide(codigo, hash_de(CODIGO))


def test_el_hash_es_sha256_en_hexadecimal() -> None:
    assert es_hash(hash_de(CODIGO)) and not es_hash(CODIGO) and not es_hash(None)


# --- Admitir registro ------------------------------------------------------------------------


def test_admite_con_el_codigo_y_plazas_libres() -> None:
    caso, _ = admitir(personas=7)

    caso.ejecutar(Origen.WEB, CODIGO)  # no lanza


def test_con_el_codigo_mal_rechaza_sin_contar_las_cuentas() -> None:
    caso, contador = admitir()

    with pytest.raises(RegistroRechazado) as error:
        caso.ejecutar(Origen.WEB, "otro")

    assert error.value.motivo is Motivo.CODIGO_INVALIDO
    assert contador.llamadas == 0


def test_con_8_personas_no_quedan_plazas() -> None:
    caso, _ = admitir(personas=8)

    with pytest.raises(RegistroRechazado) as error:
        caso.ejecutar(Origen.WEB, CODIGO)

    assert error.value.motivo is Motivo.SIN_PLAZAS
    assert "8" not in str(error.value)  # nunca dice cuántas cuentas hay


@pytest.mark.parametrize("guardado", ["", "no-es-un-hash", "apagado:" + hash_de(CODIGO)])
def test_sin_codigo_configurado_no_entra_nadie(guardado: str) -> None:
    caso = AdmitirRegistro(HashFijo(guardado or None), ContadorFijo(0), maximo=8)

    with pytest.raises(RegistroRechazado) as error:
        caso.ejecutar(Origen.WEB, CODIGO)

    assert error.value.motivo is Motivo.NO_DISPONIBLE


def test_el_administrador_no_necesita_codigo_ni_plaza() -> None:
    caso, contador = admitir(personas=8)

    caso.ejecutar(Origen.ADMINISTRADOR, None)  # no lanza

    assert contador.llamadas == 0


def test_otro_origen_se_rechaza_en_el_caso_de_uso() -> None:
    caso, _ = admitir()

    with pytest.raises(RegistroRechazado) as error:
        caso.ejecutar(Origen.OTRO, CODIGO)

    assert error.value.motivo is Motivo.NO_DISPONIBLE


def test_el_tope_debe_ser_positivo() -> None:
    with pytest.raises(ValueError):
        AdmitirRegistro(HashFijo(None), ContadorFijo(0), maximo=0)


# --- Handler de pre-registro -----------------------------------------------------------------


def evento_pre(origen: str = "PreSignUp_SignUp", codigo: object = CODIGO) -> dict[str, Any]:
    return {
        "triggerSource": origen,
        "userPoolId": POOL,
        "request": {
            "userAttributes": {"email": "persona@example.com"},
            "validationData": {"codigoInvitacion": codigo},
        },
        "response": {"autoConfirmUser": False},
    }


def test_pre_registro_devuelve_el_evento_tal_cual() -> None:
    caso, _ = admitir()
    evento = evento_pre()

    assert pre_registro.procesar(evento, caso, POOL) is evento


def test_pre_registro_rechaza_con_el_mensaje_para_la_persona() -> None:
    caso, _ = admitir()

    with pytest.raises(RegistroRechazado, match="El código de invitación no es válido."):
        pre_registro.procesar(evento_pre(codigo="mal"), caso, POOL)


def test_el_alta_por_el_administrador_no_pide_codigo_ni_cuenta_plazas() -> None:
    caso, contador = admitir(personas=8)

    pre_registro.procesar(evento_pre("PreSignUp_AdminCreateUser", codigo=None), caso, POOL)

    assert contador.llamadas == 0


def test_otro_origen_de_registro_se_rechaza() -> None:
    caso, _ = admitir()

    with pytest.raises(RegistroRechazado):
        pre_registro.procesar(evento_pre("PreSignUp_ExternalProvider"), caso, POOL)


def test_un_evento_de_otro_pool_no_se_atiende() -> None:
    caso, _ = admitir()

    with pytest.raises(EventoIlegible):
        pre_registro.procesar(evento_pre() | {"userPoolId": "eu-south-2_otro"}, caso, POOL)


def test_sin_validation_data_es_un_codigo_invalido() -> None:
    caso, _ = admitir()
    evento = evento_pre()
    del evento["request"]["validationData"]

    with pytest.raises(RegistroRechazado) as error:
        pre_registro.procesar(evento, caso, POOL)

    assert error.value.motivo is Motivo.CODIGO_INVALIDO


def test_los_logs_no_llevan_el_codigo_ni_el_email(logs_pre: io.StringIO) -> None:
    caso, _ = admitir()
    pre_registro.procesar(evento_pre(), caso, POOL)
    with pytest.raises(RegistroRechazado):
        pre_registro.procesar(evento_pre(codigo="secreto-mal"), caso, POOL)

    todo = logs_pre.getvalue()
    assert "Registro admitido" in todo and "CODIGO_INVALIDO" in todo  # se capturan de verdad
    assert CODIGO not in todo and "secreto-mal" not in todo and "persona@" not in todo


# --- Handler de tras-confirmar ---------------------------------------------------------------


def evento_tras(origen: str = "PostConfirmation_ConfirmSignUp", **atributos: str) -> dict[str, Any]:
    base = {"sub": SUB, "email": "persona@example.com", "email_verified": "true"}
    return {
        "triggerSource": origen,
        "userPoolId": POOL,
        "request": {"userAttributes": base | atributos},
        "response": {},
    }


def test_tras_confirmar_suscribe_con_su_sub() -> None:
    suscripciones = SuscripcionesFalsas()
    evento = evento_tras()

    assert tras_confirmar.procesar(evento, SuscribirALosAvisos(suscripciones), POOL) is evento
    assert suscripciones.hechas == [("persona@example.com", SUB)]


def test_recuperar_la_contrasena_no_suscribe_otra_vez() -> None:
    suscripciones = SuscripcionesFalsas()

    tras_confirmar.procesar(
        evento_tras("PostConfirmation_ConfirmForgotPassword"),
        SuscribirALosAvisos(suscripciones),
        POOL,
    )

    assert suscripciones.hechas == []


def test_si_la_suscripcion_falla_el_error_sale_sin_datos(logs_tras: io.StringIO) -> None:
    """Sale para que cuente en AWS/Lambda Errors (alarma); sin el email ni el sub."""
    suscripciones = SuscripcionesFalsas(RuntimeError("fallo con persona@example.com"))

    with pytest.raises(tras_confirmar.SuscripcionFallida) as error:
        tras_confirmar.procesar(evento_tras(), SuscribirALosAvisos(suscripciones), POOL)

    assert "persona@" not in str(error.value) and error.value.__cause__ is None
    todo = logs_tras.getvalue()
    assert "No se pudo suscribir" in todo and "RuntimeError" in todo  # se capturan de verdad
    assert "persona@" not in todo and SUB not in todo


def test_un_sub_que_no_es_un_uuid_no_se_suscribe() -> None:
    suscripciones = SuscripcionesFalsas()

    with pytest.raises(tras_confirmar.SuscripcionFallida):
        tras_confirmar.procesar(evento_tras(sub="USER#x"), SuscribirALosAvisos(suscripciones), POOL)

    assert suscripciones.hechas == []
