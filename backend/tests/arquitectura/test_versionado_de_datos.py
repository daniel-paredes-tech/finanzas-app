"""Fitness function del versionado de ítems (ADR 0035): FF-12.

CLAUDE.md 3.4, nivel 1: todo ítem lleva `schemaVersion` y cada `tipoEntidad` tiene su
`CadenaDeUpcasters`. Se comprueba, en `infraestructura/`:
- todo diccionario literal con la clave `"tipoEntidad"` lleva también `"schemaVersion"`;
- todo texto de una expresión `SET ... tipoEntidad = ...` (UpdateItem) menciona `schemaVersion`;
- cada `CadenaDeUpcasters("<tipo>", ...)` corresponde a un `tipoEntidad` de `docs/modelo-datos.md`.
"""

import ast
import re

from tests.arquitectura.analisis import (
    BACKEND,
    CONTEXTOS,
    DOCS,
    PLATAFORMA,
    archivos_python,
    problemas_de_excepciones,
    relativo,
)

# Escrituras sin `schemaVersion` aceptadas: contadores de uso con TTL (ADR 0035, punto 7; auditoría
# H-11). Nadie los lee como entidad (solo la condición de la escritura) y caducan solos.
# Se acota a la expresión concreta, no al archivo: otra `SET tipoEntidad` del mismo archivo falla.
EXCEPCIONES: dict[str, str] = {
    "contextos/tickets/infraestructura/repositorio_dynamodb.py": (
        "contador de fotos CupoDeFotos (contadores de uso con TTL, ADR 0035)"
    ),
}
EXPRESIONES_PERMITIDAS: dict[str, frozenset[str]] = {
    "contextos/tickets/infraestructura/repositorio_dynamodb.py": frozenset(
        {"ADD fotos :uno SET expiraEn = :caduca, tipoEntidad = :tipo"}
    ),
}

# `tipoEntidad` documentado en modelo-datos.md que no tiene `CadenaDeUpcasters` (motivo obligatorio,
# con ADR o "Pendiente"). Nadie los lee como entidad: solo importa que existan.
SIN_CADENA: dict[str, str] = {
    "CupoDeFotos": "contador de uso con TTL de 2 días; solo se lee la condición (ADR 0035)",
    "MarcaDeAviso": "marca con TTL; solo importa que exista, `attribute_not_exists` (ADR 0035)",
    "MarcaResumenIA": "marca con TTL; solo importa que exista, `attribute_not_exists` (ADR 0035)",
    "ConfiguracionSistema": "ítem SISTEMA de prueba de la etapa 1: nadie lo lee (ADR 0035)",
    "GuardaDeId": (
        "guarda permanente sin TTL; solo se comprueba que exista, `attribute_not_exists` en la "
        "misma TransactWriteItems que el TX#, y nunca se lee su contenido (ADR 0020)"
    ),
}


def _infraestructura() -> list[str]:
    carpetas = sorted(CONTEXTOS.glob("*/infraestructura")) + sorted(
        PLATAFORMA.glob("*/infraestructura")
    )
    return [relativo(a) for carpeta in carpetas for a in archivos_python(carpeta)]


def dicts_sin_schema_version(codigo: str) -> list[int]:
    """Líneas de los diccionarios literales con `tipoEntidad` y sin `schemaVersion`."""
    lineas = []
    for nodo in ast.walk(ast.parse(codigo)):
        if isinstance(nodo, ast.Dict):
            claves = {k.value for k in nodo.keys if isinstance(k, ast.Constant)}
            if "tipoEntidad" in claves and "schemaVersion" not in claves:
                lineas.append(nodo.lineno)
    return sorted(lineas)


def expresiones_sin_schema_version(
    codigo: str, permitidas: frozenset[str] = frozenset()
) -> list[int]:
    """Líneas de los textos `SET`/`ADD` que escriben `tipoEntidad = :x` sin `schemaVersion`,
    salvo los textos exactos de `permitidas`."""
    return sorted(
        nodo.lineno
        for nodo in ast.walk(ast.parse(codigo))
        if isinstance(nodo, ast.Constant)
        and isinstance(nodo.value, str)
        and nodo.value not in permitidas
        and re.search(r"\b(SET|ADD)\b", nodo.value)
        and re.search(r"tipoEntidad\s*=", nodo.value)
        and "schemaVersion" not in nodo.value
    )


