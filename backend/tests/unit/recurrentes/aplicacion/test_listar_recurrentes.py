"""Tests de ListarRecurrentes: por día del mes y, a igual día, por nombre."""

from contextos.recurrentes.aplicacion.crear_recurrente import CrearRecurrente
from contextos.recurrentes.aplicacion.listar_recurrentes import ListarRecurrentes
from tests.unit.recurrentes.dobles import RecurrentesEnMemoria
from tests.unit.recurrentes.fabricas import OTRO_USUARIO, USUARIO, RelojFalso, datos, id_numero


def test_por_dia_y_nombre_sin_mayusculas() -> None:
    repositorio, reloj = RecurrentesEnMemoria(), RelojFalso()
    crear = CrearRecurrente(repositorio, reloj)
    for n, (nombre, dia) in enumerate([("Luz", 20), ("gimnasio", 1), ("Alquiler", 1)]):
        crear.ejecutar(USUARIO, id_numero(n), datos(nombre=nombre, dia_del_mes=dia))
    crear.ejecutar(OTRO_USUARIO, id_numero(9), datos(nombre="Ajeno"))

    nombres = [r.datos.nombre for r in ListarRecurrentes(repositorio).ejecutar(USUARIO)]

    assert nombres == ["Alquiler", "gimnasio", "Luz"]
