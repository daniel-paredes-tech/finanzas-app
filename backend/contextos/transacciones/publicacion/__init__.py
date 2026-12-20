"""La única puerta del contexto transacciones hacia fuera (ADR 0015).

Solo la importan `plataforma/` (el publicador de eventos) y `migraciones/`. Lo comprueba
tests/arquitectura/test_reglas_de_capas.py.
"""