def test_todo_item_escrito_con_tipo_entidad_lleva_schema_version() -> None:
    """FF-12 (CLAUDE.md 3.4, nivel 1): `tipoEntidad` y `schemaVersion` siempre juntos."""
    rutas = _infraestructura()
    assert len(rutas) > 40
    problemas = []
    for ruta in rutas:
        codigo = (BACKEND / ruta).read_text(encoding="utf-8")
        problemas += [
            f"{ruta}:{n}: diccionario con tipoEntidad sin schemaVersion"
            for n in dicts_sin_schema_version(codigo)
        ]
        problemas += [
            f"{ruta}:{n}: expresión que escribe tipoEntidad sin schemaVersion"
            for n in expresiones_sin_schema_version(
                codigo, EXPRESIONES_PERMITIDAS.get(ruta, frozenset())
            )
        ]

    assert not problemas, "\n".join(problemas)


def test_las_excepciones_de_schema_version_citan_su_fuente_y_existen() -> None:
    assert problemas_de_excepciones(EXCEPCIONES) == []


def test_el_comprobador_detecta_un_diccionario_sin_schema_version() -> None:
    assert dicts_sin_schema_version('x = {"tipoEntidad": "X", "fotos": 1}\n') == [1]
    assert dicts_sin_schema_version('x = {"tipoEntidad": "X", "schemaVersion": 1}\n') == []


def test_un_diccionario_sin_tipo_entidad_no_cuenta() -> None:
    assert dicts_sin_schema_version('x = {"PK": "a", "SK": "b"}\n') == []


def test_las_expresiones_permitidas_pertenecen_a_una_excepcion_y_siguen_en_el_codigo() -> None:
    assert set(EXPRESIONES_PERMITIDAS) <= set(EXCEPCIONES)
    for ruta, expresiones in EXPRESIONES_PERMITIDAS.items():
        codigo = (BACKEND / ruta).read_text(encoding="utf-8")
        assert expresiones_sin_schema_version(codigo) != []  # sin permiso, la expresión falla
        assert expresiones_sin_schema_version(codigo, expresiones) == []
        for expresion in expresiones:
            assert expresion in codigo


def test_la_excepcion_del_cupo_no_ampara_otra_escritura_del_mismo_archivo() -> None:
    cupo = "ADD fotos :uno SET expiraEn = :caduca, tipoEntidad = :tipo"
    otra = "SET estado = :e, tipoEntidad = :tipo"
    codigo = f'a = "{cupo}"\nb = "{otra}"\n'

    assert expresiones_sin_schema_version(codigo, frozenset({cupo})) == [2]
    assert expresiones_sin_schema_version(codigo) == [1, 2]


def test_el_comprobador_detecta_una_expresion_de_escritura_sin_schema_version() -> None:
    sin = 'e = "ADD fotos :uno SET expiraEn = :c, tipoEntidad = :t"\n'
    con = 'e = "SET tipoEntidad = :t, schemaVersion = :s"\n'
    condicion = 'c = "attribute_not_exists(PK) OR tipoEntidad = :tipo"\n'

    assert expresiones_sin_schema_version(sin) == [1]
    assert expresiones_sin_schema_version(con) == []
    assert expresiones_sin_schema_version(condicion) == []  # una condición no escribe


# --- Una cadena de upcasters por tipoEntidad documentado ------------------------------------


def tipos_documentados(markdown: str) -> set[str]:
    return set(re.findall(r"`tipoEntidad = ([A-Za-z]+)`", markdown))


def tipos_de_las_cadenas(codigo: str) -> list[str]:
    """El primer argumento de cada `CadenaDeUpcasters(...)`, resolviendo constantes del módulo.
    Si no se puede resolver, devuelve `?<expresión>` para que el test falle con claridad."""
    arbol = ast.parse(codigo)
    constantes = {
        t.id: nodo.value.value
        for nodo in arbol.body
        if isinstance(nodo, ast.Assign)
        and isinstance(nodo.value, ast.Constant)
        and isinstance(nodo.value.value, str)
        for t in nodo.targets
        if isinstance(t, ast.Name)
    }
    tipos = []
    for nodo in ast.walk(arbol):
        if (
            isinstance(nodo, ast.Call)
            and isinstance(nodo.func, ast.Name)
            and nodo.func.id == "CadenaDeUpcasters"
            and nodo.args
        ):
            primero = nodo.args[0]
            if isinstance(primero, ast.Constant) and isinstance(primero.value, str):
                tipos.append(primero.value)
            elif isinstance(primero, ast.Name) and primero.id in constantes:
                tipos.append(constantes[primero.id])
            else:
                tipos.append(f"?{ast.unparse(primero)}")
    return tipos


