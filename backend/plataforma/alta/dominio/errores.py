"""Por qué se rechaza un registro. El mensaje lo ve la persona (Cognito lo devuelve a la web):
nunca dice cuántas cuentas hay ni si el código existe."""

from __future__ import annotations

from enum import Enum, StrEnum


class Origen(Enum):
    """Quién crea la cuenta (de `triggerSource`)."""

    WEB = "web"  # la propia persona, con el código de invitación
    ADMINISTRADOR = "administrador"  # scripts/invitar-persona.sh
    OTRO = "otro"  # p. ej. un proveedor externo: no hay ninguno configurado


class Motivo(StrEnum):
    CODIGO_INVALIDO = "El código de invitación no es válido."
    SIN_PLAZAS = "Ahora mismo no quedan plazas. Habla con quien te invitó."
    NO_DISPONIBLE = "El registro no está disponible. Habla con quien te invitó."


class RegistroRechazado(Exception):
    def __init__(self, motivo: Motivo) -> None:
        super().__init__(motivo.value)
        self.motivo = motivo
