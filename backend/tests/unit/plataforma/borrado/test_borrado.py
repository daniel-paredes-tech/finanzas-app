"""Borrado de los datos de una persona (ADR 0027, decisión D6 de la etapa 9).

- `HacerInventario` (`--simular`, por defecto): cuenta lo que se borraría, sin tocar nada.
- `BorrarUsuario` (`--confirmar`): desactiva la cuenta, da de baja su email, borra sus archivos,
  borra sus ítems **por rondas** hasta que no quede nada (borrar transacciones dispara a los
  proyectores, que escriben ítems nuevos) y, al final, borra la cuenta.
"""

import pytest

from plataforma.borrado.aplicacion.borrar_usuario import (
    MAX_RONDAS,
    MAX_VERIFICACIONES,
    RONDAS_VACIAS_SEGUIDAS,
    SEGUNDOS_ENTRE_RONDAS,
    SEGUNDOS_VERIFICACION_FINAL,
    BorradoIncompleto,
    BorrarUsuario,
)
from plataforma.borrado.aplicacion.hacer_inventario import HacerInventario
from plataforma.borrado.aplicacion.suscripciones import SuscripcionesEncontradas
from plataforma.borrado.aplicacion.usuario import UsuarioNoValido, validar_usuario
from tests.unit.plataforma.borrado.dobles import (
    OTRO_USUARIO,
    USUARIO,
    ArchivosEnMemoria,
    ColasEnMemoria,
    CuentaEnMemoria,
    DatosEnMemoria,
    EsperaFalsa,
    Registro,
    SuscripcionesEnMemoria,
)

ITEMS = {"PROFILE", "TX#2026-11-03#a", "TX#2026-11-04#b", "SUMMARY#2026-11", "RESUMENIA#2026-11"}


class Escenario:
    def __init__(self, colas: dict[str, int] | None = None) -> None:
        self.registro = Registro()
        self.datos = DatosEnMemoria(
            self.registro, {USUARIO: set(ITEMS), OTRO_USUARIO: {"PROFILE", "TX#2026-11-05#c"}}
        )
        self.tickets = ArchivosEnMemoria(
            self.registro,
            "tickets",
            {f"{USUARIO}/t1.jpg", f"{USUARIO}/t2.jpg", f"{OTRO_USUARIO}/t3.jpg"},
        )
        self.importaciones = ArchivosEnMemoria(
            self.registro, "importaciones", {f"{USUARIO}/i1.csv"}
        )
        self.suscripciones = SuscripcionesEnMemoria(
            self.registro, {USUARIO: ["arn:sub-1"], OTRO_USUARIO: ["arn:sub-2"]}
        )
        self.cuenta = CuentaEnMemoria(self.registro, {USUARIO, OTRO_USUARIO})
        self.colas = ColasEnMemoria(colas)
        self.espera = EsperaFalsa()

    def inventario(self) -> HacerInventario:
        return HacerInventario(
            self.datos,
            [self.tickets, self.importaciones],
            self.suscripciones,
            self.cuenta,
            self.colas,
        )

    def borrar(self) -> BorrarUsuario:
        return BorrarUsuario(
            self.datos,
            [self.tickets, self.importaciones],
            self.suscripciones,
            self.cuenta,
            self.colas,
            self.espera,
        )


# --- El sub -----------------------------------------------------------------------------


def test_un_sub_valido() -> None:
    assert validar_usuario(USUARIO) == USUARIO


@pytest.mark.parametrize(
    "texto",
    [
        "",
        None,
        "*",
        "0d9e8f7a",  # un prefijo: con él, `<sub>/` no sería exacto
        USUARIO.upper(),
        f"{USUARIO}/",
        f"USER#{USUARIO}",
        f" {USUARIO}",
    ],
)
def test_un_sub_no_valido(texto: object) -> None:
    with pytest.raises(UsuarioNoValido):
        validar_usuario(texto)


# --- Simular ----------------------------------------------------------------------------


