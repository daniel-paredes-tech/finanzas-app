"""Entrada: `python -m migraciones.reconciliar_informes [--aplicar]`, a través de
scripts/reconciliar-informes.sh.

Solo traduce: configuración, sesión, protecciones e informe. Las mismas protecciones que
`python -m migraciones`:
- si `CUENTA_AWS_ESPERADA` está definida y no es la cuenta de la sesión, no se hace nada;
- con `--aplicar`, primero simula, muestra lo que cambiaría y pide `[s/N]`;
- los errores muestran el tipo de la causa, nunca su mensaje (podría llevar datos de un ítem).
"""

import argparse
import os
import sys
from collections.abc import Callable

import boto3

from migraciones.reconciliar_informes.lectura import ItemIlegible
from migraciones.reconciliar_informes.reconciliar import Informe, reconciliar


def main(argv: list[str] | None = None, preguntar: Callable[[str], str] = input) -> int:
    parser = argparse.ArgumentParser(
        prog="reconciliar-informes",
        description="Compara informes con transacciones; por defecto solo simula.",
    )
    parser.add_argument("--aplicar", action="store_true", help="escribe las correcciones")
    args = parser.parse_args(argv)

    nombre_tabla = os.environ.get("TABLA_DATOS")
    region = os.environ.get("AWS_REGION")
    if not nombre_tabla or not region:
        print("Faltan TABLA_DATOS o AWS_REGION (las pone el script).", file=sys.stderr)
        return 2

    sesion = boto3.Session(region_name=region)
    cuenta = sesion.client("sts").get_caller_identity()["Account"]
    print(f"Cuenta: {cuenta} · Región: {sesion.region_name} · Tabla: {nombre_tabla}")
    esperada = os.environ.get("CUENTA_AWS_ESPERADA")
    if esperada and esperada != cuenta:
        print(
            "No se ha ejecutado nada: la sesión no es de la cuenta CUENTA_AWS_ESPERADA.",
            file=sys.stderr,
        )
        return 1
    tabla = sesion.resource("dynamodb").Table(nombre_tabla)

    try:
        informe = reconciliar(tabla, aplicar=False)
        _imprimir(informe)
        if not args.aplicar:
            print("Simulación: no se ha escrito nada. Para corregir, añade --aplicar.")
            return 0
        if not esperada:
            print("Aviso: CUENTA_AWS_ESPERADA no está definida; comprueba la cuenta a mano.")
        respuesta = preguntar(f"¿Reconciliar informes en la cuenta {cuenta}? [s/N] ")
        if respuesta.strip().lower() != "s":
            print("No se ha escrito nada.")
            return 1
        informe = reconciliar(tabla, aplicar=True)
    except ItemIlegible as error:
        print(f"No se ha terminado: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"No se ha terminado. Causa: {type(error).__name__}", file=sys.stderr)
        return 1

    print(f"Hecho. Resúmenes reescritos: {informe.resumenes_reescritos}.")
    return 0


def _imprimir(informe: Informe) -> None:
    print(
        f"Personas: {informe.personas} · Transacciones: {informe.transacciones} · "
        f"Meses: {informe.meses}"
    )
    print(f"Copias que sobran (borradas o movidas de mes): {informe.copias_sobrantes}")
    print(f"Entradas de etiqueta que sobran: {informe.entradas_sobrantes}")
    print(f"Transacciones sin copia o con una copia atrasada: {informe.copias_pendientes}")
    print(f"Etiquetas sin su entrada en el índice: {informe.entradas_pendientes}")
    if informe.al_dia:
        print(
            "Copias y etiquetas al día. Los resúmenes no se comparan al simular: tras una "
            "alarma, aplica igualmente (recalcular lo que ya está bien no cambia nada)."
        )


if __name__ == "__main__":
    sys.exit(main())
