"""Encender y apagar la app solo cambia el `State` de las programaciones (ADR 0040).

`scripts/programaciones.sh` lee la programación real y la devuelve igual salvo el estado:
`update-schedule` reemplaza la programación entera, así que enviar un JSON guardado desharía
lo que se hubiera cambiado con Terraform. El `aws` de estos tests es falso.
"""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[3]
FUNCIONES = RAIZ / "scripts" / "programaciones.sh"
SCRIPTS = ("apagar-app.sh", "encender-app.sh")
PROGRAMACIONES = ("finanzas-ejecutor-recurrentes", "finanzas-generador-resumen-ia")

AWS_FALSO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >>"$FALSO/llamadas"
case "$2" in
  get-schedule) [ ! -e "$FALSO/falla" ] || exit 255; cat "$FALSO/real.json" ;;
  update-schedule)
    while [ $# -gt 0 ]; do
      if [ "$1" = --cli-input-json ]; then printf '%s' "$2" >"$FALSO/enviado.json"; fi
      shift
    done ;;
esac
"""

# Un cron distinto del de infra/scheduler/: como si se hubiera cambiado con Terraform.
CONFIGURACION: dict[str, Any] = {
    "Name": PROGRAMACIONES[0],
    "GroupName": "finanzas-app",
    "ScheduleExpression": "cron(30 7 * * ? *)",
    "ScheduleExpressionTimezone": "Europe/Madrid",
    "FlexibleTimeWindow": {"Mode": "OFF"},
    "Target": {
        "Arn": "arn:aws:lambda:eu-south-2:123456789012:function:x",
        "RoleArn": "arn:aws:iam::123456789012:role/x",
        "Input": '{"programadoPara":"<aws.scheduler.scheduled-time>"}',
    },
    "Description": "Una descripción con 'comillas' y $dólar",
}
SOLO_DE_LECTURA = {
    "Arn": "arn:aws:scheduler:eu-south-2:123456789012:schedule/finanzas-app/x",
    "CreationDate": "2026-12-01T00:00:00+01:00",
    "LastModificationDate": "2026-12-02T00:00:00+01:00",
}


def ejecutar(tmp_path: Path, estado: str) -> subprocess.CompletedProcess[str]:
    falso = tmp_path / "aws"
    falso.write_text(AWS_FALSO, encoding="utf-8")
    falso.chmod(0o755)
    orden = f'set -euo pipefail; . "{FUNCIONES}"; cambiar_estado {PROGRAMACIONES[0]} {estado}'
    return subprocess.run(
        ["bash", "-c", orden],
        env={"PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "FALSO": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(("antes", "despues"), [("ENABLED", "DISABLED"), ("DISABLED", "ENABLED")])
def test_solo_cambia_el_estado(tmp_path: Path, antes: str, despues: str) -> None:
    real = {**CONFIGURACION, **SOLO_DE_LECTURA, "State": antes}
    (tmp_path / "real.json").write_text(json.dumps(real), encoding="utf-8")

    resultado = ejecutar(tmp_path, despues)

    assert resultado.returncode == 0, resultado.stderr
    enviado = json.loads((tmp_path / "enviado.json").read_text(encoding="utf-8"))
    assert enviado == {**CONFIGURACION, "State": despues}


def test_si_no_puede_leer_la_programacion_no_escribe_nada(tmp_path: Path) -> None:
    (tmp_path / "falla").touch()

    resultado = ejecutar(tmp_path, "DISABLED")

    assert resultado.returncode != 0
    assert not (tmp_path / "enviado.json").exists()


@pytest.mark.parametrize(
    ("script", "estado"), [("apagar-app.sh", "DISABLED"), ("encender-app.sh", "ENABLED")]
)
def test_los_scripts_usan_la_configuracion_real(script: str, estado: str) -> None:
    texto = (RAIZ / "scripts" / script).read_text(encoding="utf-8")

    assert "infra/scheduler" not in texto
    assert "update-schedule" not in texto
    for programacion in PROGRAMACIONES:
        assert f"\ncambiar_estado {programacion} {estado}\n" in texto
