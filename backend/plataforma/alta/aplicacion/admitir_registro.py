"""Caso de uso: decidir si alguien puede registrarse (trigger *Pre sign-up*, ADR 0030).

Quién se registra:
- la propia persona desde la web: código de invitación y plaza libre;
- el administrador (`invitar-persona.sh`): pasa sin código ni tope (lo decide él);
- cualquier otro origen: rechazado.

Orden: primero el código y después el tope. Así, quien no tiene el código no sabe nada de las
plazas, y no se cuentan cuentas para un intento que ya no vale.

Sin código configurado (o con un valor que no es un hash) no entra nadie: ante la duda, cerrado.
"""

from __future__ import annotations

from plataforma.alta.aplicacion.puertos import ContadorDePersonas, HashDelCodigo
from plataforma.alta.dominio.codigo_invitacion import coincide, es_hash
from plataforma.alta.dominio.errores import Motivo, Origen, RegistroRechazado


class AdmitirRegistro:
    def __init__(
        self, hash_del_codigo: HashDelCodigo, contador: ContadorDePersonas, maximo: int
    ) -> None:
        if maximo < 1:
            raise ValueError("El tope de personas debe ser 1 o más.")
        self._hash = hash_del_codigo
        self._contador = contador
        self._maximo = maximo

    def ejecutar(self, origen: Origen, codigo: object) -> None:
        """No devuelve nada si puede registrarse; si no, lanza `RegistroRechazado`."""
        if origen is Origen.ADMINISTRADOR:
            return
        if origen is not Origen.WEB:
            raise RegistroRechazado(Motivo.NO_DISPONIBLE)
        guardado = self._hash.leer()
        if not es_hash(guardado):
            raise RegistroRechazado(Motivo.NO_DISPONIBLE)
        if not coincide(codigo, guardado):
            raise RegistroRechazado(Motivo.CODIGO_INVALIDO)
        if self._contador.contar() >= self._maximo:
            raise RegistroRechazado(Motivo.SIN_PLAZAS)
