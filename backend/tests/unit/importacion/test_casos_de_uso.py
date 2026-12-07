"""Casos de uso de importacion (ADR 0020) con puertos falsos."""

from datetime import date, timedelta

import pytest

from compartido.ids import id_por_hash
from contextos.importacion.aplicacion.cambio_de_transaccion import (
    HuellaEliminada,
    HuellaModificada,
    HuellaRegistrada,
)
from contextos.importacion.aplicacion.clave_de_archivo import clave_del_archivo, leer_clave
from contextos.importacion.aplicacion.obtener_importacion import ObtenerImportacion
from contextos.importacion.aplicacion.pedir_url_de_subida import PedirUrlDeSubida
from contextos.importacion.aplicacion.procesar_archivo import (
    PAUSA_ENTRE_SOLICITUDES,
    ProcesarArchivo,
)
from contextos.importacion.aplicacion.proyectar_huella import ProyectarHuella
from contextos.importacion.dominio.errores import (
    ImportacionNoEncontrada,
    ImportacionYaExiste,
    LimiteDeImportaciones,
)
from contextos.importacion.dominio.huella import Huella
from contextos.importacion.dominio.importacion import Estado, Importacion, PosibleDuplicada
from tests.unit.importacion.falsos import (
    AHORA,
    ID,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    AlmacenEnMemoria,
    HuellasEnMemoria,
    ImportacionesEnMemoria,
    SolicitudesEnMemoria,
    etag_de,
)

CSV = (
    b"fecha;concepto;importe\n"
    b"28/11/2026;SUPERMERCADO;-23,40\n"
    b"29/11/2026;FECHA MAL;mal\n"
    b"30/11/2026;NOMINA;1.850,00\n"
)


# --- Pedir la URL de subida -----------------------------------------------------------------


def test_pedir_la_url_crea_la_importacion_y_gasta_cupo() -> None:
    importaciones, almacen = ImportacionesEnMemoria(), AlmacenEnMemoria()

    importacion, url = PedirUrlDeSubida(importaciones, almacen, lambda: AHORA).ejecutar(USUARIO, ID)

    assert importacion == Importacion(ID, Estado.ESPERANDO_ARCHIVO, AHORA)
    assert importaciones.obtener(USUARIO, ID) == importacion
    assert url.campos == {"key": f"{USUARIO}/{ID}.csv", "tamano": "1048576"}
    assert importaciones.cupos == {(USUARIO, date(2026, 12, 7)): 1}


def test_la_cuarta_importacion_del_dia_no_se_crea() -> None:
    importaciones = ImportacionesEnMemoria()
    pedir = PedirUrlDeSubida(importaciones, AlmacenEnMemoria(), lambda: AHORA)
    for n in range(3):
        pedir.ejecutar(USUARIO, f"{n}c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f")

    with pytest.raises(LimiteDeImportaciones):
        pedir.ejecutar(USUARIO, ID)

    assert importaciones.obtener(USUARIO, ID) is None
    # Otro día, u otra persona, sí.
    PedirUrlDeSubida(importaciones, AlmacenEnMemoria(), lambda: AHORA + timedelta(days=1)).ejecutar(
        USUARIO, ID
    )
    pedir.ejecutar(OTRO_USUARIO, OTRO_ID)


def test_un_id_repetido_no_gasta_cupo() -> None:
    importaciones = ImportacionesEnMemoria()
    pedir = PedirUrlDeSubida(importaciones, AlmacenEnMemoria(), lambda: AHORA)
    pedir.ejecutar(USUARIO, ID)

    with pytest.raises(ImportacionYaExiste):
        pedir.ejecutar(USUARIO, ID)

    assert importaciones.cupos == {(USUARIO, date(2026, 12, 7)): 1}


# --- Obtener --------------------------------------------------------------------------------


def test_obtener_solo_la_propia() -> None:
    importaciones = ImportacionesEnMemoria()
    PedirUrlDeSubida(importaciones, AlmacenEnMemoria(), lambda: AHORA).ejecutar(USUARIO, ID)

    assert (
        ObtenerImportacion(importaciones).ejecutar(USUARIO, ID).estado is Estado.ESPERANDO_ARCHIVO
    )
    with pytest.raises(ImportacionNoEncontrada):
        ObtenerImportacion(importaciones).ejecutar(OTRO_USUARIO, ID)


