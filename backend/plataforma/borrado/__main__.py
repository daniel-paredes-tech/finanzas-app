"""`python -m plataforma.borrado <sub> [--simular | --confirmar]` (lo lanza
`scripts/borrar-usuario.sh`, ADR 0027)."""

import sys

from plataforma.borrado.entrada.cli import ejecutar
from plataforma.borrado.entrada.dependencias import desde_entorno


def main() -> int:
    inventario, borrar = desde_entorno()
    return ejecutar(sys.argv[1:], inventario, borrar, preguntar=input, escribir=print)


if __name__ == "__main__":
    raise SystemExit(main())
