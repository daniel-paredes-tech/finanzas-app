"""El lector seguro del ZIP de una importación (plan 8, "ZIP bomb"; ADR 0036).

Interfaz que fijan estos tests:
- `dominio.lector_zip.leer_datos(contenido: bytes)` -> el JSON de `datos.json` ya leído (un
  `dict`), o lanza `dominio.errores.ArchivoNoValido` (con `motivo` fijo). Todo en memoria: nunca
  escribe a disco. Solo lee `datos.json`; `transacciones.csv` y `LEEME.txt` se ignoran.
- Límites: como mucho 10 entradas, `datos.json` descomprimido de como mucho 10 MB (se cuentan los
  bytes reales al leer, no los declarados), relación de compresión de como mucho 100 a 1.
- Rechaza: bytes que no son ZIP, sin `datos.json`, nombres con `/`, `\\` o `..`, entradas cifradas,
  métodos distintos de STORED y DEFLATED, y un JSON tan anidado que desborda la pila.
"""

import io
import json
import struct
import zipfile
from typing import Any

import pytest

from tests.unit.portabilidad.bateria import archivo, archivo_completo
from tests.unit.portabilidad.fabricas import dominio

DIEZ_MB = 10 * 1024 * 1024


def zip_de(
    entradas: dict[str, bytes | str],
    metodo: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", compression=metodo) as zf:
        for nombre, contenido in entradas.items():
            zf.writestr(nombre, contenido)
    return memoria.getvalue()


def datos_json(datos: Any = None) -> bytes:
    return json.dumps(archivo() if datos is None else datos).encode("utf-8")


def leer(contenido: bytes) -> Any:
    return dominio("lector_zip").leer_datos(contenido)


def rechaza(contenido: bytes) -> None:
    with pytest.raises(dominio("errores").ArchivoNoValido) as error:
        leer(contenido)
    assert error.value.motivo


def parchear_cabecera_central(
    contenido: bytes, desplazamiento: int, formato: str, valor: int
) -> bytes:
    """Cambia un campo de la primera entrada del directorio central (el que lee `zipfile`)."""
    inicio = contenido.index(b"PK\x01\x02") + desplazamiento
    tamano = struct.calcsize(formato)
    nuevo = struct.pack(formato, valor)
    return contenido[:inicio] + nuevo + contenido[inicio + tamano :]


# --- Lo que se acepta ----------------------------------------------------------------------


def test_lee_datos_json_de_un_zip_valido() -> None:
    assert leer(zip_de({"datos.json": datos_json(archivo_completo())})) == archivo_completo()


def test_acepta_el_zip_completo_de_una_exportacion_y_ignora_el_csv_y_el_leeme() -> None:
    contenido = zip_de(
        {
            "LEEME.txt": "texto cualquiera",
            "datos.json": datos_json(),
            "transacciones.csv": b"\xef\xbb\xbf\x00\x01 esto no es un csv",
        }
    )

    assert leer(contenido) == archivo()


def test_acepta_datos_json_sin_comprimir() -> None:
    assert leer(zip_de({"datos.json": datos_json()}, zipfile.ZIP_STORED)) == archivo()


def test_acepta_diez_entradas() -> None:
    entradas: dict[str, bytes | str] = {f"e{n}.txt": "x" for n in range(9)}
    entradas["datos.json"] = datos_json()

    assert leer(zip_de(entradas)) == archivo()


# --- Lo que se rechaza ---------------------------------------------------------------------


def test_bytes_que_no_son_un_zip() -> None:
    rechaza(b"esto no es un zip")
    rechaza(b"")


def test_datos_json_con_la_compresion_danada_es_rechazado_y_no_una_excepcion() -> None:
    """El directorio del ZIP está bien, pero los bytes comprimidos no: `zlib.error`."""
    contenido = bytearray(zip_de({"datos.json": datos_json(archivo_completo())}))
    inicio = 30 + len("datos.json")  # tras la cabecera local (30 bytes) y el nombre
    contenido[inicio] = 0xFF  # tipo de bloque DEFLATE reservado: no es válido
    rechaza(bytes(contenido))


def test_zip_sin_datos_json() -> None:
    rechaza(zip_de({"otro.json": datos_json()}))


def test_once_entradas() -> None:
    entradas: dict[str, bytes | str] = {f"e{n}.txt": "x" for n in range(10)}
    entradas["datos.json"] = datos_json()

    rechaza(zip_de(entradas))


@pytest.mark.parametrize("nombre", ["../evil.txt", "a\\b.txt", "/abs.txt"])
def test_nombres_con_ruta_o_con_dos_puntos_se_rechazan_aunque_haya_datos_json(nombre: str) -> None:
    rechaza(zip_de({"datos.json": datos_json(), nombre: "x"}))


# --- El ZIP rehecho por el Mac (mantenimiento 05) ----------------------------------------------
# Safari descomprime la descarga y el Finder, al volver a comprimir la carpeta, mete todo en
# `<carpeta>/` y añade metadatos AppleDouble en `__MACOSX/`. Se acepta, sin abrir otras rutas.


def zip_rehecho_por_el_mac(carpeta: str = "mis-datos-finanzas") -> bytes:
    entradas: dict[str, bytes | str] = {
        f"{carpeta}/": b"",
        f"__MACOSX/._{carpeta}": b"apple",
        f"{carpeta}/transacciones.csv": "fecha;tipo",
        f"__MACOSX/{carpeta}/._transacciones.csv": b"apple",
        f"{carpeta}/LEEME.txt": "leeme",
        f"__MACOSX/{carpeta}/._LEEME.txt": b"apple",
        f"{carpeta}/datos.json": datos_json(),
        f"__MACOSX/{carpeta}/._datos.json": b"apple",
    }
    return zip_de(entradas)


def test_acepta_el_zip_rehecho_por_el_mac() -> None:
    assert leer(zip_rehecho_por_el_mac()) == archivo()


def test_acepta_datos_json_dentro_de_una_unica_carpeta() -> None:
    assert leer(zip_de({"carpeta/datos.json": datos_json()})) == archivo()


@pytest.mark.parametrize(
    "entradas",
    [
        {"a/datos.json": "{}", "b/LEEME.txt": "x"},  # dos carpetas
        {"a/b/datos.json": "{}"},  # carpeta anidada
        {"a/datos.json": "{}", "LEEME.txt": "x"},  # raíz y carpeta mezcladas
        {"a/datos.json": "{}", "a/../x.txt": "x"},
        {"a/datos.json": "{}", "__MACOSX/../x.txt": "x"},
        {"a/datos.json": "{}", "__MACOSX\\x": "x"},
    ],
    ids=[
        "dos carpetas",
        "anidada",
        "mezcla",
        "dos puntos",
        "dos puntos en __MACOSX",
        "barra invertida",
    ],
)
def test_otras_rutas_se_siguen_rechazando(entradas: dict[str, bytes | str]) -> None:
    rechaza(zip_de(entradas))


def test_un_zip_solo_con_metadatos_del_mac_no_tiene_datos() -> None:
    rechaza(zip_de({"__MACOSX/": b"", "__MACOSX/._datos.json": b"apple"}))


def test_macosx_en_minusculas_no_se_aparta_y_cuenta_como_otra_carpeta() -> None:
    rechaza(zip_de({"a/datos.json": datos_json(), "__macosx/._datos.json": b"apple"}))


def test_un_datos_json_dentro_de_macosx_no_cuenta() -> None:
    rechaza(zip_de({"__MACOSX/datos.json": datos_json()}))


def test_dos_datos_json_en_raiz_y_carpeta_se_rechazan() -> None:
    rechaza(zip_de({"datos.json": datos_json(), "a/datos.json": datos_json()}))


def test_entrada_cifrada() -> None:
    cifrado = parchear_cabecera_central(
        zip_de({"datos.json": datos_json()}), desplazamiento=8, formato="<H", valor=0x0001
    )

    rechaza(cifrado)


@pytest.mark.parametrize("metodo", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_metodos_de_compresion_distintos_de_stored_y_deflated(metodo: int) -> None:
    rechaza(zip_de({"datos.json": datos_json()}, metodo))


def test_tamano_declarado_de_diez_megas_mas_uno() -> None:
    """Incompresible (relación 1:1), así que solo puede rechazarlo el límite de tamaño."""
    grande = b"x" * (DIEZ_MB + 1)

    rechaza(zip_de({"datos.json": grande}, zipfile.ZIP_STORED))


def test_diez_megas_justos_se_aceptan() -> None:
    """El límite es "más de 10 MB": un JSON válido de exactamente 10 MB (relleno de espacios,
    sin comprimir) se lee."""
    base = datos_json()
    justo = base + b" " * (DIEZ_MB - len(base))
    assert len(justo) == DIEZ_MB

    assert leer(zip_de({"datos.json": justo}, zipfile.ZIP_STORED)) == archivo()


def test_tamano_declarado_pequeno_pero_contenido_real_de_mas_de_diez_megas() -> None:
    """El ZIP miente en el directorio central (declara 100 bytes). Se cuentan los bytes reales."""
    real = zip_de({"datos.json": b" " * (DIEZ_MB + 1)}, zipfile.ZIP_STORED)
    mentiroso = parchear_cabecera_central(real, desplazamiento=24, formato="<I", valor=100)

    rechaza(mentiroso)


def test_relacion_de_compresion_mayor_de_100_a_1() -> None:
    """5 MB de ceros comprimen a unos pocos KB: no llega a 10 MB, pero es una bomba."""
    bomba = zip_de({"datos.json": b"0" * (5 * 1024 * 1024)})

    assert len(bomba) < 100_000
    rechaza(bomba)


def test_json_con_diez_mil_niveles_de_anidamiento_es_rechazada_y_no_una_excepcion() -> None:
    anidado = b"[" * 10_000 + b"]" * 10_000

    rechaza(zip_de({"datos.json": anidado}))


def test_json_que_no_es_un_objeto_o_esta_roto() -> None:
    rechaza(zip_de({"datos.json": b"{no es json"}))
    rechaza(zip_de({"datos.json": b"[1, 2]"}))
    rechaza(zip_de({"datos.json": b"\xff\xfe\x00"}))