# --- Procesar el archivo --------------------------------------------------------------------


class Escenario:
    def __init__(self) -> None:
        self.importaciones = ImportacionesEnMemoria()
        self.solicitudes = SolicitudesEnMemoria()
        self.huellas = HuellasEnMemoria()
        self.almacen = AlmacenEnMemoria()
        self.pausas: list[float] = []

    def pedir(self, id_: str = ID) -> str:
        PedirUrlDeSubida(self.importaciones, self.almacen, lambda: AHORA).ejecutar(USUARIO, id_)
        return clave_del_archivo(USUARIO, id_)

    def procesar(self, id_: str = ID, datos: bytes | None = CSV, etag: str | None = None) -> bool:
        """Como el evento de S3: por defecto, con el etag del archivo que hay ahora."""
        clave = clave_del_archivo(USUARIO, id_)
        if datos is not None:
            self.almacen.archivos[clave] = datos
        if etag is None:
            guardado = self.almacen.archivos.get(clave)
            etag = "sin-archivo" if guardado is None else etag_de(guardado)
        caso = ProcesarArchivo(
            self.importaciones,
            self.almacen,
            self.solicitudes,
            self.huellas,
            lambda: AHORA,
            self.pausas.append,
        )
        return caso.ejecutar(USUARIO, id_, etag)

    def importacion(self, id_: str = ID) -> Importacion:
        importacion = self.importaciones.obtener(USUARIO, id_)
        assert importacion is not None
        return importacion


def test_procesar_pide_las_filas_validas_e_informa() -> None:
    escenario = Escenario()
    clave = escenario.pedir()

    assert escenario.procesar() is True

    importacion = escenario.importacion()
    assert importacion.estado is Estado.COMPLETADA
    informe = importacion.informe
    assert (informe.filas_totales, informe.nuevas, informe.ya_importadas) == (3, 2, 0)
    assert [(e.fila, "fecha" in e.motivo.lower()) for e in informe.errores] == [(3, False)]
    assert informe.motivo_rechazo is None
    pedidas = sorted(escenario.solicitudes.solicitudes.values(), key=lambda s: s.fecha)
    assert [(s.tipo, s.importe_centimos, s.nota) for s in pedidas] == [
        ("GASTO", 2340, "SUPERMERCADO"),
        ("INGRESO", 185000, "NOMINA"),
    ]
    assert pedidas[0].id == "IMP-" + id_por_hash("2026-11-28", "-2340", "SUPERMERCADO", "1")
    assert all(s.origen_id == ID for s in pedidas)
    # El CSV se borra al terminar (E6), y entre una solicitud y otra hay una pausa (E4).
    assert escenario.almacen.borrados == [clave]
    assert escenario.pausas == [PAUSA_ENTRE_SOLICITUDES]
    assert PAUSA_ENTRE_SOLICITUDES == 0.1


def test_reimportar_el_mismo_archivo_no_pide_nada_nuevo() -> None:
    escenario = Escenario()
    escenario.pedir(ID)
    escenario.procesar(ID)
    escenario.pedir(OTRO_ID)

    escenario.procesar(OTRO_ID)

    informe = escenario.importacion(OTRO_ID).informe
    assert (informe.nuevas, informe.ya_importadas) == (0, 2)
    assert len(escenario.solicitudes.solicitudes) == 2


def test_un_reintento_a_medias_de_la_misma_importacion_cuenta_las_filas_como_nuevas() -> None:
    """Si Lambda falla tras pedir algunas filas, el reintento no las da por "ya importadas"."""
    escenario = Escenario()
    escenario.pedir()
    escenario.procesar()
    # Simula el fallo: la importación se quedó en PROCESANDO y el CSV sigue ahí.
    actual = escenario.importacion()
    escenario.importaciones.importaciones[(USUARIO, ID)] = Importacion(
        actual.id, Estado.PROCESANDO, actual.creada_en
    )

    escenario.procesar()

    assert escenario.importacion().informe.nuevas == 2
    assert escenario.importacion().informe.ya_importadas == 0