def test_el_inventario_cuenta_sin_borrar_nada() -> None:
    escenario = Escenario(colas={"finanzas-tickets-fallidos": 2})

    inventario = escenario.inventario().ejecutar(USUARIO)

    assert inventario.usuario == USUARIO
    assert inventario.cuenta is True
    assert inventario.items_por_tipo == {
        "PROFILE": 1,
        "RESUMENIA": 1,
        "SUMMARY": 1,
        "TX": 2,
    }
    assert inventario.total_items == 5
    assert inventario.archivos == {"tickets": 2, "importaciones": 1}
    assert inventario.suscripciones == SuscripcionesEncontradas(("arn:sub-1",), 0, 0, 0)
    assert inventario.colas_con_mensajes == {"finanzas-tickets-fallidos": 2}
    assert inventario.vacio is False
    assert escenario.registro.llamadas == []  # nada borrado


def test_el_inventario_de_alguien_que_ya_no_esta() -> None:
    escenario = Escenario()
    nadie = "ffffffff-ffff-4fff-8fff-ffffffffffff"

    inventario = escenario.inventario().ejecutar(nadie)

    assert inventario.vacio is True
    assert inventario.cuenta is False
    assert inventario.total_items == 0


def test_el_inventario_valida_el_sub() -> None:
    with pytest.raises(UsuarioNoValido):
        Escenario().inventario().ejecutar("")


# --- Confirmar --------------------------------------------------------------------------


def test_borra_todo_lo_de_la_persona_y_nada_de_las_demas() -> None:
    escenario = Escenario()

    informe = escenario.borrar().ejecutar(USUARIO)

    assert escenario.datos.items[USUARIO] == set()
    assert escenario.datos.items[OTRO_USUARIO] == {"PROFILE", "TX#2026-11-05#c"}
    assert escenario.tickets.objetos == {f"{OTRO_USUARIO}/t3.jpg"}
    assert escenario.importaciones.objetos == set()
    assert escenario.suscripciones.propias == {USUARIO: [], OTRO_USUARIO: ["arn:sub-2"]}
    assert escenario.cuenta.usuarios == {OTRO_USUARIO}
    assert informe.items_borrados == 5
    assert informe.archivos_borrados == {"tickets": 2, "importaciones": 1}
    assert informe.suscripciones_dadas_de_baja == 1
    assert informe.cuenta_borrada is True
    assert escenario.inventario().ejecutar(USUARIO).vacio is True


def test_el_orden_desactivar_primero_y_borrar_la_cuenta_al_final() -> None:
    """Desactivar antes que nada impide entrar (y escribir) mientras se borra; borrar la cuenta
    al final permite repetir el borrado si algo falla a mitad."""
    escenario = Escenario()

    escenario.borrar().ejecutar(USUARIO)

    assert escenario.registro.llamadas == [
        "desactivar",
        "baja:arn:sub-1",
        "archivos:tickets:2",
        "archivos:importaciones:1",
        "datos:5",
        "borrar-cuenta",
    ]


def test_borra_por_rondas_lo_que_escriben_los_proyectores() -> None:
    escenario = Escenario()
    # Tras la 1.ª ronda aparecen las lápidas y el resumen recalculado; tras la 2.ª, la copia
    # de resumen-ia del resumen recalculado.
    escenario.datos.tras_borrar = [
        {"INFTX#2026-11#a", "INFTX#2026-11#b", "SUMMARY#2026-11"},
        {"RESUMENIACOPIA#2026-11"},
    ]

    informe = escenario.borrar().ejecutar(USUARIO)

    assert escenario.datos.items[USUARIO] == set()
    assert informe.rondas == 3
    assert informe.items_borrados == 5 + 3 + 1
    assert [c for c in escenario.registro.llamadas if c.startswith("datos")] == [
        "datos:5",
        "datos:3",
        "datos:1",
    ]


def test_no_da_por_terminado_hasta_ver_la_tabla_vacia_dos_veces_y_verificarla() -> None:
    escenario = Escenario()

    informe = escenario.borrar().ejecutar(USUARIO)

    assert RONDAS_VACIAS_SEGUIDAS == 2
    # 1 listado con ítems + 2 vacíos; una espera tras borrar y otra entre los dos vacíos. Luego
    # la verificación final: 5 minutos (los reintentos asíncronos de Lambda) y otro listado.
    assert SEGUNDOS_VERIFICACION_FINAL == 300
    assert escenario.datos.listados == 4
    assert escenario.espera.esperas == [SEGUNDOS_ENTRE_RONDAS] * 2 + [SEGUNDOS_VERIFICACION_FINAL]
    assert informe.verificaciones == 1


