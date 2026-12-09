"""Tests de crear, cambiar, obtener, listar y eliminar presupuestos (bloqueo optimista)."""

import pytest

from contextos.presupuestos.aplicacion.cambiar_limite import CambiarLimite
from contextos.presupuestos.aplicacion.crear_presupuesto import CrearPresupuesto
from contextos.presupuestos.aplicacion.eliminar_presupuesto import EliminarPresupuesto
from contextos.presupuestos.aplicacion.listar_presupuestos import ListarPresupuestos
from contextos.presupuestos.aplicacion.obtener_presupuesto import ObtenerPresupuesto
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import (
    PresupuestoNoEncontrado,
    PresupuestoYaExiste,
    VersionDistinta,
)
from tests.unit.presupuestos.dobles import (
    INICIO,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    RepositorioEnMemoria,
)

OCIO = CategoriaGasto.OCIO


def preparar() -> tuple[RepositorioEnMemoria, RelojFalso]:
    repositorio, reloj = RepositorioEnMemoria(), RelojFalso()
    CrearPresupuesto(repositorio, reloj).ejecutar(USUARIO, OCIO, 20000)
    return repositorio, reloj


def test_crear() -> None:
    repositorio, _ = preparar()

    guardado = repositorio.obtener(USUARIO, OCIO)
    assert guardado is not None
    assert (guardado.limite_centimos, guardado.version, guardado.creado_en) == (20000, 1, INICIO)


def test_crear_otra_vez_la_misma_categoria_es_un_error() -> None:
    repositorio, reloj = preparar()

    with pytest.raises(PresupuestoYaExiste):
        CrearPresupuesto(repositorio, reloj).ejecutar(USUARIO, OCIO, 5000)
    assert repositorio.items[(USUARIO, OCIO)].limite_centimos == 20000


def test_cada_usuario_tiene_los_suyos() -> None:
    repositorio, reloj = preparar()

    CrearPresupuesto(repositorio, reloj).ejecutar(OTRO_USUARIO, OCIO, 100)

    assert [p.limite_centimos for p in ListarPresupuestos(repositorio).ejecutar(USUARIO)] == [20000]
    with pytest.raises(PresupuestoNoEncontrado):
        ObtenerPresupuesto(repositorio).ejecutar(OTRO_USUARIO, CategoriaGasto.ROPA)


def test_cambiar_limite_con_la_version_actual() -> None:
    repositorio, reloj = preparar()

    cambiado = CambiarLimite(repositorio, reloj).ejecutar(USUARIO, OCIO, 1, 5000)

    assert (cambiado.limite_centimos, cambiado.version) == (5000, 2)
    assert repositorio.items[(USUARIO, OCIO)] == cambiado


def test_cambiar_limite_con_una_version_antigua_da_version_distinta() -> None:
    repositorio, reloj = preparar()
    CambiarLimite(repositorio, reloj).ejecutar(USUARIO, OCIO, 1, 5000)

    with pytest.raises(VersionDistinta):
        CambiarLimite(repositorio, reloj).ejecutar(USUARIO, OCIO, 1, 7000)
    assert repositorio.items[(USUARIO, OCIO)].limite_centimos == 5000


def test_cambiar_uno_que_no_existe() -> None:
    repositorio, reloj = preparar()

    with pytest.raises(PresupuestoNoEncontrado):
        CambiarLimite(repositorio, reloj).ejecutar(USUARIO, CategoriaGasto.ROPA, 1, 5000)


def test_eliminar() -> None:
    repositorio, _ = preparar()

    EliminarPresupuesto(repositorio).ejecutar(USUARIO, OCIO, 1)

    assert ListarPresupuestos(repositorio).ejecutar(USUARIO) == []


def test_eliminar_con_una_version_antigua() -> None:
    repositorio, reloj = preparar()
    CambiarLimite(repositorio, reloj).ejecutar(USUARIO, OCIO, 1, 5000)

    with pytest.raises(VersionDistinta):
        EliminarPresupuesto(repositorio).ejecutar(USUARIO, OCIO, 1)


def test_listar_por_categoria() -> None:
    repositorio, reloj = preparar()
    CrearPresupuesto(repositorio, reloj).ejecutar(USUARIO, CategoriaGasto.ALIMENTACION, 30000)

    categorias = [p.categoria for p in ListarPresupuestos(repositorio).ejecutar(USUARIO)]

    assert categorias == [CategoriaGasto.ALIMENTACION, OCIO]
