"""Cómo se registra un error en los logs sin datos personales (auditoría H-09)."""


def resumen_del_error(error: Exception) -> dict[str, str]:
    """El tipo y, si es de AWS, el código del error: nunca su mensaje, que puede llevar la clave
    de una foto (`<sub>/<id>.jpg`), una URL o datos financieros (revisión de seguridad de la
    etapa 8, R1). Tolera respuestas mal formadas: registrar un error nunca debe provocar otro."""
    resumen = {"tipo": type(error).__name__}
    respuesta = getattr(error, "response", None)
    if isinstance(respuesta, dict):
        detalle = respuesta.get("Error")
        if isinstance(detalle, dict):
            codigo = detalle.get("Code")
            if isinstance(codigo, str):
                resumen["codigo"] = codigo
    return resumen
