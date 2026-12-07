"""ProyectarTransaccion y RecalcularResumenDelMes con puertos falsos (ADR 0017).

Lo importante: el resultado no depende de que los eventos lleguen repetidos o desordenados.
"""

import itertools
from datetime import date

import pytest

from compartido.mes import Mes
from contextos.informes.aplicacion.cambio_de_transaccion import (
    CambioDeTransaccion,
    Eliminada,
    Modificada,
    Registrada,
    TransaccionRecibida,
)
from contextos.informes.aplicacion.proyectar_transaccion import ProyectarTransaccion
from contextos.informes.aplicacion.recalcular_resumen_del_mes import (
    DemasiadosConflictos,
    RecalcularResumenDelMes,
)
from contextos.informes.dominio.movimiento import Movimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from tests.unit.informes.falsos import (
    AHORA,
    DICIEMBRE,
    OTRO_USUARIO,
    USUARIO,
    CopiasEnMemoria,
    RelojFalso,
    ResumenesEnMemoria,
    movimiento,
)

NOVIEMBRE = Mes(2026, 11)


class Escenario:
    def __init__(self) -> None:
        self.copias = CopiasEnMemoria()
        self.resumenes = ResumenesEnMemoria()
        self.reloj = RelojFalso()
        self.recalcular = RecalcularResumenDelMes(self.resumenes, self.copias, self.reloj)
        self.proyectar = ProyectarTransaccion(self.copias, self.recalcular, self.reloj)

    def aplicar(self, *cambios: CambioDeTransaccion, usuario: str = USUARIO) -> None:
        for cambio in cambios:
            self.proyectar.ejecutar(usuario, cambio)

    def resumen(self, mes: Mes = DICIEMBRE, usuario: str = USUARIO) -> ResumenMensual | None:
        guardado = self.resumenes.obtener(usuario, mes)
        return None if guardado is None else guardado.resumen


def rec(m: Movimiento) -> TransaccionRecibida:
    return TransaccionRecibida(m, ())


def registrada(m: Movimiento) -> Registrada:
    return Registrada(rec(m))


V1 = movimiento(importe_centimos=1250, version=1)
V2 = movimiento(importe_centimos=999, version=2)
EDICION = Modificada(rec(V1), rec(V2))
# Mover a noviembre (ADR 0002): Eliminada en diciembre (v2) + Registrada en noviembre (v3).
EN_NOVIEMBRE = movimiento(importe_centimos=999, version=3, fecha=date(2026, 11, 30))


def test_registrar_crea_el_resumen() -> None:
    escenario = Escenario()

    escenario.aplicar(registrada(V1))

    assert escenario.resumen() == ResumenMensual.calcular(DICIEMBRE, [V1])
    guardado = escenario.resumenes.obtener(USUARIO, DICIEMBRE)
    assert guardado is not None
    assert (guardado.version, guardado.creado_en, guardado.recalculado_en) == (1, AHORA, AHORA)


def test_editar_y_borrar() -> None:
    escenario = Escenario()

    escenario.aplicar(registrada(V1), EDICION)
    assert escenario.resumen() == ResumenMensual.calcular(DICIEMBRE, [V2])

    escenario.aplicar(Eliminada(rec(V2)))
    assert escenario.resumen() == ResumenMensual(DICIEMBRE)  # queda en ceros, no se borra


def test_mover_de_mes_actualiza_los_dos() -> None:
    escenario = Escenario()

    escenario.aplicar(registrada(V1), EDICION, Eliminada(rec(V2)), registrada(EN_NOVIEMBRE))

    assert escenario.resumen(DICIEMBRE) == ResumenMensual(DICIEMBRE)
    assert escenario.resumen(NOVIEMBRE) == ResumenMensual.calcular(NOVIEMBRE, [EN_NOVIEMBRE])


HISTORIA: list[CambioDeTransaccion] = [
    registrada(V1),
    EDICION,
    Eliminada(rec(V2)),
    registrada(EN_NOVIEMBRE),
]


@pytest.mark.parametrize("orden", list(itertools.permutations(range(len(HISTORIA)))))
def test_en_cualquier_orden_el_resultado_es_el_mismo(orden: tuple[int, ...]) -> None:
    """Las 24 permutaciones de la historia de un movimiento acaban igual."""
    escenario = Escenario()

    escenario.aplicar(*(HISTORIA[i] for i in orden))

    assert escenario.resumen(DICIEMBRE) == ResumenMensual(DICIEMBRE)
    assert escenario.resumen(NOVIEMBRE) == ResumenMensual.calcular(NOVIEMBRE, [EN_NOVIEMBRE])


def test_un_evento_repetido_no_cambia_nada_ni_escribe() -> None:
    escenario = Escenario()
    escenario.aplicar(registrada(V1), EDICION)
    escrituras = escenario.resumenes.escrituras

    escenario.aplicar(EDICION, registrada(V1), EDICION)

    assert escenario.resumen() == ResumenMensual.calcular(DICIEMBRE, [V2])
    assert escenario.resumenes.escrituras == escrituras  # sin resúmenes repetidos


def test_una_registrada_atrasada_no_resucita_lo_borrado() -> None:
    escenario = Escenario()

    escenario.aplicar(Eliminada(rec(V1)), registrada(V1))

    assert escenario.resumen() == ResumenMensual(DICIEMBRE)


