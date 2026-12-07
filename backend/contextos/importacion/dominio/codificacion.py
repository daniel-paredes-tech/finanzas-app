"""De bytes a texto (ADR 0020, E1).

Primero UTF-8 (con o sin BOM). Si no es UTF-8 válido, Windows-1252: es la codificación con la que
Excel en España guarda "CSV (delimitado por comas)". Sin esto, las tildes y eñes del concepto
saldrían rotas. Unos bytes que no son texto en ninguna de las dos (o con bytes nulos, como un
.xlsx renombrado) rechazan el archivo.
"""

from contextos.importacion.dominio.errores import ArchivoRechazado

_NO_ES_TEXTO = "El archivo no es un CSV de texto (codificación no reconocida). Guárdalo como CSV."


def decodificar(datos: bytes) -> str:
    if b"\x00" in datos:
        raise ArchivoRechazado(_NO_ES_TEXTO)
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        return datos.decode("cp1252")
    except UnicodeDecodeError:
        raise ArchivoRechazado(_NO_ES_TEXTO) from None
