"""Cómo se registra un error en los logs de tickets sin datos personales."""


def resumen_del_error(error: Exception) -> dict[str, str]:
    """El tipo y, si es de AWS, el código del error: nunca su mensaje, que puede llevar la clave
    de la foto (`<sub>/<id>.jpg`) o una URL (revisión de seguridad de la etapa 8, R1)."""
    resumen = {"tipo": type(error).__name__}
    respuesta = getattr(error, "response", None)
    if isinstance(respuesta, dict):
        codigo = respuesta.get("Error", {}).get("Code")
        if isinstance(codigo, str):
            resumen["codigo"] = codigo
    return resumen
