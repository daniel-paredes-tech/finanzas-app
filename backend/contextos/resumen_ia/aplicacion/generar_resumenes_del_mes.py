"""Caso de uso: enviar a cada persona el resumen del mes anterior (ADR 0026, D3 a D5).

Lo lanza el Scheduler el día 1. Por cada persona con copia de ese mes:

1. Sin movimientos → nada. Ya enviado (lectura) → nada, **ni siquiera la IA**.
2. Compone el resumen y la IA redacta el comentario. Si la respuesta no vale, va sin comentario;
   si Bedrock falla, la persona cuenta como fallida (sin marca: el reintento la enviará).
3. **Marca** con una escritura condicional. Si otra ejecución marcó antes, no envía.
4. **Envía**. Si falla, quita la marca; si no se sabe si salió (`EnvioIncierto`), la deja.

Un fallo con una persona no para a las demás. Al final, si hubo fallos, `FallosAlEnviar` hace
fallar la invocación y Lambda la reintenta (invocación asíncrona, 2 veces): las marcas impiden
repetir los emails ya enviados. Queda un hueco pequeño: si la Lambda muere entre marcar y
enviar, o el envío es incierto y no salió, ese email se pierde. Es preferible a mandar dos
(como en ADR 0022).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from compartido.hora_peninsular import fecha_peninsular
from compartido.mes import Mes
from contextos.resumen_ia.aplicacion.copias import CopiasDeResumen
from contextos.resumen_ia.aplicacion.marcas_de_envio import MarcasDeEnvio
from contextos.resumen_ia.aplicacion.notificador import EnvioIncierto, Notificador
from contextos.resumen_ia.aplicacion.redactor import RedaccionImposible, RedactorDeResumen
from contextos.resumen_ia.aplicacion.reloj import Reloj
from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.mes_a_resumir import mes_a_resumir
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes


@dataclass(frozen=True, slots=True)
class ResultadoDelEnvio:
    """Solo recuentos: se registra en los logs y no debe llevar datos de nadie."""

    mes: Mes
    enviados: int = 0
    ya_enviados: int = 0
    sin_movimientos: int = 0
    sin_comentario: int = 0  # enviados sin comentario (incluidos en `enviados`)
    fallidos: int = 0


class FallosAlEnviar(Exception):
    """Alguna persona no recibió su resumen. Se lanza para que Lambda reintente la invocación."""

    def __init__(self, resultado: ResultadoDelEnvio) -> None:
        super().__init__(f"{resultado.fallidos} resúmenes sin enviar de {resultado.mes}.")
        self.resultado = resultado


class GenerarResumenesDelMes:
    def __init__(
        self,
        copias: CopiasDeResumen,
        marcas: MarcasDeEnvio,
        redactor: RedactorDeResumen,
        notificador: Notificador,
        reloj: Reloj,
    ) -> None:
        self._copias = copias
        self._marcas = marcas
        self._redactor = redactor
        self._notificador = notificador
        self._reloj = reloj

    def ejecutar(self, mes: Mes | None = None) -> ResultadoDelEnvio:
        mes = mes or mes_a_resumir(fecha_peninsular(self._reloj()))
        resultado = ResultadoDelEnvio(mes)
        for usuario_id in self._copias.usuarios_del_mes(mes):
            try:
                resultado = self._resumir(usuario_id, mes, resultado)
            except Exception:
                # El detalle no se guarda: podría llevar datos de la persona. El handler
                # registra los recuentos y la invocación falla al final.
                resultado = replace(resultado, fallidos=resultado.fallidos + 1)
        if resultado.fallidos:
            raise FallosAlEnviar(resultado)
        return resultado

    def _resumir(
        self, usuario_id: str, mes: Mes, resultado: ResultadoDelEnvio
    ) -> ResultadoDelEnvio:
        cifras = self._copias.obtener(usuario_id, mes)
        if cifras is None or not cifras.tiene_movimientos:
            return replace(resultado, sin_movimientos=resultado.sin_movimientos + 1)
        if self._marcas.ya_enviado(usuario_id, mes):
            return replace(resultado, ya_enviados=resultado.ya_enviados + 1)

        anterior = self._copias.obtener(usuario_id, mes.desplazar(-1))
        resumen = ResumenDelMes.componer(cifras, anterior)
        comentario: Comentario | None
        try:
            comentario = self._redactor.redactar(resumen)
        except RedaccionImposible:
            comentario = None

        if not self._marcas.marcar(usuario_id, mes):
            return replace(resultado, ya_enviados=resultado.ya_enviados + 1)
        try:
            self._notificador.enviar(usuario_id, resumen, comentario)
        except EnvioIncierto:
            raise  # pudo salir: la marca se queda
        except Exception:
            self._marcas.desmarcar(usuario_id, mes)
            raise
        return replace(
            resultado,
            enviados=resultado.enviados + 1,
            sin_comentario=resultado.sin_comentario + (comentario is None),
        )
