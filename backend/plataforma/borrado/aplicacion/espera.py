"""Puerto: esperar entre rondas de borrado. Se inyecta para que los tests no esperen."""

from typing import Protocol


class Espera(Protocol):
    # Solo posicional (`/`): así encaja `time.sleep`, cuyo parámetro se llama de otra forma.
    def __call__(self, segundos: float, /) -> None: ...
