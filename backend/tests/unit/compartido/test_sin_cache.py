"""`Cache-Control: no-store` en las respuestas de la API (mantenimiento 01; revisión de la
etapa 5, C3): ni el navegador ni una caché intermedia guardan datos de la persona."""

from compartido.sin_cache import sin_cache


def test_anade_la_cabecera_sin_tocar_el_resto() -> None:
    respuesta = {"statusCode": 200, "body": "{}", "headers": {"Content-Type": "application/json"}}

    resultado = sin_cache(respuesta)

    assert resultado["headers"] == {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
    }
    assert (resultado["statusCode"], resultado["body"]) == (200, "{}")


def test_sin_cabeceras_las_crea() -> None:
    assert sin_cache({"statusCode": 204})["headers"] == {"Cache-Control": "no-store"}


def test_sustituye_una_cache_que_viniera_puesta() -> None:
    respuesta = {"statusCode": 200, "headers": {"cache-control": "max-age=60"}}

    assert sin_cache(respuesta)["headers"] == {"Cache-Control": "no-store"}
