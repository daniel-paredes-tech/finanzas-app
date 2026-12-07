"""Entrada: `python -m migraciones [--simular]`. Se usa a través de scripts/migrar.sh.

Solo traduce: lee la configuración, construye el adaptador, ata la tabla a cada migración,
llama al caso de uso e imprime el informe. Sin lógica propia.

Protecciones antes de escribir (revisión de seguridad de la etapa 1, R1):
- Si `CUENTA_AWS_ESPERADA` está definida (en la terminal de quien migra, **nunca** en el
  repositorio) y no es la cuenta de la sesión, no se hace nada.
- Si hay migraciones pendientes, se listan y se pide confirmación `[s/N]`: solo "s" sigue.
- Los errores muestran el tipo de la causa, nunca su mensaje (podría llevar datos de un ítem).
"""

import argparse
import os
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

import boto3

from migraciones.motor.aplicar_pendientes import (
    AplicarMigracionesPendientes,
    Informe,
    MigracionesInconsistentes,
    MigracionFallida,
)
from migraciones.motor.descubrir import ArchivoDeMigracion, ArchivoDeMigracionInvalido, descubrir
from migraciones.motor.migracion import Migracion
from migraciones.motor.registro_dynamodb import RegistroDeMigracionesDynamoDB

CARPETA = Path(__file__).parent


def main(argv: list[str] | None = None, preguntar: Callable[[str], str] = input) -> int:
    parser = argparse.ArgumentParser(
        prog="migrar", description="Aplica las migraciones pendientes de la tabla de datos."
    )
    parser.add_argument(
        "--simular", action="store_true", help="lista las pendientes sin ejecutar ni registrar"
    )
    args = parser.parse_args(argv)

    nombre_tabla = os.environ.get("TABLA_DATOS")
    if not nombre_tabla:
        print("Falta la variable de entorno TABLA_DATOS.", file=sys.stderr)
        return 2
    # La región se pasa explícitamente: boto3 la elegiría con AWS_DEFAULT_REGION o el perfil,
    # no con AWS_REGION, y una AWS_DEFAULT_REGION olvidada desviaría las migraciones.
    region = os.environ.get("AWS_REGION")
    if not region:
        print("Falta la variable de entorno AWS_REGION (la pone migrar.sh).", file=sys.stderr)
        return 2

    sesion = boto3.Session(region_name=region)
    # Lo que se muestra sale de la sesión que va a escribir, no de la CLI.
    cuenta = sesion.client("sts").get_caller_identity()["Account"]
    print(f"Cuenta: {cuenta} · Región: {sesion.region_name} · Tabla: {nombre_tabla}")
    esperada = os.environ.get("CUENTA_AWS_ESPERADA")
    if esperada and esperada != cuenta:
        print(
            "No se ha ejecutado nada: la sesión no es de la cuenta CUENTA_AWS_ESPERADA.",
            file=sys.stderr,
        )
        return 1
    if not esperada and not args.simular:
        print("Aviso: CUENTA_AWS_ESPERADA no está definida; comprueba la cuenta a mano.")

    tabla = sesion.resource("dynamodb").Table(nombre_tabla)
    try:
        archivos = descubrir(CARPETA)
        migraciones = [
            Migracion(a.numero, a.descripcion, partial(a.subir, tabla)) for a in archivos
        ]
        caso_de_uso = AplicarMigracionesPendientes(RegistroDeMigracionesDynamoDB(tabla))
        informe = caso_de_uso.ejecutar(migraciones, simular=True)
        if not args.simular and informe.pendientes:
            _imprimir(informe, archivos)
            respuesta = preguntar(
                f"¿Aplicar {len(informe.pendientes)} migración(es) en la cuenta {cuenta}, "
                f"tabla {nombre_tabla}? [s/N] "
            )
            if respuesta.strip().lower() != "s":
                print("No se ha ejecutado nada.")
                return 1
            informe = caso_de_uso.ejecutar(migraciones, simular=False)
    except (ArchivoDeMigracionInvalido, MigracionesInconsistentes) as error:
        print(f"No se ha ejecutado nada: {error}", file=sys.stderr)
        return 1
    except MigracionFallida as error:
        # Solo el tipo de la causa: su mensaje podría llevar valores de un ítem.
        causa = type(error.__cause__).__name__ if error.__cause__ else "desconocida"
        print(f"{error}\nCausa: {causa}", file=sys.stderr)
        return 1

    _imprimir(informe, archivos)
    return 0


def _imprimir(informe: Informe, archivos: list[ArchivoDeMigracion]) -> None:
    descripciones = {a.numero: a.descripcion for a in archivos}
    for numero in informe.pendientes:
        print(f"Pendiente {numero:04d}: {descripciones[numero]}")
    for numero in informe.aplicadas:
        print(f"Aplicada {numero:04d}: {descripciones[numero]}")
    for numero in informe.registradas_por_otra:
        print(f"Ejecutada {numero:04d}, pero otra ejecución la registró antes (es inocuo).")
    hizo_algo = informe.pendientes or informe.aplicadas or informe.registradas_por_otra
    if not hizo_algo:
        print("Nada que aplicar.", end=" ")
    print(f"Ya aplicadas antes: {len(informe.ya_aplicadas)}.")


if __name__ == "__main__":
    sys.exit(main())
