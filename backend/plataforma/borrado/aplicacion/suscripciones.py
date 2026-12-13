"""Puerto: la suscripción de email de una persona al tema `finanzas-avisos` (ADR 0022 y 0027).

Su dirección vive en la suscripción, no en DynamoDB. Solo se da de baja la que tiene el filtro
`{"usuarioId": ["<sub>"]}` exacto: una con más de un `usuarioId` (la del propietario ampliada
para una prueba), sin filtro o con un filtro no estándar podría ser de otra persona, así que
solo se avisa de ellas.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SuscripcionesEncontradas:
    propias: tuple[str, ...]  # ARN de las suscripciones solo de esta persona
    compartidas: int  # con esta persona y alguna más en el filtro
    sin_filtro: int  # recibirían los avisos de todos (no debería haber ninguna)
    pendientes: int  # sin confirmar: no se pueden leer ni dar de baja (caducan solas)
    # Con un `usuarioId` que no es una lista de textos (p. ej. `[{"exists": true}]` o
    # `[{"prefix": ""}]`): podría recibir los avisos de todos (revisión de seguridad, R1).
    no_estandar: int = 0


class SuscripcionesDelUsuario(Protocol):
    def buscar(self, usuario_id: str) -> SuscripcionesEncontradas: ...

    def dar_de_baja(self, arn: str) -> None: ...
