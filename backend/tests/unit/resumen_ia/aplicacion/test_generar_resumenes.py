"""GenerarResumenesDelMes: un email por persona y mes, como mucho (ADR 0026, D3).

Orden por persona: ¿ya enviado? → la IA redacta → marca condicional → envío. Si el envío falla,
se quita la marca para que un reintento lo envíe. Un fallo con una persona no para a las demás:
al final se lanza `FallosAlEnviar` para que el Scheduler reintente (las marcas evitan repetir).
"""

from datetime import UTC, datetime

import pytest

from contextos.resumen_ia.aplicacion.generar_resumenes_del_mes import (
    FallosAlEnviar,
    GenerarResumenesDelMes,
    ResultadoDelEnvio,
)
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes
from tests.unit.resumen_ia.dobles import (
    DICIEMBRE,
    NOVIEMBRE,
    OCTUBRE,
    OTRO_USUARIO,
    USUARIO,
    CopiasEnMemoria,
    MarcasEnMemoria,
    NotificadorFalso,
    RedactorFalso,
    RelojFalso,
    cifras,
)


class Escenario:
    def __init__(self, reloj: RelojFalso | None = None) -> None:
        self.copias = CopiasEnMemoria()
        self.marcas = MarcasEnMemoria()
        self.redactor = RedactorFalso()
        self.notificador = NotificadorFalso()
        self.caso = GenerarResumenesDelMes(
            self.copias, self.marcas, self.redactor, self.notificador, reloj or RelojFalso()
        )

    def con_copia(self, usuario: str, **opciones: object) -> "Escenario":
        datos = cifras(**opciones)  # type: ignore[arg-type]
        self.copias.guardar(usuario, datos, 1)
        return self

    def destinatarios(self) -> list[str]:
        return [u for u, _, _ in self.notificador.enviados]


def test_envia_el_resumen_del_mes_anterior_a_cada_persona() -> None:
    escenario = Escenario().con_copia(USUARIO).con_copia(OTRO_USUARIO)
    escenario.con_copia(USUARIO, mes=DICIEMBRE)  # el mes en curso no se resume

    resultado = escenario.caso.ejecutar()

    assert resultado == ResultadoDelEnvio(NOVIEMBRE, enviados=2)
    assert sorted(escenario.destinatarios()) == sorted([USUARIO, OTRO_USUARIO])
    assert {r.mes for _, r, _ in escenario.notificador.enviados} == {NOVIEMBRE}
    assert escenario.marcas.marcas == {(USUARIO, NOVIEMBRE), (OTRO_USUARIO, NOVIEMBRE)}


def test_el_mes_es_el_anterior_en_hora_de_madrid() -> None:
    """30/11 a las 23:30 UTC ya es 1 de diciembre en Madrid: toca noviembre, no octubre."""
    reloj = RelojFalso(datetime(2026, 11, 30, 23, 30, tzinfo=UTC))
    escenario = Escenario(reloj).con_copia(USUARIO)

    assert escenario.caso.ejecutar().mes == NOVIEMBRE


def test_un_mes_explicito_sustituye_al_del_reloj() -> None:
    escenario = Escenario().con_copia(USUARIO, mes=OCTUBRE)

    resultado = escenario.caso.ejecutar(OCTUBRE)

    assert resultado == ResultadoDelEnvio(OCTUBRE, enviados=1)


def test_dos_ejecuciones_envian_un_solo_email() -> None:
    escenario = Escenario().con_copia(USUARIO)

    escenario.caso.ejecutar()
    segunda = escenario.caso.ejecutar()

    assert segunda == ResultadoDelEnvio(NOVIEMBRE, ya_enviados=1)
    assert escenario.destinatarios() == [USUARIO]
    # La segunda vez ni siquiera se llama a la IA: no se paga por un email que no se envía.
    assert len(escenario.redactor.recibidos) == 1


def test_sin_movimientos_no_hay_email_ni_marca() -> None:
    escenario = Escenario().con_copia(
        USUARIO,
        ingresos=0,
        gastos=0,
        fijos=0,
        variables=0,
        por_categoria={},
        tasa=None,
        num_transacciones=0,
    )

    resultado = escenario.caso.ejecutar()

    assert resultado == ResultadoDelEnvio(NOVIEMBRE, sin_movimientos=1)
    assert escenario.notificador.enviados == [] and escenario.marcas.marcas == set()
    assert escenario.redactor.recibidos == []