def test_un_evento_repetido_de_una_importacion_terminada_no_hace_nada() -> None:
    escenario = Escenario()
    escenario.pedir()
    escenario.procesar()
    antes = escenario.importacion()

    assert escenario.procesar(datos=None) is False
    assert escenario.importacion() == antes


# --- Una sola versión del archivo por importación (revisión S-B1) -----------------------------

CSV_DISTINTO = CSV + b"02/12/2026;OTRA COSA;-1,00\n"


def test_otro_archivo_subido_mientras_se_procesa_no_entra() -> None:
    """La URL deja subir varias veces: la segunda subida no arranca otro proceso a la vez."""
    escenario = Escenario()
    clave = escenario.pedir()
    # Un proceso en curso con el primer archivo.
    assert escenario.importaciones.empezar_proceso(USUARIO, ID, etag_de(CSV), AHORA)

    assert escenario.procesar(datos=CSV_DISTINTO) is False
    assert escenario.solicitudes.solicitudes == {}
    assert escenario.importacion().estado is Estado.PROCESANDO
    # No se borra: el proceso en curso lo leerá con su etag, verá que cambió y lo rechazará.
    assert clave not in escenario.almacen.borrados


def test_si_el_archivo_ya_no_es_el_del_evento_se_rechaza() -> None:
    """El evento de la primera subida llega cuando ya hay otro archivo: no se mezclan."""
    escenario = Escenario()
    escenario.pedir()

    assert escenario.procesar(datos=CSV_DISTINTO, etag=etag_de(CSV)) is True

    importacion = escenario.importacion()
    assert importacion.estado is Estado.RECHAZADA
    assert "cambió" in (importacion.informe.motivo_rechazo or "")
    assert escenario.solicitudes.solicitudes == {}


def test_un_archivo_que_llega_con_la_importacion_terminada_se_borra() -> None:
    """Una subida tardía con la misma URL no se procesa ni se queda en el bucket."""
    escenario = Escenario()
    clave = escenario.pedir()
    escenario.procesar()
    antes = escenario.importacion()

    assert escenario.procesar(datos=CSV_DISTINTO) is False

    assert escenario.importacion() == antes
    assert clave not in escenario.almacen.archivos
    assert len(escenario.solicitudes.solicitudes) == 2


def test_un_archivo_sin_importacion_se_borra_sin_mas() -> None:
    escenario = Escenario()

    assert escenario.procesar() is False
    assert escenario.almacen.borrados == [clave_del_archivo(USUARIO, ID)]
    assert escenario.solicitudes.solicitudes == {}


@pytest.mark.parametrize(
    ("datos", "pista"),
    [
        (b"fecha;concepto;importe\n", "filas"),
        (b"PK\x03\x04\x00", "csv"),
        (b"x" * (1024 * 1024 + 1), "1 mb"),
    ],
)
def test_un_archivo_que_no_vale_se_rechaza_entero(datos: bytes, pista: str) -> None:
    escenario = Escenario()
    escenario.pedir()

    escenario.procesar(datos=datos)

    importacion = escenario.importacion()
    assert importacion.estado is Estado.RECHAZADA
    assert pista in (importacion.informe.motivo_rechazo or "").lower()
    assert escenario.solicitudes.solicitudes == {}
    assert escenario.almacen.borrados == [clave_del_archivo(USUARIO, ID)]


def test_sin_el_archivo_se_rechaza() -> None:
    escenario = Escenario()
    escenario.pedir()

    escenario.procesar(datos=None)

    assert escenario.importacion().estado is Estado.RECHAZADA


def test_una_fila_con_la_fecha_y_el_importe_de_un_movimiento_manual_es_posible_duplicada() -> None:
    escenario = Escenario()
    escenario.pedir()
    manual = Huella("6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f", date(2026, 11, 28), -2340, 1)
    escenario.huellas.registrar(USUARIO, manual, AHORA)
    # Mismo importe pero ingreso, u otro día: no se parecen.
    escenario.huellas.registrar(USUARIO, Huella("otro-1", date(2026, 11, 28), 2340, 1), AHORA)
    escenario.huellas.registrar(USUARIO, Huella("otro-2", date(2026, 11, 27), -2340, 1), AHORA)

    escenario.procesar()

    informe = escenario.importacion().informe
    assert informe.posibles_duplicadas == (
        PosibleDuplicada(2, date(2026, 11, 28), 2340, "SUPERMERCADO", manual.id_transaccion),
    )
    assert informe.nuevas == 2  # se avisa, no se bloquea