def test_cada_cadena_de_upcasters_corresponde_a_un_tipo_de_modelo_datos() -> None:
    documentados = tipos_documentados((DOCS / "modelo-datos.md").read_text(encoding="utf-8"))
    assert len(documentados) >= 10, "no se han leído los `tipoEntidad = X` de docs/modelo-datos.md"
    problemas = []
    cadenas = 0
    for ruta in [*_infraestructura(), "migraciones/motor/registro_dynamodb.py"]:
        for tipo in tipos_de_las_cadenas((BACKEND / ruta).read_text(encoding="utf-8")):
            cadenas += 1
            if tipo not in documentados:
                problemas.append(f"{ruta}: la cadena de {tipo!r} no está en docs/modelo-datos.md")

    assert cadenas >= 14
    assert not problemas, "\n".join(problemas)


def tipos_documentados_sin_cadena(
    documentados: set[str], con_cadena: set[str], sin_cadena: dict[str, str]
) -> list[str]:
    """Tipos de modelo-datos.md sin cadena y sin excepción motivada, y excepciones que sobran."""
    problemas = [
        f"{tipo}: documentado en docs/modelo-datos.md sin CadenaDeUpcasters ni excepción"
        for tipo in sorted(documentados - con_cadena - set(sin_cadena))
    ]
    problemas += [
        f"{tipo}: excepción de SIN_CADENA que ya no hace falta o ya no está documentada"
        for tipo in sorted(set(sin_cadena) - (documentados - con_cadena))
    ]
    problemas += [
        f"{tipo}: el motivo no cita un ADR ni 'Pendiente': {motivo!r}"
        for tipo, motivo in sorted(sin_cadena.items())
        if "ADR 0" not in motivo and "Pendiente" not in motivo
    ]
    return problemas


def test_cada_tipo_de_modelo_datos_tiene_su_cadena_de_upcasters() -> None:
    """La dirección inversa: lo documentado tiene cadena, salvo `SIN_CADENA` motivado."""
    documentados = tipos_documentados((DOCS / "modelo-datos.md").read_text(encoding="utf-8"))
    assert len(documentados) >= 10
    con_cadena: set[str] = set()
    for ruta in [*_infraestructura(), "migraciones/motor/registro_dynamodb.py"]:
        con_cadena |= set(tipos_de_las_cadenas((BACKEND / ruta).read_text(encoding="utf-8")))

    problemas = tipos_documentados_sin_cadena(documentados, con_cadena, SIN_CADENA)
    assert not problemas, "\n".join(problemas)


def test_el_comprobador_inverso_detecta_un_tipo_sin_cadena_ni_excepcion() -> None:
    assert tipos_documentados_sin_cadena({"A", "B"}, {"A"}, {}) == [
        "B: documentado en docs/modelo-datos.md sin CadenaDeUpcasters ni excepción"
    ]


def test_el_comprobador_inverso_admite_una_excepcion_motivada() -> None:
    assert tipos_documentados_sin_cadena({"A", "B"}, {"A"}, {"B": "contador (ADR 0035)"}) == []


def test_el_comprobador_inverso_rechaza_motivo_vacio_y_excepcion_sobrante() -> None:
    sin_motivo = tipos_documentados_sin_cadena({"B"}, set(), {"B": "porque sí"})
    sobrante = tipos_documentados_sin_cadena({"A"}, {"A"}, {"A": "x (ADR 0035)"})

    assert len(sin_motivo) == 1 and "no cita un ADR" in sin_motivo[0]
    assert len(sobrante) == 1 and "ya no hace falta" in sobrante[0]


def test_el_comprobador_de_cadenas_detecta_un_tipo_inventado() -> None:
    codigo = 'CADENA = CadenaDeUpcasters("Inventada", version_actual=1, pasos={})\n'

    assert tipos_de_las_cadenas(codigo) == ["Inventada"]
    assert "Inventada" not in tipos_documentados("| `tipoEntidad = Ticket`. x |")


def test_el_comprobador_de_cadenas_resuelve_la_constante_del_modulo() -> None:
    codigo = (
        'TIPO_ENTIDAD = "Ticket"\n'
        "CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})\n"
        "OTRA = CadenaDeUpcasters(desconocida(), version_actual=1, pasos={})\n"
    )

    assert tipos_de_las_cadenas(codigo) == ["Ticket", "?desconocida()"]


def test_el_lector_del_modelo_de_datos_extrae_los_tipos() -> None:
    texto = "| a | `tipoEntidad = Ticket`. x |\n| b | `tipoEntidad = CupoDeFotos`. y |\n"

    assert tipos_documentados(texto) == {"Ticket", "CupoDeFotos"}