def test_si_la_copia_ya_estaba_igualmente_se_recalcula() -> None:
    """La Lambda murió entre la copia y el recálculo: el reintento debe arreglar el resumen."""
    escenario = Escenario()
    escenario.copias.guardar(USUARIO, V1, AHORA)  # copia escrita, resumen no

    escenario.aplicar(registrada(V1))

    assert escenario.resumen() == ResumenMensual.calcular(DICIEMBRE, [V1])


def test_cada_usuario_tiene_su_resumen() -> None:
    escenario = Escenario()

    escenario.aplicar(registrada(V1))
    escenario.aplicar(registrada(movimiento(importe_centimos=5)), usuario=OTRO_USUARIO)

    assert escenario.resumen() == ResumenMensual.calcular(DICIEMBRE, [V1])
    assert escenario.resumen(usuario=OTRO_USUARIO) == ResumenMensual.calcular(
        DICIEMBRE, [movimiento(importe_centimos=5)]
    )


def test_un_recalculo_que_choca_relee_y_no_pisa_al_otro() -> None:
    """Otro recálculo escribe entre la lectura y la escritura: se reintenta con datos nuevos."""
    escenario = Escenario()
    escenario.aplicar(registrada(V1))
    otro = movimiento("tx-2", importe_centimos=500)

    def otro_recalculo_entre_medias() -> None:
        escenario.copias.guardar(USUARIO, otro, AHORA)
        RecalcularResumenDelMes(escenario.resumenes, escenario.copias, escenario.reloj).ejecutar(
            USUARIO, DICIEMBRE
        )

    escenario.resumenes.antes_de_guardar = otro_recalculo_entre_medias
    escenario.aplicar(EDICION)

    assert escenario.resumen() == ResumenMensual.calcular(DICIEMBRE, [V2, otro])
    guardado = escenario.resumenes.obtener(USUARIO, DICIEMBRE)
    # v1 al registrar, v2 el recálculo de en medio. El primero choca, relee, calcula lo mismo
    # que ya hay y no escribe: no hay una v3 repetida.
    assert guardado is not None and guardado.version == 2
    assert guardado.creado_en == AHORA  # se conserva la fecha de creación
    assert escenario.resumenes.escrituras == 2


def test_si_choca_siempre_falla_para_que_se_reintente_el_evento() -> None:
    class SiempreCambiado(ResumenesEnMemoria):
        def guardar(self, *args: object, **kwargs: object) -> None:
            from contextos.informes.aplicacion.repositorio_resumenes import ResumenCambiado

            raise ResumenCambiado()

    escenario = Escenario()
    escenario.resumenes = SiempreCambiado()
    escenario.recalcular = RecalcularResumenDelMes(
        escenario.resumenes, escenario.copias, escenario.reloj
    )

    with pytest.raises(DemasiadosConflictos):
        escenario.recalcular.ejecutar(USUARIO, DICIEMBRE)


def test_recalcular_un_mes_vacio_sin_resumen_lo_crea_en_ceros() -> None:
    escenario = Escenario()

    assert escenario.recalcular.ejecutar(USUARIO, DICIEMBRE) is True
    assert escenario.recalcular.ejecutar(USUARIO, DICIEMBRE) is False
    assert escenario.resumen() == ResumenMensual(DICIEMBRE)


def test_si_el_otro_dejo_un_resultado_viejo_el_reintento_lo_corrige() -> None:
    """El de en medio leyó las copias antes de la edición y guarda un resumen viejo: el primero
    choca, relee y escribe el bueno encima (v3)."""
    from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado

    escenario = Escenario()
    escenario.aplicar(registrada(V1))

    def recalculo_viejo_entre_medias() -> None:
        viejo = ResumenGuardado(ResumenMensual.calcular(DICIEMBRE, [V1]), 2, AHORA, AHORA)
        escenario.resumenes.guardados[(USUARIO, DICIEMBRE)] = viejo

    escenario.resumenes.antes_de_guardar = recalculo_viejo_entre_medias
    escenario.aplicar(EDICION)

    guardado = escenario.resumenes.obtener(USUARIO, DICIEMBRE)
    assert guardado is not None
    assert guardado.resumen == ResumenMensual.calcular(DICIEMBRE, [V2])
    assert guardado.version == 3


# Cambio de fecha dentro del mismo mes (revisión de arquitectura de la etapa 5, R1): el REMOVE (v1,
# día 3) y el INSERT (v2, día 20) caen en la misma clave INFTX#2026-12#<id>.
MISMO_MES_V1 = movimiento(version=1, fecha=date(2026, 12, 3))
MISMO_MES_V2 = movimiento(version=2, fecha=date(2026, 12, 20), importe_centimos=777)
HISTORIA_MISMO_MES: list[CambioDeTransaccion] = [
    registrada(MISMO_MES_V1),
    Eliminada(rec(MISMO_MES_V1)),
    registrada(MISMO_MES_V2),
]


@pytest.mark.parametrize("orden", list(itertools.permutations(range(len(HISTORIA_MISMO_MES)))))
def test_cambiar_de_dia_sin_cambiar_de_mes_en_cualquier_orden(orden: tuple[int, ...]) -> None:
    escenario = Escenario()

    escenario.aplicar(*(HISTORIA_MISMO_MES[i] for i in orden))

    assert escenario.resumen() == ResumenMensual.calcular(DICIEMBRE, [MISMO_MES_V2])
