"""Tests del dominio de presupuestos: reglas del límite, versión y cuándo se supera."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import PresupuestoInvalido
from contextos.presupuestos.dominio.presupuesto import MAX_LIMITE_CENTIMOS, Presupuesto

INICIO = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)


def test_crear_empieza_en_la_version_1() -> None:
    presupuesto = Presupuesto.crear(CategoriaGasto.OCIO, 20000, INICIO)

    assert presupuesto.version == 1
    assert presupuesto.creado_en == presupuesto.actualizado_en == INICIO


def test_cambiar_el_limite_sube_la_version_y_conserva_la_creacion() -> None:
    despues = INICIO + timedelta(hours=1)

    cambiado = Presupuesto.crear(CategoriaGasto.OCIO, 20000, INICIO).cambiar_limite(5000, despues)

    assert (cambiado.limite_centimos, cambiado.version) == (5000, 2)
    assert (cambiado.creado_en, cambiado.actualizado_en) == (INICIO, despues)
    assert cambiado.categoria is CategoriaGasto.OCIO


@pytest.mark.parametrize("limite", [1, MAX_LIMITE_CENTIMOS])
def test_limites_validos(limite: int) -> None:
    assert Presupuesto.crear(CategoriaGasto.OCIO, limite, INICIO).limite_centimos == limite


@pytest.mark.parametrize("limite", [0, -1, MAX_LIMITE_CENTIMOS + 1, True, 12.0, "200"])
def test_limites_invalidos(limite: object) -> None:
    with pytest.raises(PresupuestoInvalido) as error:
        Presupuesto.crear(CategoriaGasto.OCIO, limite, INICIO)  # type: ignore[arg-type]

    assert error.value.errores[0].campo == "limite_centimos"


def test_el_mensaje_de_error_no_lleva_el_importe() -> None:
    with pytest.raises(PresupuestoInvalido) as error:
        Presupuesto.crear(CategoriaGasto.OCIO, -987654, INICIO)

    assert "987654" not in str(error.value)


def test_la_categoria_debe_ser_de_gasto() -> None:
    with pytest.raises(PresupuestoInvalido) as error:
        Presupuesto.crear("NOMINA", 100, INICIO)  # type: ignore[arg-type]

    assert error.value.errores[0].campo == "categoria"


def test_los_instantes_van_en_utc() -> None:
    madrid = timezone(timedelta(hours=1))

    with pytest.raises(PresupuestoInvalido):
        Presupuesto.crear(CategoriaGasto.OCIO, 100, INICIO.astimezone(madrid))


@pytest.mark.parametrize("version", [0, -1, True])
def test_version_invalida(version: object) -> None:
    with pytest.raises(PresupuestoInvalido):
        Presupuesto(CategoriaGasto.OCIO, 100, version, INICIO, INICIO)  # type: ignore[arg-type]


def test_actualizado_no_puede_ser_anterior_a_creado() -> None:
    with pytest.raises(PresupuestoInvalido):
        Presupuesto(CategoriaGasto.OCIO, 100, 1, INICIO, INICIO - timedelta(seconds=1))


@pytest.mark.parametrize(
    ("gastado", "superado"),
    [(0, False), (19999, False), (20000, False), (20001, True)],
)
def test_se_supera_al_pasar_del_limite_no_al_llegar(gastado: int, superado: bool) -> None:
    """Gastar exactamente el límite es cumplir el presupuesto, no superarlo."""
    presupuesto = Presupuesto.crear(CategoriaGasto.OCIO, 20000, INICIO)

    assert presupuesto.superado_por(gastado) is superado


def test_categoria_desde_texto() -> None:
    assert CategoriaGasto.desde_texto("OCIO") is CategoriaGasto.OCIO
    assert CategoriaGasto.desde_texto("NOMINA") is None
    assert CategoriaGasto.desde_texto("ocio") is None
    assert CategoriaGasto.desde_texto(3) is None
