"""Tests de los cuerpos de error RFC 9457 (application/problem+json)."""

from compartido.problemas import CONTENT_TYPE, Problema, TipoDeProblema


def test_content_type() -> None:
    assert CONTENT_TYPE == "application/problem+json"


def test_cada_tipo_tiene_su_urn_su_estado_y_su_titulo() -> None:
    assert TipoDeProblema.VALIDACION.urn == "urn:finanzas:problema:validacion"
    assert TipoDeProblema.VALIDACION.status == 400
    assert TipoDeProblema.NO_AUTENTICADO.status == 401
    assert TipoDeProblema.NO_ENCONTRADA.status == 404
    assert TipoDeProblema.CONFLICTO.status == 409
    assert TipoDeProblema.PETICION_EN_CURSO.status == 409
    assert TipoDeProblema.VERSION_DISTINTA.status == 412
    assert TipoDeProblema.CLAVE_DE_IDEMPOTENCIA_REUTILIZADA.status == 422
    assert TipoDeProblema.FALTA_IF_MATCH.status == 428
    assert TipoDeProblema.CUPO_AGOTADO.urn == "urn:finanzas:problema:cupo-agotado"
    assert TipoDeProblema.CUPO_AGOTADO.status == 429
    assert TipoDeProblema.ERROR_INTERNO.status == 500
    assert all(tipo.titulo for tipo in TipoDeProblema)


def test_cuerpo_minimo() -> None:
    problema = Problema(TipoDeProblema.NO_ENCONTRADA)

    assert problema.cuerpo() == {
        "type": "urn:finanzas:problema:no-encontrada",
        "title": TipoDeProblema.NO_ENCONTRADA.titulo,
        "status": 404,
    }


def test_cuerpo_con_detalle_y_errores() -> None:
    problema = Problema(
        TipoDeProblema.VALIDACION,
        detalle="Revisa los campos.",
        errores=(("importeCentimos", "Debe ser mayor que 0."),),
    )

    assert problema.cuerpo() == {
        "type": "urn:finanzas:problema:validacion",
        "title": TipoDeProblema.VALIDACION.titulo,
        "status": 400,
        "detail": "Revisa los campos.",
        "errores": [{"campo": "importeCentimos", "mensaje": "Debe ser mayor que 0."}],
    }
