"""De bytes a texto (ADR 0020, E1): UTF-8, con o sin BOM; si no, Windows-1252 (Excel)."""

import pytest

from contextos.importacion.dominio.codificacion import decodificar
from contextos.importacion.dominio.errores import ArchivoRechazado

TEXTO = "fecha;concepto;importe\n28/11/2026;CAFÉ AÑO;-1,50\n"


def test_utf8_sin_bom() -> None:
    assert decodificar(TEXTO.encode("utf-8")) == TEXTO


def test_utf8_con_bom_sin_el_bom() -> None:
    assert decodificar(TEXTO.encode("utf-8-sig")) == TEXTO


def test_windows_1252_como_lo_guarda_excel() -> None:
    assert decodificar(TEXTO.encode("cp1252")) == TEXTO


def test_bytes_que_no_son_texto_en_ninguna_de_las_dos() -> None:
    with pytest.raises(ArchivoRechazado) as error:
        decodificar(b"fecha\x81\x8d\x8f\x90\x9d")

    assert "codificación" in str(error.value).lower()


def test_un_archivo_con_bytes_nulos_no_es_texto() -> None:
    """Un .xlsx renombrado a .csv, por ejemplo."""
    with pytest.raises(ArchivoRechazado):
        decodificar(b"PK\x03\x04\x00\x00fecha;concepto")