def test_las_ya_importadas_no_se_marcan_como_posibles_duplicadas() -> None:
    escenario = Escenario()
    escenario.pedir(ID)
    escenario.procesar(ID)
    escenario.huellas.registrar(USUARIO, Huella("manual", date(2026, 11, 28), -2340, 1), AHORA)
    escenario.pedir(OTRO_ID)

    escenario.procesar(OTRO_ID)

    assert escenario.importacion(OTRO_ID).informe.posibles_duplicadas == ()


# --- Proyectar huellas ----------------------------------------------------------------------


def huella(id_: str = "tx-1", dia: int = 28, importe: int = -1250, version: int = 1) -> Huella:
    return Huella(id_, date(2026, 11, dia), importe, version)


def test_registrar_y_eliminar_una_huella() -> None:
    huellas = HuellasEnMemoria()
    proyectar = ProyectarHuella(huellas, lambda: AHORA)

    proyectar.ejecutar(USUARIO, HuellaRegistrada(huella()))
    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == ["tx-1"]

    proyectar.ejecutar(USUARIO, HuellaEliminada(huella()))
    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == []


def test_una_modificacion_que_cambia_el_importe_mueve_la_huella() -> None:
    huellas = HuellasEnMemoria()
    proyectar = ProyectarHuella(huellas, lambda: AHORA)
    proyectar.ejecutar(USUARIO, HuellaRegistrada(huella()))

    proyectar.ejecutar(
        USUARIO, HuellaModificada(antes=huella(), despues=huella(importe=-999, version=2))
    )

    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == []
    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -999) == ["tx-1"]


def test_un_alta_atrasada_de_la_huella_vieja_no_la_resucita() -> None:
    """La lápida de la huella vieja lleva la versión nueva: un Registrada(v1) tardío no gana."""
    huellas = HuellasEnMemoria()
    proyectar = ProyectarHuella(huellas, lambda: AHORA)
    proyectar.ejecutar(
        USUARIO, HuellaModificada(antes=huella(), despues=huella(importe=-999, version=2))
    )

    proyectar.ejecutar(USUARIO, HuellaRegistrada(huella()))

    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == []


def test_una_modificacion_sin_cambio_de_importe_mantiene_la_huella() -> None:
    huellas = HuellasEnMemoria()
    proyectar = ProyectarHuella(huellas, lambda: AHORA)
    proyectar.ejecutar(USUARIO, HuellaRegistrada(huella()))

    proyectar.ejecutar(USUARIO, HuellaModificada(antes=huella(), despues=huella(version=2)))

    assert huellas.parecidas(USUARIO, date(2026, 11, 28), -1250) == ["tx-1"]


def test_la_lapida_caduca_a_los_30_dias() -> None:
    expiraciones: list[object] = []

    class Espia(HuellasEnMemoria):
        def marcar_eliminada(self, usuario_id, huella, ahora, expira_en):  # type: ignore[no-untyped-def]
            expiraciones.append(expira_en)
            super().marcar_eliminada(usuario_id, huella, ahora, expira_en)

    ProyectarHuella(Espia(), lambda: AHORA).ejecutar(USUARIO, HuellaEliminada(huella()))

    assert expiraciones == [AHORA + timedelta(days=30)]


# --- La clave del archivo -------------------------------------------------------------------


def test_la_clave_del_archivo_y_su_lectura() -> None:
    clave = clave_del_archivo(USUARIO, ID)

    assert clave == f"{USUARIO}/{ID}.csv"
    assert leer_clave(clave) == (USUARIO, ID)


@pytest.mark.parametrize(
    "clave",
    [
        f"{USUARIO}/no-uuid.csv",
        f"{USUARIO}/{ID}.txt",
        f"a/b/{ID}.csv",
        f"{ID}.csv",
        f"a#b/{ID}.csv",
    ],
)
def test_una_clave_con_otra_forma_se_ignora(clave: str) -> None:
    assert leer_clave(clave) is None