def test_lo_que_aparece_durante_la_verificacion_final_se_borra() -> None:
    """Un reintento (Lambda, EventBridge, la cola de solicitudes) o una subida con el token que
    aún vale escriben después de las rondas: la verificación final lo ve y vuelve a borrar."""
    escenario = Escenario()

    def tardio(segundos: float) -> None:
        if (
            segundos == SEGUNDOS_VERIFICACION_FINAL
            and escenario.espera.esperas.count(segundos) == 1
        ):
            escenario.datos.items[USUARIO] |= {"TX#2026-12-13#tarde", "TXID#tarde"}
            escenario.tickets.objetos.add(f"{USUARIO}/tarde.jpg")

    escenario.espera.al_esperar = tardio

    informe = escenario.borrar().ejecutar(USUARIO)

    assert escenario.datos.items[USUARIO] == set()
    assert escenario.tickets.objetos == {f"{OTRO_USUARIO}/t3.jpg"}
    assert informe.verificaciones == 2
    assert informe.items_borrados == 5 + 2
    assert informe.archivos_borrados == {"tickets": 3, "importaciones": 1}
    assert escenario.registro.llamadas[-1] == "borrar-cuenta"


def test_si_siguen_apareciendo_tras_las_verificaciones_falla_sin_borrar_la_cuenta() -> None:
    escenario = Escenario()

    def siempre(segundos: float) -> None:
        if segundos == SEGUNDOS_VERIFICACION_FINAL:
            n = len(escenario.espera.esperas)
            escenario.datos.items[USUARIO].add(f"TX#2026-12-13#{n}")

    escenario.espera.al_esperar = siempre

    with pytest.raises(BorradoIncompleto):
        escenario.borrar().ejecutar(USUARIO)

    assert escenario.espera.esperas.count(SEGUNDOS_VERIFICACION_FINAL) == MAX_VERIFICACIONES
    assert USUARIO in escenario.cuenta.usuarios
    assert "borrar-cuenta" not in escenario.registro.llamadas


def test_si_no_se_vacia_falla_y_no_borra_la_cuenta() -> None:
    escenario = Escenario()
    escenario.datos.tras_borrar = [{f"TX#2026-11-0{n}#x"} for n in range(MAX_RONDAS + 1)]

    with pytest.raises(BorradoIncompleto) as error:
        escenario.borrar().ejecutar(USUARIO)

    assert error.value.quedan == 1
    assert USUARIO in escenario.cuenta.usuarios  # desactivada, pero se puede repetir
    assert USUARIO in escenario.cuenta.desactivados
    assert "borrar-cuenta" not in escenario.registro.llamadas


def test_sin_cuenta_borra_igualmente_los_datos() -> None:
    """Repetir un borrado que falló después de borrar la cuenta, o datos huérfanos."""
    escenario = Escenario()
    escenario.cuenta.usuarios.discard(USUARIO)

    informe = escenario.borrar().ejecutar(USUARIO)

    assert informe.cuenta_borrada is False
    assert escenario.datos.items[USUARIO] == set()
    assert "desactivar" not in escenario.registro.llamadas


def test_avisa_de_lo_que_no_puede_borrar() -> None:
    escenario = Escenario(colas={"finanzas-proyector-resumen-fallidos": 3})
    escenario.suscripciones = SuscripcionesEnMemoria(
        escenario.registro, {USUARIO: []}, compartidas=1, sin_filtro=1, pendientes=2
    )

    informe = escenario.borrar().ejecutar(USUARIO)

    assert informe.colas_con_mensajes == {"finanzas-proyector-resumen-fallidos": 3}
    assert informe.suscripciones_sin_borrar == SuscripcionesEncontradas((), 1, 1, 2)


def test_el_borrado_valida_el_sub_antes_de_tocar_nada() -> None:
    escenario = Escenario()

    with pytest.raises(UsuarioNoValido):
        escenario.borrar().ejecutar("")

    assert escenario.registro.llamadas == []
