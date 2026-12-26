# 0042: Las trazas de X-Ray no guardan las claves de S3

- **Estado:** aceptada (mantenimiento 08)
- **Fecha:** 2026-12-26
- **Decidida por:** el usuario
- **Relacionada con:** ADR 0019 (`plataforma/cupo`, el mismo patrón) y 0035 (fitness functions)

## Contexto
Las claves de los buckets de datos empiezan por el `sub` de la persona. Los logs no lo registran, pero el SDK de X-Ray apunta en cada llamada a S3 su clave o su prefijo, y X-Ray guarda las trazas 30 días, frente a los 7 de los logs. Comprobado el 26/12/2026 en local con el SDK real y un S3 simulado. El `sub` no es un nombre ni un email, pero enlaza la actividad de una persona.

## Decisión
- **Una pieza común, `plataforma/trazas`,** crea el `Tracer` y quita S3 de la lista de parámetros que registra el SDK. Se conservan servicio, operación, duración y error.
- **La usan todas las Lambdas con trazas**, no solo las que tocan S3: la regla que lo vigila es más simple (FF-31: nadie más crea un `Tracer`) y una Lambda que empiece a usar S3 ya está cubierta.
- **Los contextos pueden importarla solo desde `entrada/`,** como el cupo. No va en `compartido/`, que no depende de AWS. `empaquetar-lambda.sh` la incluye en todos los zips.

## Alternativas descartadas
- **Desactivar X-Ray o no trazar botocore:** se perdería ver qué llamada es lenta o falla.
- **Cambiar las claves para que no lleven el `sub`:** obliga a rehacer permisos, borrado y notificaciones.

## Consecuencias
- Para saber qué archivo falló se usa el `correlation_id` de los logs (el id de la importación o del ticket).
- La lista es un detalle interno del SDK: si una versión nueva la cambia, falla el test de integración `test_trazas_sin_claves_de_s3.py`. La capa de Powertools y la versión de desarrollo deben ir a la par (ADR 0010).
- Las trazas ya guardadas caducan solas.
