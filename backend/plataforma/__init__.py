"""Piezas técnicas que no son de ningún contexto de negocio (ADR 0015).

Hoy solo el publicador de eventos (outbox por DynamoDB Streams). Sigue las mismas capas que un
contexto: `aplicacion/` sin AWS, `infraestructura/` y `entrada/` con AWS (pyproject.toml, TID251).
De los contextos solo puede importar su paquete `publicacion/`
(tests/arquitectura/test_reglas_de_capas.py).
"""
