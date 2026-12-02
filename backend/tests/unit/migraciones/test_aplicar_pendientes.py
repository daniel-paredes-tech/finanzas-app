"""Tests del caso de uso AplicarMigracionesPendientes, con un registro falso en memoria."""

import pytest

from migraciones.motor.aplicar_pendientes import (
    AplicarMigracionesPendientes,
    MigracionesInconsistentes,
    MigracionFallida,
)
from migraciones.motor.migracion import Migracion


class RegistroFalso:
    """Registro en memoria. Apunta cada llamada en `eventos` para comprobar el orden."""

    def __init__(self, eventos: list[str], aplicadas: set[int] | None = None) -> None:
        self._eventos = eventos
        self._aplicadas = set(aplicadas or set())
        self.ganadas_por_otra: set[int] = set()  # simula otra ejecución que registra antes

    def aplicadas(self) -> set[int]:
        return set(self._aplicadas)

    def registrar(self, numero: int, descripcion: str) -> bool:
        self._eventos.append(f"registrar {numero}")
        if numero in self._aplicadas or numero in self.ganadas_por_otra:
            return False
        self._aplicadas.add(numero)
        return True


def migracion(numero: int, eventos: list[str], *, falla: bool = False) -> Migracion:
    def subir() -> None:
        eventos.append(f"subir {numero}")
        if falla:
            raise RuntimeError("fallo simulado")

    return Migracion(numero, f"migración {numero}", subir)


# --- Aplicar ----------------------------------------------------------------------


def test_aplica_las_pendientes_en_orden_y_registra_cada_una_despues_de_subir() -> None:
    eventos: list[str] = []
    registro = RegistroFalso(eventos)
    # Desordenadas a propósito: el caso de uso las ordena.
    migraciones = [migracion(2, eventos), migracion(1, eventos)]

    informe = AplicarMigracionesPendientes(registro).ejecutar(migraciones)

    assert eventos == ["subir 1", "registrar 1", "subir 2", "registrar 2"]
    assert informe.aplicadas == (1, 2)
    assert informe.ya_aplicadas == ()


def test_la_segunda_ejecucion_no_aplica_nada() -> None:
    eventos: list[str] = []
    registro = RegistroFalso(eventos)
    migraciones = [migracion(1, eventos), migracion(2, eventos)]
    caso_de_uso = AplicarMigracionesPendientes(registro)

    caso_de_uso.ejecutar(migraciones)
    eventos.clear()
    informe = caso_de_uso.ejecutar(migraciones)

    assert eventos == []
    assert informe.aplicadas == ()
    assert informe.ya_aplicadas == (1, 2)


def test_solo_aplica_las_que_faltan() -> None:
    eventos: list[str] = []
    registro = RegistroFalso(eventos, aplicadas={1})

    informe = AplicarMigracionesPendientes(registro).ejecutar(
        [migracion(1, eventos), migracion(2, eventos)]
    )

    assert eventos == ["subir 2", "registrar 2"]
    assert informe.aplicadas == (2,)
    assert informe.ya_aplicadas == (1,)


def test_sin_migraciones_no_hace_nada() -> None:
    informe = AplicarMigracionesPendientes(RegistroFalso([])).ejecutar([])

    assert informe.aplicadas == ()


def test_si_otra_ejecucion_registra_antes_no_es_un_error() -> None:
    eventos: list[str] = []
    registro = RegistroFalso(eventos)
    registro.ganadas_por_otra = {1}

    informe = AplicarMigracionesPendientes(registro).ejecutar([migracion(1, eventos)])

    assert informe.aplicadas == ()
    assert informe.registradas_por_otra == (1,)


# --- Fallos ------------------------------------------------------------------------


def test_si_una_falla_para_y_no_la_registra_ni_sigue_con_las_siguientes() -> None:
    eventos: list[str] = []
    registro = RegistroFalso(eventos)
    migraciones = [migracion(1, eventos), migracion(2, eventos, falla=True), migracion(3, eventos)]

    with pytest.raises(MigracionFallida) as error:
        AplicarMigracionesPendientes(registro).ejecutar(migraciones)

    assert eventos == ["subir 1", "registrar 1", "subir 2"]
    assert error.value.numero == 2
    assert error.value.aplicadas_antes == (1,)
    assert isinstance(error.value.__cause__, RuntimeError)
    assert registro.aplicadas() == {1}


# --- Simular -----------------------------------------------------------------------


def test_simular_lista_las_pendientes_sin_ejecutar_ni_registrar() -> None:
    eventos: list[str] = []
    registro = RegistroFalso(eventos, aplicadas={1})

    informe = AplicarMigracionesPendientes(registro).ejecutar(
        [migracion(1, eventos), migracion(2, eventos), migracion(3, eventos)], simular=True
    )

    assert eventos == []
    assert informe.pendientes == (2, 3)
    assert informe.aplicadas == ()
    assert registro.aplicadas() == {1}


# --- Inconsistencias: no se ejecuta nada -------------------------------------------


@pytest.mark.parametrize(
    ("en_disco", "aplicadas", "motivo"),
    [
        ([1, 1], set(), "repetid"),
        ([1, 3], set(), "hueco"),
        ([2, 3], set(), "hueco"),  # tienen que empezar en 0001
        ([1], {1, 2}, "no están en disco"),  # ¿rama equivocada?
        ([1, 2, 3], {1, 3}, "anterior"),  # la 2 está pendiente pero la 3 ya se aplicó
    ],
)
def test_se_niega_a_ejecutar_si_hay_inconsistencias(
    en_disco: list[int], aplicadas: set[int], motivo: str
) -> None:
    eventos: list[str] = []
    registro = RegistroFalso(eventos, aplicadas=aplicadas)

    with pytest.raises(MigracionesInconsistentes, match=motivo):
        AplicarMigracionesPendientes(registro).ejecutar([migracion(n, eventos) for n in en_disco])

    assert eventos == []


def test_las_inconsistencias_tambien_paran_la_simulacion() -> None:
    with pytest.raises(MigracionesInconsistentes):
        AplicarMigracionesPendientes(RegistroFalso([])).ejecutar(
            [migracion(1, []), migracion(3, [])], simular=True
        )
