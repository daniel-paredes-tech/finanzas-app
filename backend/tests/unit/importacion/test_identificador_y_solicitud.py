"""ID determinista de cada fila (CLAUDE.md 3.5, ADR 0020 E7) y la transacción pedida (E2)."""

import re
from datetime import date

from compartido.ids import id_por_hash
from contextos.importacion.dominio.extracto import FilaDelExtracto, TipoDeFila
from contextos.importacion.dominio.identificador import ids_de
from contextos.importacion.dominio.solicitud import solicitud_de

ID_IMPORTACION = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"


def fila(
    numero: int = 2, concepto: str = "CAFE", importe: int = -150, **cambios: object
) -> FilaDelExtracto:
    valores: dict[str, object] = {
        "numero": numero,
        "fecha": date(2026, 11, 28),
        "importe_centimos": importe,
        "concepto": concepto,
        "categoria": "OTROS_GASTOS" if importe < 0 else "OTROS_INGRESOS",
    }
    return FilaDelExtracto(**(valores | cambios))  # type: ignore[arg-type]


def test_el_id_es_el_hash_de_fecha_importe_concepto_y_ocurrencia() -> None:
    [id_] = ids_de([fila()])

    assert id_ == "IMP-" + id_por_hash("2026-11-28", "-150", "CAFE", "1")
    assert re.fullmatch(r"IMP-[0-9a-f]{64}", id_)


def test_las_mismas_filas_dan_los_mismos_ids_aunque_cambie_su_numero_de_linea() -> None:
    assert ids_de([fila(2), fila(3, concepto="BUS")]) == ids_de([fila(7), fila(9, concepto="BUS")])


def test_dos_filas_identicas_se_distinguen_por_la_ocurrencia() -> None:
    """Dos cafés iguales el mismo día: dos movimientos, no uno."""
    primero, segundo, otro = ids_de([fila(2), fila(3), fila(4, concepto="BUS")])

    assert primero != segundo
    assert segundo == "IMP-" + id_por_hash("2026-11-28", "-150", "CAFE", "2")
    assert otro == "IMP-" + id_por_hash("2026-11-28", "-150", "BUS", "1")


def test_el_signo_del_importe_forma_parte_del_id() -> None:
    assert ids_de([fila(importe=-150)]) != ids_de([fila(importe=150)])


def test_un_gasto_pide_una_transaccion_variable_con_tarjeta() -> None:
    sol = solicitud_de(fila(categoria="RESTAURANTES"), "IMP-x", ID_IMPORTACION)

    assert sol.id == "IMP-x"
    assert (sol.tipo, sol.importe_centimos, sol.categoria) == ("GASTO", 150, "RESTAURANTES")
    assert (sol.metodo_pago, sol.naturaleza_gasto) == ("TARJETA", "VARIABLE")
    assert (sol.origen, sol.origen_id, sol.nota) == ("IMPORTACION", ID_IMPORTACION, "CAFE")
    assert sol.fecha == date(2026, 11, 28)


def test_un_ingreso_pide_una_transferencia_sin_naturaleza() -> None:
    sol = solicitud_de(fila(importe=185000, concepto="NOMINA"), "IMP-y", ID_IMPORTACION)

    assert (sol.tipo, sol.importe_centimos, sol.categoria) == ("INGRESO", 185000, "OTROS_INGRESOS")
    assert (sol.metodo_pago, sol.naturaleza_gasto) == ("TRANSFERENCIA", None)


def test_la_fila_sabe_su_tipo_por_el_signo() -> None:
    assert fila(importe=-1).tipo is TipoDeFila.GASTO
    assert fila(importe=1).tipo is TipoDeFila.INGRESO