def test_el_resumen_incluye_la_comparacion_con_el_mes_anterior() -> None:
    escenario = Escenario().con_copia(USUARIO).con_copia(USUARIO, mes=OCTUBRE, gastos=120000)

    escenario.caso.ejecutar()

    [(_, resumen, comentario)] = escenario.notificador.enviados
    assert resumen.anterior is not None and resumen.anterior.mes == OCTUBRE
    assert comentario is not None


def test_a_la_ia_solo_le_llega_el_resumen() -> None:
    """El puerto no recibe el usuario: no hay forma de que llegue al modelo (D4)."""
    escenario = Escenario().con_copia(USUARIO)

    escenario.caso.ejecutar()

    [recibido] = escenario.redactor.recibidos
    assert isinstance(recibido, ResumenDelMes)
    assert USUARIO not in repr(recibido)


def test_si_la_ia_no_cumple_se_envia_sin_comentario() -> None:
    escenario = Escenario().con_copia(USUARIO)
    escenario.redactor.imposible = True

    resultado = escenario.caso.ejecutar()

    assert resultado == ResultadoDelEnvio(NOVIEMBRE, enviados=1, sin_comentario=1)
    [(_, _, comentario)] = escenario.notificador.enviados
    assert comentario is None


def test_un_fallo_de_la_ia_no_marca_y_no_para_a_los_demas() -> None:
    escenario = Escenario().con_copia(USUARIO, ingresos=123456, tasa=None)
    escenario.con_copia(OTRO_USUARIO)
    escenario.redactor.fallar_con_ingresos = {123456}

    with pytest.raises(FallosAlEnviar) as error:
        escenario.caso.ejecutar()

    assert error.value.resultado == ResultadoDelEnvio(NOVIEMBRE, enviados=1, fallidos=1)
    assert escenario.destinatarios() == [OTRO_USUARIO]
    assert (USUARIO, NOVIEMBRE) not in escenario.marcas.marcas


def test_un_fallo_del_envio_quita_la_marca_y_el_reintento_lo_envia() -> None:
    escenario = Escenario().con_copia(USUARIO).con_copia(OTRO_USUARIO)
    escenario.notificador.fallar_para = {USUARIO}

    with pytest.raises(FallosAlEnviar) as error:
        escenario.caso.ejecutar()

    assert error.value.resultado == ResultadoDelEnvio(NOVIEMBRE, enviados=1, fallidos=1)
    assert (USUARIO, NOVIEMBRE) not in escenario.marcas.marcas

    escenario.notificador.fallar_para = set()
    reintento = escenario.caso.ejecutar()

    assert reintento == ResultadoDelEnvio(NOVIEMBRE, enviados=1, ya_enviados=1)
    assert sorted(escenario.destinatarios()) == sorted([USUARIO, OTRO_USUARIO])


def test_un_envio_incierto_conserva_la_marca_y_no_se_repite() -> None:
    """SNS no respondió a tiempo: el email pudo salir. Quitar la marca podría mandar dos;
    se deja, y la persona cuenta como fallida (preferible perder uno a mandar dos, D3)."""
    escenario = Escenario().con_copia(USUARIO)
    escenario.notificador.incierto_para = {USUARIO}

    with pytest.raises(FallosAlEnviar) as error:
        escenario.caso.ejecutar()

    assert error.value.resultado == ResultadoDelEnvio(NOVIEMBRE, fallidos=1)
    assert (USUARIO, NOVIEMBRE) in escenario.marcas.marcas

    escenario.notificador.incierto_para = set()
    reintento = escenario.caso.ejecutar()

    assert reintento == ResultadoDelEnvio(NOVIEMBRE, ya_enviados=1)
    assert escenario.notificador.enviados == []


def test_si_otra_ejecucion_marca_antes_no_se_envia() -> None:
    escenario = Escenario().con_copia(USUARIO)
    escenario.marcas.marcar_falla_por_carrera = {USUARIO}

    resultado = escenario.caso.ejecutar()

    assert resultado == ResultadoDelEnvio(NOVIEMBRE, ya_enviados=1)
    assert escenario.notificador.enviados == []


def test_el_error_no_lleva_datos_de_las_personas() -> None:
    escenario = Escenario().con_copia(USUARIO)
    escenario.notificador.fallar_para = {USUARIO}

    with pytest.raises(FallosAlEnviar) as error:
        escenario.caso.ejecutar()

    assert USUARIO not in str(error.value)
